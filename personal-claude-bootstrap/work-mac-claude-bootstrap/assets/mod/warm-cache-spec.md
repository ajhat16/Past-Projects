# warm-cache: behavior spec

The design that the `warm-cache` mod (in `warm-cache/`) implements: it keeps the prompt cache warm while the user is
idle, so the next prompt reads the cache instead of rewriting it. Change this file and the mod together.

## Why

A cache read costs about 0.1x the input price. A cache write costs 1.25x (5 minute lifetime) or 2x (1 hour lifetime).
After an idle gap longer than the lifetime the whole prompt is rewritten. A cheap warm-up just before expiry
costs about 0.1x and defers that rewrite.

## Reference to read first

- Claude Code's own docs for mods, `promptCacheTtl` and `CLAUDE_CODE_PROMPT_CACHE_TTL`. Confirm the current
  names and precedence; do not trust this file for them.
- The public project https://github.com/paulbkim-dev/claude-code-cache-warmer (read `hooks/` and its README).
  Confirm its LICENSE before borrowing any structure, and keep its notice if you do.

## Behavior

1. **Lifetime.** At session start, if the user has not chosen a cache lifetime (no env var, no setting), set the
   1 hour lifetime for the main conversation. Never touch subagents. Respect a forced 5 minute setting.
2. **Warm-up.** While the user is idle, at 90% of the lifetime since the last real request (54 minutes on 1 hour,
   4 minutes 30 seconds on 5 minutes), send a warm-up: a tool-less fork of the current conversation whose prompt asks
   for the single word "ok". It must not add anything to the visible conversation or the transcript.
3. **Cap.** At most 3 warm-ups in a row. Only a prompt typed by the person resets the count. Slash commands,
   task notifications, scheduled or looped runs and plugin-injected prompts do not.
4. **Minimum size.** If the prompt is under 20,000 tokens, do not warm.
5. **Stop conditions.** Stop the chain, and say why once, when: the machine slept past the window; a warm-up fails;
   a warm-up reads less than half the prompt from cache; the model is switched or the conversation is compacted
   (these clear the chain, and the next real request starts a new one).
6. **Cost gate.** Before each warm-up compute
   `gain = p_return * tokens * (write_mult - read_mult) - tokens * read_mult`, in dollars at the model's input
   price. Warm only if `gain >= min_gain_usd`. Use `p_return = 1.0` while a turn is running and `0.15` when idle.
   If the input price is not exposed by the engine, skip the gate and rely on the minimum size. (The idle
   probability and the 0.05 default threshold come from the public project; confirm them there.)
7. **Session log at the cap.** If `summary_at_cap` is on, the slot after the last warm-up forks the warm
   conversation to write the same log the session-end skill writes (Done, Decisions, Dead Ends, State at Close,
   Next Session, Technical Facts, resume block), into the vault's `sessions/<slug>/` folder if the vault-mcp server
   is installed, else `~/.claude/session-logs/<slug>/`, named `session-YYYY-MM-DD[_N].md`, then stops. It never
   overwrites an existing log. It never runs `/clear` or resumes anything for the user.
8. **Visibility.** Show one status line near the prompt: cache time left and warm-ups sent (`..oo` style dots).
   Show a clear notice when the cache is cold and when warming stops. Keep redraws to once a minute, and once a
   second only in the last minute.

## Options (all user settings; none hardcoded)

| Option | Default | Meaning |
|---|---|---|
| `cache_warming` | true | Master switch. False sends nothing. |
| `warm_cap` | 3 | Warm-ups in a row while idle. |
| `warm_at_pct` | 90 | Percent of the lifetime at which to warm. |
| `min_warm_tokens` | 20000 | Do not warm smaller prompts. |
| `summary_at_cap` | true | Write the session log after the last warm-up. |
| `min_gain_usd` | 0.05 | Cost gate threshold. |

State the unattended cost plainly in the README: warm-ups are real API calls on the user's account.

## Acceptance tests

1. Idle past 90% of the lifetime: exactly one warm-up fires; the transcript is unchanged; the response's usage shows
   `cache_read_input_tokens` close to the prompt size.
2. Three warm-ups, then the session log appears, then nothing more is sent.
3. A typed prompt resets the count; a slash command does not.
4. A prompt under the minimum size is never warmed.
5. A simulated clock jump past the window stops warming with a notice.
6. A failing warm-up stops the chain with a notice and does not retry.
7. `cache_warming = false` sends nothing.
8. The mod's own test suite passes and `claude plugin validate` is clean.

## Unverified until run live

- A tool-less fork reads the cache and adds no transcript entry on the version in use.
- The 1 hour env var reaches the engine (a response shows `ephemeral_1h_input_tokens` above zero).
