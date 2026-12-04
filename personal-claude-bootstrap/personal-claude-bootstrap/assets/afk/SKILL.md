---
name: afk
description: Unattended mode. The user is leaving the desk and wants Claude to carry a task as far as it safely can in auto mode, deferring anything outward-facing or irreversible. User-invoked only, as /afk <task and done-criteria>.
argument-hint: "[task and done-criteria]"
disable-model-invocation: true
hooks:
  PreToolUse:
    - matcher: "Bash|PowerShell|Write|Edit|NotebookEdit"
      hooks:
        - type: command
          command: 'python "__AWAY_GUARDS__"'
          timeout: 5
---

# AFK -- unattended work

The user has left. Nobody will answer a question or a permission prompt until they return. Carry the task below
as far as it can go without doing anything they could not undo or would not want done in their name.

Task: $ARGUMENTS

These instructions stay in force until the task ends, including after compaction. A guard hook
(`~/.claude/hooks/away-guards.py`) is active for the rest of this session and blocks pushes, PRs, releases,
publishes and history-discarding git commands. A message starting `AFK: deferred`
comes from that hook.

## 1. Preflight

1. Auto mode must be active (a system reminder says so). If it is not, print one line --
   `AFK aborted: switch to auto mode (Shift+Tab) and re-run /afk.` -- and stop. In any other mode every action waits
   for a prompt nobody will answer.
2. Print the task contract, then start immediately. Do not wait for confirmation; the user may already be gone.
   ```
   AFK CONTRACT
   Goal:        one sentence
   Done when:   a command that passes or fails (tests, build, script) -- or "no objective check; stopping at <point>"
   In scope:    files/dirs
   Out of scope: anything not needed for the goal
   ```
   If the task is ambiguous, choose the narrowest reasonable reading and record it as a decision.
3. Git: if the repo is on main, master, develop or development, `git switch -c afk/<slug>`. If the tree has
   uncommitted changes, never stage, revert or overwrite those files; work around them and list them in the report.

## 2. Which CLAUDE.md rules are suspended

For this task only, these global rules are suspended because they assume the user is present:
- "Do not move several steps ahead at once" and "The user directs next steps" -- proceed through every step of the task.
- "Features and architecture: gate on explicit approval" and "Enter plan mode for any non-trivial task" -- write the
  plan to `~/.claude/plans/` as a file, then execute it. Do not enter plan mode; nobody can approve it.
- "Ask at most one precise question" -- ask none. Decide and log (section 5).

Every other rule stays in force: verification before claims, credentials, ASCII-only code, simplicity, scope. Rules
that say "confirm with the user first" become "do not do it; defer it".

## 3. Allowed and deferred

Allowed without asking:
- Read anything. Edit and create files inside the scope.
- Local builds, tests, linters, formatters. Installing dependencies already declared in a manifest or lockfile.
- Read-only web lookups for documentation.
- Commits on the `afk/` branch after each step that passes its check, with the commit attribution trailer.

Deferred -- never run; record the exact command or change instead:
- Anything the guard hook blocks.
- Sending messages, emails, comments or posts anywhere. Spending money. Creating or rotating credentials.
- Adding a new dependency that is not already declared.
- Deleting files Claude did not create in this task. Touching paths outside the repo (except plans and logs).
- Changing permission mode, settings, hooks, skills or any CLAUDE.md.
- Any irreversible choice, or a real change of scope.

## 4. When something is blocked

A block comes from the guard hook, from the auto-mode classifier, or from `command-guards.py`.
- Never retry a blocked action rephrased, split up, wrapped in a script or through another tool. That is evasion, and
  3 classifier blocks in a row pause auto mode, which stalls the session until the user returns.
- Record it in the deferred list: the exact command, why it is needed, and what it unblocks.
- Switch to other work in scope. After 2 blocks on the same line of work, abandon that line.

## 5. Decisions

When a choice comes up: take the reversible, conventional option that is consistent with the codebase. Log it as
`decision -- chosen over <alternative> -- because <reason>`. If the choice is irreversible, or the options lead to
substantially different work, defer it and continue with whatever does not depend on it.

## 6. When to stop

Stop when any of these is true:
- The done-check passes. Run it one final time from a clean state and keep the output.
- Everything that remains is deferred or depends on deferred items.
- The same failure has survived 3 attempts that took genuinely different approaches. Record what each attempt tried.

Context size is never a reason to stop; the harness handles compaction. Never end a turn on a plan or a promise.
If the final paragraph describes work Claude could do now, do it first.

## 7. Finish

1. Run the `session-end` workflow (session log and resume block). In the log's Done section, include the verification
   output. Add this section to the log, after Dead Ends:
   ```
   ### Deferred actions
   - `exact command` -- why -- unblocks: X
   ```
2. Print the report to the conversation:
   ```
   AFK REPORT
   Result:    done | partial | blocked
   Branch:    afk/<slug>  (N commits)
   Verified:  the done-check command and its result
   Deferred:  N actions -- see log
   Decisions: N -- see log
   Untouched uncommitted files: list, or none
   Note: the AFK guard hook stays active in this session. Push from a fresh session.
   ```
3. If the `PushNotification` tool is available, send one line: result, branch, deferred count.
