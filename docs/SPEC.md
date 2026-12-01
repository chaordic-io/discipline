# discipline: product and technical specification

The source of truth for behaviour. Read the relevant section before changing behaviour; update it in
the same change. `docs/decisions/` records why each rule exists.

## 0. Purpose

Why the product exists, above the level of features. It guides the judgement calls no rule settles, and
every proposal is checked against it. Keep it to a few lines; change it only with the user, and record
the change in `docs/decisions/`.

- **Problem:** coding agents write code fast but don't bring the discipline around it (remembering
  decisions, knowing what done means, checking their work with fresh eyes, asking instead of guessing,
  leaving the repository resumable), so their speed turns into drift.
- **Users:** teams (and solo developers) using Claude Code who let agents work for long stretches on
  products that live and change.
- **Success looks like:** agents work unattended for days on accepted proposals without drift; every
  change is reviewed and leaves evidence; a new session resumes without being briefed; moving to a new
  version is a documented migration `/discipline:upgrade` can apply.
- **Non-goals:** hosting or orchestrating agents outside Claude Code (Claude Code's workflows and
  sessions do that); choosing a stack for the user (it gives criteria, the user chooses); replacing the
  team's tracker (it links to one); throwaway prototypes (more process than they need).

The method itself (the request loop, the gate, the review loop, tasks, assumptions, handover) is
specified by the plugin's skills, `plugins/discipline/skills/`, and the README; this spec links to them
rather than repeating them, and gains sections as areas are worked on.

## 1. Glossary

<!-- Every domain term, defined once. Code, UI and docs use these words. -->

## 2. Roles and permissions

<!-- A table: action × role. -->

## 3. Domain rules

<!-- One numbered subsection per area (e.g. 3.1 Money, 3.2 Currency, 3.3 Time units, …). For each:
the rules, the validation (with error codes), the API endpoints, the edge cases, and the tests that pin
them. Mark country- or customer-specific behaviour as configuration or a module, never a branch.
Write each rule so that a reviewer can check the code against it: the condition, the result, the
boundaries, and a worked example with numbers where there is arithmetic. When `specRules` is on in
.agents/profile.json, start each rule with its ID in bold (R-<section>.<number>, e.g. the second rule
of 3.2 gets the ID R- followed by 3.2.2), never reuse an ID, and name the ID in every test that pins
the rule; the gate fails on a rule no test names. -->

## 4. Architecture

<!-- Layers and what each may import; data stores; jobs; deployment. -->

## 5. Conventions

<!-- UI patterns, formats, localisation, error shapes. -->

## 6. Quality workflow

The gate, the slow suites and the review loop (see CLAUDE.md and /discipline:working).

## 7. Phases

<!-- What is built, what is next, what is deliberately out of scope. -->
