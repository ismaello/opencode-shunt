"""Bounded local OpenCode access. Never read or persist provider credentials."""
from __future__ import annotations
import base64
import contextlib
import json
import os
import pathlib
import queue
import re
import signal
import subprocess
import threading
import time
import urllib.parse
import urllib.request


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == 'posix':
        os.killpg(process.pid, signal.SIGTERM)
    else:
        process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        if os.name == 'posix':
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=3)


@contextlib.contextmanager
def server(repo: pathlib.Path, timeout: float = 25):
    """Private loopback server, ephemeral port/password, cleaned on every exit."""
    env = {**os.environ, 'OPENCODE_DISABLE_AUTOUPDATE': '1'}
    # Let the server generate a credential rather than reuse a public server's.
    env.pop('OPENCODE_SERVER_PASSWORD', None)
    env.pop('OPENCODE_SERVER_USERNAME', None)
    process = subprocess.Popen(['opencode', 'serve', '--hostname', '127.0.0.1', '--port', '0'],
        cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, start_new_session=os.name == 'posix')
    lines: queue.Queue = queue.Queue()
    def drain():
        for line in process.stdout:
            # Never retain arbitrary host logs or the password beyond startup.
            if line.startswith(('server listening on ', 'server password ')):
                lines.put(line.strip())
    threading.Thread(target=drain, daemon=True).start()
    deadline = time.monotonic() + timeout
    url = password = None
    try:
        while not url or not password:
            if process.poll() is not None:
                raise ValueError('OpenCode could not start. Run opencode --version and shunt doctor.')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError('OpenCode startup timed out; no configuration changed.')
            try:
                line = lines.get(timeout=min(.2, remaining))
            except queue.Empty:
                continue
            if line.startswith('server listening on '):
                url = line.removeprefix('server listening on ')
                if not re.fullmatch(r'http://127\.0\.0\.1:\d+', url):
                    raise ValueError('OpenCode did not bind to loopback.')
            else:
                password = line.removeprefix('server password ')
        header = 'Basic ' + base64.b64encode(('opencode:' + password).encode()).decode()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def get(endpoint):
            query = urllib.parse.urlencode({'location[directory]': str(repo)})
            request = urllib.request.Request(url + '/api/' + endpoint + '?' + query,
                                             headers={'Authorization': header})
            try:
                with opener.open(request, timeout=max(.1, min(10, deadline-time.monotonic()))) as response:
                    return json.loads(response.read(8 * 1024 * 1024))
            except (OSError, ValueError) as error:
                raise ValueError(f'OpenCode {endpoint} metadata unavailable ({type(error).__name__}).') from None
        yield get
    finally:
        stop(process)
        process.stdout.close()
