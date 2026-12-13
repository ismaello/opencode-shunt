"""Controller-owned monotonic reservations. Workers can consume, never refund or raise limits."""
from __future__ import annotations
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import secrets
import threading
import time
from . import records


class Budget:
    def __init__(self, path, initial, *, deadline):
        self.path=path
        self.state=dict(initial)
        self.deadline=deadline
        self.lock=threading.Lock()
        self.lease=None
        self.model=None
        self.server=None
        self.token=secrets.token_urlsafe(32)

    def reserve(self, body):
        with self.lock:
            if body.get('lease')!=self.lease or not self.lease:
                raise ValueError('inactive_phase')
            if time.monotonic()>=self.deadline:
                self.state['exhausted']='total_timeout'
                records.write(self.path,self.state)
                raise ValueError('total_timeout')
            if body.get('model')!=self.model:raise ValueError('unexpected_model')
            size=body.get('input_bytes')
            if type(size) is not int or size<0 or size>64*1024*1024:
                raise ValueError('invalid_reservation')
            output=self.state['max_output_tokens']
            # Every HTTP/WebSocket transmission, including a retry, is admitted separately.
            attempts=1
            reserved=attempts*(size+output)
            price=None
            rate=(self.state.get('prices') or {}).get('rates',{}).get(self.model)
            if rate and size<=rate['context_limit']:
                price=attempts*(size*max(rate[k] for k in ('input','cache_read','cache_write'))+
                                output*rate['output'])/1e6
            reason=None
            if self.state['calls']+attempts>self.state['max_calls']:reason='model_calls'
            elif self.state.get('max_tokens') is not None and self.state['reserved_tokens']+reserved>self.state['max_tokens']:reason='token_reservations'
            elif self.state.get('max_cost_usd') is not None:
                if price is None:reason='price_coverage'
                elif self.state['reserved_cost_usd']+price>self.state['max_cost_usd']:reason='cost_reservations'
            if reason:
                self.state['exhausted']=reason
                records.write(self.path,self.state)
                raise ValueError(reason)
            self.state['calls']+=attempts
            self.state['reserved_tokens']+=reserved
            self.state['reserved_cost_usd']+=price or 0
            self.state['reservation_note']='Conservative UTF-8 bytes + maximum output, each retry needs a new admission; reservations are not measured usage.'
            records.write(self.path,self.state)
            return {'max_tokens':output,'remaining_calls':self.state['max_calls']-self.state['calls']}

    def activate(self, ref):
        self.lease=secrets.token_urlsafe(24)
        self.model=ref.split('#',1)[0]
        return {'SHUNT_MAX_OUTPUT_TOKENS':str(self.state['max_output_tokens']),
                'SHUNT_BUDGET_URL':f'http://127.0.0.1:{self.server.server_port}',
                'SHUNT_BUDGET_TOKEN':self.token,'SHUNT_BUDGET_LEASE':self.lease}

    def deactivate(self):
        self.lease=None

    def start(self):
        budget=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                self.connection.settimeout(3)
                if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+budget.token):
                    self.send_error(403);return
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<4096:raise ValueError('invalid_request')
                    body=json.loads(self.rfile.read(length))
                    value=budget.reserve(body)
                    code=200
                except (ValueError,TypeError,AttributeError):
                    value={'error':budget.state.get('exhausted','reservation_rejected')};code=409
                data=json.dumps(value).encode()
                self.send_response(code)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers();self.wfile.write(data)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.daemon_threads=True
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        return self

    def close(self):
        self.deactivate()
        if self.server:
            self.server.shutdown();self.server.server_close()
