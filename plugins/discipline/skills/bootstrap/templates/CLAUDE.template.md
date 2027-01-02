@AGENTS.md

## Claude Code
The project's rules are in `AGENTS.md`, imported above, which other agent tools read too: change them
there. This file holds only what Claude Code needs besides them.
- `.claude/settings.json` enables the discipline plugin (marketplace `chaordic`), which brings the
  reviewer and builder agents, the workflows (`/discipline:review-loop`, `/discipline:build-loop`), the
  guides (`/discipline:working`, `/discipline:engineering`, `/discipline:stack`) and the `discipline`
  command.
- Its hooks: a new session is shown the continuation point and any unfinished step, and asked to update
  the work file when code changed after it; the review loop's reviewers can't write, and a builder
  writes only inside its task's paths.
