---
name: session-end
description: Use when ending, wrapping up or checkpointing a work session -- the user says they are done, wants a session log, wants to compact or clear, or wants a handoff. Writes one session log and prints a resume block for the user to pass to /compact.
---

# Session End

Writes one session log and prints a resume block. Run it before /compact and before switching tasks. The user
compacts rather than clears: the resume block becomes the compaction instructions, and the same conversation
continues after it.

## Step 1 -- Context

- Working directory. If it is a git repo: `git branch --show-current` and `git status --porcelain`. If the session
  touched several repos, note each branch.
- Slug: lowercase kebab-case, at most 5 words, from the session goal or the branch words.
- Date and time from the shell (`Get-Date -Format 'yyyy-MM-dd HH:mm'`), never from memory.

## Step 2 -- Reconcile the plan

Only when a plan file was loaded or named this session (via /plan, or a path under `~\.claude\plans\`). Take the
path from the conversation. Do not search the filesystem for one. If there is none, skip this step silently.

1. Read the plan. Find every status marker.
2. Mark an item done only if the work is verifiably finished.
3. Edit markers only, in the plan's own convention: `Open` -> `**Done**`, `- [ ]` -> `- [x]`, and the `## Status:` line.
   For plans written by the plan skill: also flip resolved questions to `**Done**` and record each answer once under
   Decisions, set the Status phase (Draft, Approved, In progress, Blocked, Complete), and append any new step or
   question at the end of its section with the next number. Never renumber or delete items. Never write dates,
   commit hashes or session references into the plan.
4. Report:
   ```
   Plan reconciled: <path>
     Marked complete: <item>
     Still open: N items
   ```
   If nothing changed: `Plan already up to date -- no changes made.`

If the plan cannot be read or written, report the error and continue to Step 3.

## Step 3 -- Session log

Location:
- If the vault tools exist (`mcp__vault-mcp__write_note`), write with `write_note` to `sessions/{slug}/session-YYYY-MM-DD.md`.
- Otherwise write the file to `~\.claude\session-logs\{slug}\session-YYYY-MM-DD.md`.

Every invocation creates its own file. Never append to an existing one. Count the files matching
`session-YYYY-MM-DD*.md` in the folder: 0 -> no suffix, 1 -> `_2`, 2 -> `_3`, and so on.

```markdown
---
type: log
status: active
domain: general
summary: "one sentence -- what this session worked on"
updated: YYYY-MM-DD
tags: [session]
---

# {slug} -- YYYY-MM-DD

## HH:MM

**Branch:** exact branch name, or none
**Closed:** HH:MM
**Session goal:** one sentence
**Picking up from:** the state at the start of this session

### Done
- specific bullet: file changed, decision reached, bug fixed *(verified: build ok / N tests / run output)*
- unverified work gets *(unverified)*; no vague bullets like "investigated issue" -- name the issue

### Decisions
- **what** -- why this over the alternatives -- what follows from it
(one bullet per non-trivial decision; omit obvious ones)

### Dead Ends
- what was tried -> failed because (specific reason)

### State at Close
- **Working:** what demonstrably functions
- **Blocked / open:** the blocker or open question, or "nothing"
- **Uncommitted changes:** file list or "none"

### Next Session -- Start Here
> **NEXT:** the single most important step, exact enough to run immediately

1. step 2
2. step 3

### Technical Facts
| Item | Value |
|------|-------|
| ports, paths, IDs -- only what cannot be found by reading code | ... |
```

- `updated:` is required and must be the same date as the log.
- Tags: `session` only. Do not add topic tags; they link a transient log into standing notes.
- Target 300-500 words. If git log or the code answers it, cut it.
- Mark environment-specific values (addresses, machine names, temp paths) `*(volatile -- verify)*`.
- If invoked mid-session, still write the log and call it a checkpoint.

## Step 4 -- Resume block

Print this to the conversation, not to a file. The user runs `/compact` with it as the argument, so it tells the
summary what to keep and tells the continuing session where to pick up.

```
=== RESUME: {slug} | YYYY-MM-DD ===
BRANCH: exact branch name, or none
STATUS: in-progress | blocked | ready | done

NEXT: single step, exact enough to execute without re-reading anything

BLOCKED: hard blocker, or omit

WAITING_ON: who -> what they need to do -> unblocks: X   (omit if nothing is pending)

AVOID:
- dead end -> why it failed   (only what a fresh session would likely retry; omit if none)

NON-OBVIOUS FACTS:
- values that cannot be inferred from code; mark volatile ones "(volatile -- verify)"

PREV_LOG: full path of the session log just written
-> Read PREV_LOG first to rebuild context before acting on NEXT.

ACTIVE_PLAN: full path of the plan reconciled in Step 2   (omit the line if no plan was active)
-> If present, read ACTIVE_PLAN before acting on NEXT.
=== END RESUME ===
```

Every line must be a fact the session after compaction would fail without. If the code, git log or the session log
answers it, cut it. NEXT and AVOID carry the most value.

## Step 5 -- Tell the user

```
Session log written:
  <full absolute path>

Resume block is above. Run /compact with it as the argument: /compact <resume block>
```
