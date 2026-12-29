# How we work in this project

The generic way of working (the request loop, verification, delegation, parallel sessions, the review
loop, keeping the handover files small, reporting) comes from the discipline plugin:
/discipline:working in Claude Code, or `discipline doc working`. This file holds what is specific to
this project.

## Git

- **Never commit broken code, whoever commits.** A commit is made only when it compiles, its lint is
  clean and its tests pass: the gate, run on exactly what is being committed. Not even "work in
  progress" commits. This rule is not one of the choices below and doesn't change.

- **Every commit names what it covers,** in git trailers at the end of its message: `Task: <proposal>/<NN>`
  (one per task) and `Proposal: <name>`, so `discipline trace` can link the code to the request, the
  decisions and the review. `discipline build commit` writes them; a commit outside any task has none.
  Every commit also says how it was verified, in a `Verified:` trailer in the same final paragraph
  (`discipline build commit` writes it; for any other commit, run `discipline gate`, then `discipline
  build stamp` prints it, e.g. `git commit --trailer "$(discipline build stamp)"`; `Verified: none
  (<reason>)` when nothing ran). A fix also names what it fixes, in a `Fixes: <commit | task id>`
  trailer there (`discipline build commit` writes it for a fix task), so `discipline retro` counts the
  defects that got past review.

<!-- ADAPT: the granularity the user chose in bootstrap batch 3, with the date; keep `commits` in
.claude/review/project.json the same (the tools read it there):
- **Commit granularity: per task** (since <YYYY-MM-DD>): one commit per task, on the working branch.
- **Commit granularity: per proposal** (since <YYYY-MM-DD>): a branch per proposal
  (`git switch -c proposal/<name>`), a commit per task on it, squash-merged into the default branch when
  the proposal is built, the merge message keeping every task's trailers. -->
- **A batch is one commit.** When agents commit (`commits.by: agent` in `.claude/review/project.json`)
  and the build loop builds tasks in batches (`build.batch` there, with an `affectedGate`), it commits
  each batch as one commit carrying every task's trailers, after one review and one full gate, in place
  of one commit per task. Under "The user commits" the loop commits nothing: the batch is left
  uncommitted for you like any other work. Every commit still passes the full gate;
  the batch size is raised only when `discipline retro` shows first-time quality holding.

<!-- ADAPT: keep the one policy the user chose in bootstrap batch 3, with the date, and delete the others. -->
- **The user commits.** Agents leave work uncommitted, gated and described in the branch's work file,
  and say when nothing is running so the user can commit.
- **Agents commit as the user; the user pushes.** The main session commits each piece of work once it
  is gated (and reviewed, when the review loop runs for it), with the repository's configured git
  identity: the user's name and email, no `Co-Authored-By` trailer or other agent attribution. One
  commit per task or coherent change, its message saying what and why. Subagents never commit; the
  session that delegated commits their work after checking it. Agents never push.
- **Agents commit and push**, as above, and push the branch after each commit (never force-push, never
  push to the default branch unless the user said so). The build loop does it with `discipline build
  push` when `commits.push` in `.claude/review/project.json` is `agent` (`commits.pushDefault: true`
  when the user said agents may push the default branch; without it, pushes work only on another
  branch, and the build loop stops after its first commit on the default branch).
  <!-- ADAPT: with this policy, say whether agents may push the default branch (bootstrap batch 3
  question 1 asks), and keep `commits.pushDefault` in line with it. -->

## Lessons learned in this project

<!-- One bullet per lesson: the symptom, the cause, what to do instead. A lesson that would hold in any
project belongs in the plugin's way of working instead. -->
