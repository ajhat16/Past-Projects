# Bootstrap: set up this Claude Code account

You are a fresh Claude Code install on the owner's work Mac. This folder sets you up. Follow it in order.
The steps are ranked by immediate value, with cost and token management first.

## Rules for you

- Do one step at a time. After each step, report in two lines (what changed, what the Verify check showed) and wait
  for the owner's go-ahead before the next one.
- For each step, run its script with `--dry-run` first, show the owner what it would change, then run it for real.
  Every script backs up a file before changing it (`<file>.bak-N`) and merges into settings files instead of overwriting.
- Run scripts with `python3 scripts/NN-name.py [args]` from this folder. They need Python 3.9 or newer, which the
  Xcode Command Line Tools provide. Only step 7 needs 3.10 or newer.
- Ask the owner once whether to pass `--install-missing` (lets a script install missing tools through Homebrew).
  On a managed Mac Homebrew may be restricted; then the owner installs the tool through the company software portal.
- This is an employer's machine and account. Before a step that downloads software (2, 7, 8) or makes unattended
  API calls (4), ask the owner whether company policy allows it. If they are unsure, skip the step.
- Never put a credential, token or key in any file or command here. Nothing in this bundle needs one.
- If a Verify check fails, stop and report it. Do not work around it.
- Do not copy anything from a personal machine or a personal account into this one, and nothing from here to those.

## Start

Run `sh scripts/00-preflight.sh`. It only reports which tools are installed.

## Steps

| # | Step | Script | Needs | Why first |
|---|------|--------|-------|-----------|
| 1 | session-end and plan skills | `01-skills.py` | nothing | handoff between sessions stops re-reading context |
| 2 | status line (context, cost, clock) | `02-statusline.py` | node, git | makes spend and context visible |
| 3 | Explore agent on Haiku | `03-explore-agent.py` | nothing | cheaper searches |
| 4 | cache-warming mod | `04-cache-warm.py` | Claude Code with mods | avoids cache rewrites while idle |
| 5 | global CLAUDE.md and output style | `05-claude-md-style.py` | nothing | working rules and terse replies |
| 6 | command guards | `06-command-guards.py` | git | blocks `rm -rf` and commits on main |
| 7 | vault (Obsidian and vault-mcp) | `07-vault.py --vault-root <path>` | Python 3.10+ | typed, searchable notes |
| 8 | terminal and editor fonts | `08-terminal-fonts.py` | curl | looks and defaults |
| 9 | study system (flashcards) | `09-study-system.py --destination <path>` | nothing | flashcard-creator skill |
| 10 | /afk unattended mode | `10-afk.py` | steps 1 and 6 | leave a task running safely |
| 11 | extra skills (optional) | `11-extra-skills.py` | nothing | browser bookmark editing |

### Step notes

1. Restart is not needed. Verify: in a scratch folder run `/session-end`; a log file is written and a resume block prints.
2. Pins `ccstatusline@2.2.34` and installs `sl-extra.js` (context bar, 5-hour and weekly usage) to
   `~/.config/ccstatusline`. `npx` downloads the package from the npm registry on first use. Restart Claude Code to see it.
3. Verify with `/agents`.
4. The mod is already written (`assets/mod/warm-cache`). The script copies it to `~/.claude/mods/warm-cache`, adds
   it as the local marketplace `local-mods` and installs it. Before installing, run `claude plugin validate` and
   `claude plugin test` on the folder; both must pass. Restart Claude Code. Two checks only a live session can make:
   the row above the prompt shows cache time left, and after a real idle stretch one warm-up fires whose usage shows
   `cache_read_input_tokens` near the prompt size with no new transcript entry. Report both to the owner. If mods are
   not available on this account, say so and skip. Warm-ups are unattended API calls billed to the work account;
   `cache_warming = false` stops them. The script also sets `idleCompaction: false`, which would otherwise fire in
   the same slot as the first warm-up.
5. If a CLAUDE.md already exists the script leaves it and writes `CLAUDE.generic.md` beside it. Merge by hand.
   Also installs `keybindings.json` (Ctrl+Enter inserts a newline) unless one exists. Unverified whether every Mac
   terminal passes Ctrl+Enter through; `/terminal-setup` is the fallback.
6. The script runs the hook's self-test. Then in a scratch repo on `main`, confirm a commit is blocked.
7. Ask the owner where the vault should live (default `~/Documents/Vault`) and which domains they want, then edit
   `schema.domains` in `~/.claude/vault-mcp/config.json`. The vault holds work notes: keep it out of any folder that
   syncs to a personal cloud. The script builds a venv in `~/.claude/vault-mcp/.venv`, installs the packages from
   PyPI into it and runs the vault tests; they must pass. macOS may ask whether the terminal can access Documents.
   Restart Claude Code, then ask it to write a note with `type: banana` and confirm it is rejected with the reason.
8. Quit IntelliJ first. Downloads Fira Code from GitHub and checks its hash, then sets it in Terminal, VS Code and
   IntelliJ. macOS asks once whether the terminal may control Terminal. iTerm2 and other terminals: set the font by hand.

9. Default destination is `~/Documents/study-system`. The script never overwrites `existing_cards.txt` or
   `flashcards_output.txt` once they exist there. The flashcard-creator skill is project-level, so start Claude Code
   inside that folder to use it. The card files start empty.
10. `/afk <task and done-check>` lets Claude carry a task in auto mode while the owner is away. It works on an
    `afk/` branch, commits locally, and defers pushes, PRs, publishes and history-discarding git commands to a list.
    User-invoked only.
11. `browser-bookmarks` reads and edits Brave, Chrome and Edge bookmark files, with a backup on every write.
    Closing a browser from the script makes macOS ask once whether the terminal may control it.
    Another skill worth adding by hand if the owner edits video: `ffmpeg-skill`
    (https://github.com/kajisho5/ffmpeg-skill, needs FFmpeg 6.1+).

## Layout

```
scripts/   00-preflight.sh, 01-skills.py ... 11-extra-skills.py, lib/common.py
assets/    everything the scripts install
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
