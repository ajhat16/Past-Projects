# Bootstrap: set up this Claude Code account

You are a fresh Claude Code install on the owner's personal Windows machine. This folder sets you up. Follow it in order.
The steps are ranked by immediate value, with cost and token management first.

## Rules for you

- Do one step at a time. After each step, report in two lines (what changed, what the Verify check showed) and wait
  for the owner's go-ahead before the next one.
- For each step, run its script with `-WhatIf` first, show the owner what it would change, then run it for real.
  Every script backs up a file before changing it (`<file>.bak-N`) and merges into settings files instead of overwriting.
- Run scripts with `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\NN-name.ps1 [args]` from this folder.
  Before step 8 only Windows PowerShell 5.1 exists, and the scripts support it.
- Ask the owner once whether to pass `-InstallMissing` (lets a script install missing tools through winget).
- Never put a credential, token or key in any file or command here. Nothing in this bundle needs one.
- If a Verify check fails, stop and report it. Do not work around it.
- Do not copy anything from another machine or from an employer account into this one.

## Start

Run `scripts\00-preflight.ps1`. It only reports which tools are installed.

## Steps

| # | Step | Script | Needs | Why first |
|---|------|--------|-------|-----------|
| 1 | session-end and plan skills | `01-skills.ps1` | nothing | handoff between sessions stops re-reading context |
| 2 | status line (context, cost, clock) | `02-statusline.ps1` | node, git | makes spend and context visible |
| 3 | Explore agent on Haiku | `03-explore-agent.ps1` | nothing | cheaper searches |
| 4 | cache-warming mod | `04-cache-warm.ps1` | Claude Code with mods | avoids cache rewrites while idle |
| 5 | global CLAUDE.md and output style | `05-claude-md-style.ps1` | nothing | working rules and terse replies |
| 6 | command guards | `06-command-guards.ps1` | python, git | blocks `rm -rf` and commits on main |
| 7 | vault (Obsidian and vault-mcp) | `07-vault.ps1 -VaultRoot <path>` | python | typed, searchable notes |
| 8 | PowerShell 7, terminal, fonts | `08-terminal-fonts.ps1` | winget | looks and defaults |
| 9 | study system (flashcards) | `09-study-system.ps1 -Destination <path>` | nothing | flashcard-creator skill |
| 10 | /afk unattended mode | `10-afk.ps1` | python, steps 1 and 6 | leave a task running safely |
| 11 | extra skills (optional) | `11-extra-skills.ps1` | python | browser bookmark editing |

### Step notes

1. Restart is not needed. Verify: in a scratch folder run `/session-end`; a log file is written and a resume block prints.
2. Pins `ccstatusline@2.2.34` and installs `sl-extra.js` (context bar, 5-hour and weekly usage) to
   `~\.config\ccstatusline`. Restart Claude Code to see it.
3. Verify with `/agents`.
4. The mod is already written (`assets\mod\warm-cache`). The script copies it to `~\.claude\mods\warm-cache`, adds
   it as the local marketplace `personal-mods` and installs it. Before installing, run `claude plugin validate` and
   `claude plugin test` on the folder; both must pass. Restart Claude Code. Two checks only a live session can make:
   the row above the prompt shows cache time left, and after a real idle stretch one warm-up fires whose usage shows
   `cache_read_input_tokens` near the prompt size with no new transcript entry. Report both to the owner. If mods are
   not available on this account, say so and skip. Warm-ups are unattended API calls; `cache_warming = false` stops them.
   The script also sets `idleCompaction: false`, which would otherwise fire in the same slot as the first warm-up.
5. If a CLAUDE.md already exists the script leaves it and writes `CLAUDE.generic.md` beside it. Merge by hand.
   Also installs `keybindings.json` (Ctrl+Enter inserts a newline) unless one exists.
6. The script runs the hook's self-test. Then in a scratch repo on `main`, confirm a commit is blocked.
7. Ask the owner where the vault should live (default `Documents\Vault`) and which domains they want, then edit
   `schema.domains` in `~\.claude\vault-mcp\config.json`. The script runs the vault tests; they must pass. Restart
   Claude Code, then ask it to write a note with `type: banana` and confirm it is rejected with the reason.
8. Close IntelliJ and VS Code first. Run once with `-InstallMissing`. Verify in a new Windows Terminal window.

9. Default destination is `Documents\study-system`. The script never overwrites `existing_cards.txt` or
   `flashcards_output.txt` once they exist there. The flashcard-creator skill is project-level, so start Claude Code
   inside that folder to use it. The card files start empty.
10. `/afk <task and done-check>` lets Claude carry a task in auto mode while the owner is away. It works on an
    `afk/` branch, commits locally, and defers pushes, PRs, publishes and history-discarding git commands to a list.
    User-invoked only.
11. `browser-bookmarks` reads and edits Brave, Chrome and Edge bookmark files, with a backup on every write.
    Another skill worth adding by hand if the owner edits video: `ffmpeg-skill`
    (https://github.com/kajisho5/ffmpeg-skill, needs FFmpeg 6.1+).

## Layout

```
scripts\   00-preflight ... 11-extra-skills, lib\common.ps1
assets\    everything the scripts install
```

## First-week habits

Tell the owner these once, after the last step.

- Run `/init` in each repo. It writes a project CLAUDE.md so later sessions skip re-discovering the layout.
- Shift+Tab cycles permission modes: default, accept edits, plan, auto. Plan mode for anything with 3+ steps.
- `/context` shows what fills the window. `/compact` with a short note when it passes half; `/session-end` first.
- `/model` and effort: pick at session start. Switching mid-session throws away the prompt cache.
- `/fewer-permission-prompts` after a few days turns repeated read-only approvals into an allowlist.
- Esc stops Claude mid-turn. Esc twice rewinds to an earlier message.
- `/code-review` before committing a change that matters.
