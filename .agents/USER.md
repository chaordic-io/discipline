# The team

- **People and roles:** the maintainer: owns the product, makes product decisions, answers review
  questions and assumptions, and pushes.
- **Expertise:** an experienced engineer who built the method; wants the reasoning and the trade-offs,
  concise reports, and recommendations rather than surveys.
- **Market:** teams using Claude Code; English only.

## Standing preferences (in the team's own words)

<!-- One line each, quoted where the team gave the words, with the date. Only what the team actually said:
nothing is assumed. The kinds of preference worth recording, for example:
- pace: "thoroughness over speed" or "ship small, iterate";
- tests: what every fix must come with;
- failures: whether every failing test is investigated, whoever caused it;
- autonomy: keep working through the roadmap, or check in after each step;
- status updates: how they want them (a line, a table, an estimate);
- tools: e.g. mise, with versions pinned in mise.toml;
- language of docs and user-facing text: e.g. British English; a tone for the market. -->

- Commits (2026-12-01): "Agent can commit, in my name/email, no co-authored by, but I do the pushing. I
  might let agents push as well." (`.agents/WORKING.md`)
- Never commit broken code (2026-12-01): "must pass compile, lint and tests. No committing of broken
  code. That is one rule that will never change."
- Autonomy (2026-12-01): proposals are worked on one at a time and queued "to autonomously implement,
  review"; agents work on them for days on their own.
- Assumptions (2026-12-01): build the recommendation, record the assumption, raise it to the user; a
  clear place for people to look that "doesn't stop progress", handled "asynchronously rather than in
  chat". Blocking only at a very high bar.
- This repository is the master copy of the plugin (2026-11-05): improvements found in projects come
  back here.
