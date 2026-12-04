declare module 'claude-code' {
  interface PluginState {
    'warm-cache': {
      // When the last main-thread request ran (clock ms; 0 = none yet) and whether the cache is known to be gone.
      clock: {
        lastRequestAt: number
        isCold: boolean
      }
      // The warming chain: idle warm-ups since the last main-thread request.
      // none: no chain yet (or a compaction, model switch or session end cleared it)
      // scheduled: warm-ups are due while idle
      // stopped: ended early, see stopReason, until the next main-thread request
      // capped: the cap was reached and the resume note slot has passed
      chain: {
        status: 'none' | 'scheduled' | 'stopped' | 'capped'
        count: number
        // Prompt tokens the next warm-up must read at least half of from the cache.
        anchorTokens: number
        // Bumped on every re-anchor. A fork that returns under another generation is stale and applies nothing.
        generation: number
        stopReason?: string
        // Resume note written since the person's last prompt ('' = the save failed).
        notePath?: string
      }
      // The cache lifetime and where it came from. A new conversation resets the clock, not this.
      lifetime: {
        ttl: '5m' | '1h' | null
        source: string
        // This mod set CLAUDE_CODE_PROMPT_CACHE_TTL.
        isOurs: boolean
      }
    }
  }
}
