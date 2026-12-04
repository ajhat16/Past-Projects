---
name: plan
description: Use when the user wants a plan file written or revised -- "plan this", "write the plan", "update the plan", /plan. Produces a compact, rot-resistant plan in ~/.claude/plans/ that session-end can reconcile. Writes only the plan file and never starts implementation.
---

# Plan

Writes or revises one plan file per piece of work. A plan holds intent, decisions, steps and open questions. It never
holds anything that git, the issue tracker or the code can answer, because that copy rots.

## Step 1 -- Name, location, mode

- Slug: up to 5 kebab-case words from the user's description of the work, or from the branch words if the user
  gave none. If neither exists, ask once.
- File: `~/.claude/plans/{slug}.md`.
- Mode: if a file for this work already exists, read it and **revise** it. Never overwrite. Otherwise **new**.

## Step 2 -- Gather (read-only)

- Code: read what the steps will touch. Name a class, function or file in the plan only after confirming it exists;
  otherwise write `unverified`.
- Git: if the work depends on another branch, confirm the dependency is contained (`git merge-base --is-ancestor`)
  and record the base branch.
- Tracker or notes: read a linked issue or note if the user gave one. Treat in-progress notes as unverified until checked.
- Write nothing outside the plan file: no tracker edits, no note writes, no code.

## Step 3 -- Write

Template (ASCII only; use `--`, not dashes):

```
# {Title}
Tracker: {link or none} | Branch: {name} (base: {branch}) | Depends on: {items or none}

## Status: {phase} -- {one line}

## Scope
In: ...
Out: ...

## Decisions
| Decision | State | Why |
State is Decided, or Provisional ({what would change it}).

## Steps
1. Open -- {action}. Verify: {test or command, acceptance item}.
2. ...

## Open questions
- Open -- {question} ({owner}). Recommend: {one line}.

## Facts
| Item | Value | Re-verify |

## References
- {label} -- {link or path}
```

Section rules:
- **Status:** phase is one of Draft, Approved, In progress, Blocked, Complete. Update it on every revision.
- **Scope:** two lines. Acceptance criteria live in the tracker; steps cite them by number.
- **Decisions:** only choices that the tracker and the code do not already record.
- **Steps and Open questions:** no length limit. Steps are numbered, concrete, carry no time estimates and each has a
  `Verify:` clause. Group a long list under short phase headings.
- **Facts:** only values that code, git and the tracker cannot answer. Every row has a re-verify hint.
- **References:** one line per item a step or decision depends on. Check each path or link exists; drop what cannot be verified.

Markers are exactly `Open`, `**Done**`, `**Blocked**`, at the start of the item. session-end flips them.

## Rules that prevent rot

1. Never store what git, the tracker or the code can answer: no commit hashes, no "committed" or "pushed", no file
   lists, no copied acceptance-criteria text, no line numbers.
2. Status lives only in the Status line and the item markers. There is no current-state section.
3. No dates and no session references anywhere. The text must be true whenever it is read.
4. Replace, never append. Correct wrong content in place; history belongs in session logs and commits.
5. A completed step or question stays, marked `**Done**`. Its text describes the action, not the outcome. Record a
   resolved question's answer once, in Decisions.
6. Never renumber or delete steps. New steps take the next number.
7. Keep issue IDs out of source files; they are fine in the plan.
8. No time estimates. No todo files inside any repo.

## Step 4 -- Stop

Set Status to `Draft`, then stop. Implementation starts only after the user approves; on approval set Status to `Approved`.
End by printing the plan's full path, so session-end can carry it as `ACTIVE_PLAN`.

## Revise mode

Edit in place under the same rules. Change scope, decisions, steps and questions to match the user's instruction or what
verification showed. Leave `**Done**` items alone unless they were wrong. Report what changed in one or two lines.
