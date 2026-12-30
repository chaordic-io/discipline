# This project's engineering principles

The generic principles E1–E10 (how we build, whatever the stack) come from the discipline plugin:
/discipline:engineering in Claude Code, or `discipline doc engineering`. Cite them by number in
decisions, proposals and review findings. The short, binding form is in `CLAUDE.md`.

This file holds the principles specific to this product, numbered on after the generic ones, each with
the reason. A rule here that would hold in any project belongs in the plugin instead.

- **E11. Standard library only.** The CLI runs from the plugin with nothing installed and in CI through
  `uvx`; a dependency would have to be installed in every user's environment (E6).
- **E12. A hook never breaks a session.** Hooks run in users' sessions on every tool call: on any error
  they let the call through, and they stay fast and silent.
- **E13. Formats are contracts.** The ledger, history, front matter, checklists and `units.yaml`
  (`units.json` before 0.9.0) live in users' repositories across versions: read what older versions
  wrote, and give every breaking change a migration note (`CHANGELOG.md`).
