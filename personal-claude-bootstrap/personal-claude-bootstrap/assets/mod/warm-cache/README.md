# warm-cache

A Claude Code mod that keeps the prompt cache warm while you are idle, so your next prompt reads the cache instead
of rewriting it.

While you are away it sends a cheap warm-up at 90% of the cache lifetime (54 minutes on a 1 hour cache). A warm-up is
a tool-less fork of the session that answers "ok"; nothing is added to your conversation. After the last warm-up it
can write the same log the session-end skill writes, while the cache is still warm: into the vault's `sessions/<slug>/`
folder if the vault-mcp server is installed, else into `~/.claude/session-logs/<slug>/`. It includes the resume block
to paste after `/clear`.

**These are unattended API calls on your account.** Set `cache_warming` to false to stop them.

## What you see

One row above the prompt: `cache ███████░░░ 41m  warm 2/3`. It turns yellow under a minute, and a red chip says
when the cache is cold. The `warm` count shows whenever `cache_warming` is on, `0/3` until the first warm-up; the
cache meter appears after the first request. `/warm-cache` prints the same figures as text.

## Rules

- The count resets only when a person types a prompt. Slash commands, task notifications and scheduled runs do not.
- Prompts under `min_warm_tokens` are never warmed.
- Warming stops, with one notice, if the machine slept past the window, a warm-up fails, a warm-up reads less than
  half the prompt from cache, or a price is set and the expected saving is under `min_gain_usd`.
- A model switch or a compaction resets the count to 0; the next request starts a new chain.
- Turn off Claude Code's idle compaction with `"idleCompaction": false` in `settings.json`. On a 200k+ token
  conversation it fires at about 54 minutes, the same slot as the first warm-up, and replaces the conversation the
  warm-up was keeping.
- At session start it sets `CLAUDE_CODE_PROMPT_CACHE_TTL=1h` unless you already chose a lifetime. A 1 hour cache write
  costs about twice a 5 minute one. Set `set_one_hour_cache` to false to keep the default.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `cache_warming` | true | Master switch |
| `warm_cap` | 3 | Warm-ups in a row (0 to 20) |
| `warm_at_pct` | 90 | Percent of the lifetime at which to warm (50 to 98) |
| `min_warm_tokens` | 20000 | Smallest prompt to warm |
| `summary_at_cap` | true | Write the session log after the last warm-up |
| `set_one_hour_cache` | true | Ask for a 1 hour cache |
| `input_price_per_mtok` | 0 | Optional input price in USD per million tokens; 0 disables the cost gate |
| `min_gain_usd` | 0.05 | With a price set, skip a warm-up expected to save less |

Set them under `pluginConfigs` in `settings.json`, or in the plugin's config menu.

## Install

```
claude plugin marketplace add <folder that holds this README>
claude plugin install warm-cache@personal-mods
```

## Test

```
claude plugin validate <folder>
claude plugin test <folder>
```

## Unverified

That a tool-less fork reads the cache and adds no transcript entry, and that the 1 hour env var reaches the engine,
must be checked live on a real session: a warm-up's usage should show `cache_read_input_tokens` close to the prompt size.
