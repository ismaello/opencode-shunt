# Distributing Shunt 4.3

Share the local release bundle: wheel, npm tarball, source, LICENSE, checksums and
validation report. No public registry publication is required. Each user connects
their own OpenCode providers, installs the wheel with pipx and runs `shunt setup`
in their project. See [the quick start](../TUTORIAL.md).

Start with the validated Linux/OpenCode 2.5.1 environment. Windows/macOS are not
end-to-end validated. Gather installation failures, chosen roles, completion time
and actual defects. Inspect run reports before sharing project output. Do not share
credentials or claim guaranteed savings/quality from a small benchmark.

To build: install Python development/build tools, `npm ci`, run `pytest -q` and
`npm run typecheck`, then the `workflow` and `workflow-repair` host smoke scenarios.
Run `python npm/prepare.py --pack`; test both artifacts in fresh environments.
The script cleans stale build files, audits the wheel and synchronizes versions.

To upgrade: install the new wheel and run `shunt update` and `npm --prefix .opencode install --ignore-scripts` per project. Local config
and edited files survive; inspect a nonzero update before using `--force` (backups
are retained). To disable agents, `shunt config --mode off` and restart OpenCode.
To unload the plugin, use `shunt uninstall` (preview with `--check`). OpenCode also discovers plugin directories, so editing the registration alone is insufficient.
Explicit provider policy remains until you edit it. Uninstalling the CLI does not
remove project installations. This bundle has not been published or pushed remotely.
