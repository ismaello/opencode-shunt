# opencode-shunt 4.2

Three configurable roles for OpenCode 2: planner, economical executor and independent
reviewer. Deterministic diff/search/count/list operations need no model.

Install the supplied release tarball, then configure each project:

```sh
npm install -g ./opencode-shunt-4.2.1.tgz
cd your-project
shunt setup
shunt doctor --models
```

Assigning roles does not run all of them on every request. See `shunt modes`:
- OpenCode + **shunt**: direct chat starts with the executor; other roles are conditional.
- `shunt run --task 'Fix the parser' --auto`: executor, tests and review.
- Add `--plan`: start with the strong planner as well.

Both `run` forms require a configured test command and start new model work.
In an empty project, create initial code/tests in direct chat, then configure the
actual verification command. `shunt modes` itself makes no model calls.

This launcher carries the Python wheel and installs it into a private versioned
cache on first use. Requires Python 3.10+, Node 22.18+, OpenCode >=2.5.1,<3, npm,
Git and ripgrep. Linux/OpenCode 2.5.1 is the validated combination. Missing inference
pricing stays unknown; there is no guaranteed savings percentage.

See the source README and TUTORIAL.es.md in the release bundle. Registry publication
is separate from preparing this local package.
