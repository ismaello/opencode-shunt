# Dependency maintenance — 4.2.0

The host SDK stays pinned to `@opencode/plugin` 2.5.1. Its dependency tree initially
installed glob 13.0.5 and vulnerable minimatch/tar releases. The release manifest
uses npm overrides for glob 14.0.9, minimatch 11.0.13 and tar 8.1.8. The same overrides
apply to the development and installed runtime manifests. These updates are tested
against the actual host, not just TypeScript declarations.

Relevant upstream notices:

- [Glob ignore-pattern limit](https://github.com/advisories/GHSA-qxr8-q827-836c), corrected from 14.0.6.
- [Minimatch escaping](https://github.com/advisories/GHSA-c859-jr93-m5j4), corrected from 11.0.8.
- [Tar path-reservation resource exhaustion](https://github.com/advisories/GHSA-7c32-79xj-j3jp), corrected from 8.0.2.

After `shunt update`, run `npm --prefix .opencode install --ignore-scripts`.
`shunt setup` refreshes dependencies unless `--skip-deps` was supplied. Doctor
reports stale pinned dependencies. Other projects' package manifests and the
OpenCode executable's own bundled dependencies are outside this update.

Run `npm audit --omit=dev` in the installed `.opencode` directory as part of release
validation. Audit output describes known advisories at that time, not a proof of
absence of vulnerabilities. Keep these overrides under review when updating the SDK.
