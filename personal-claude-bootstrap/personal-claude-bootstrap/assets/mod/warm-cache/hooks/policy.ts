// Pure decisions and text for warm-cache. No engine calls, so register.ts and the tests share it.

export type Ttl = '5m' | '1h'
export const TTL_MS: Record<Ttl, number> = { '5m': 300_000, '1h': 3_600_000 }

// ---- settings ---------------------------------------------------------------------------------

export interface Settings {
  enabled: boolean
  cap: number
  warmAtPct: number
  minTokens: number
  summaryAtCap: boolean
  setOneHour: boolean
  pricePerMtok: number
  minGainUsd: number
}

export const DEFAULTS: Settings = {
  enabled: true,
  cap: 3,
  warmAtPct: 90,
  minTokens: 20_000,
  summaryAtCap: true,
  setOneHour: true,
  pricePerMtok: 0,
  minGainUsd: 0.05,
}

const num = (v: unknown, fallback: number, lo: number, hi: number): number => {
  const n = typeof v === 'string' && v.trim() !== '' ? Number(v) : v
  return typeof n === 'number' && Number.isFinite(n) ? Math.min(hi, Math.max(lo, n)) : fallback
}
const flag = (v: unknown, fallback: boolean): boolean => (typeof v === 'boolean' ? v : fallback)

// Every value is clamped, so a bad entry in settings cannot turn warming into a loop.
export function readSettings(options: Readonly<Record<string, unknown>> | undefined): Settings {
  const o = options ?? {}
  return {
    enabled: flag(o.cache_warming, DEFAULTS.enabled),
    cap: Math.round(num(o.warm_cap, DEFAULTS.cap, 0, 20)),
    warmAtPct: num(o.warm_at_pct, DEFAULTS.warmAtPct, 50, 98),
    minTokens: Math.round(num(o.min_warm_tokens, DEFAULTS.minTokens, 0, 1_000_000)),
    summaryAtCap: flag(o.summary_at_cap, DEFAULTS.summaryAtCap),
    setOneHour: flag(o.set_one_hour_cache, DEFAULTS.setOneHour),
    pricePerMtok: num(o.input_price_per_mtok, 0, 0, 1000),
    minGainUsd: num(o.min_gain_usd, DEFAULTS.minGainUsd, 0, 1000),
  }
}

// ---- cache lifetime ---------------------------------------------------------------------------

const isTruthy = (v: unknown): boolean =>
  typeof v === 'string' && v.trim() !== '' && !['0', 'false', 'no', 'off'].includes(v.trim().toLowerCase())
const asTtl = (v: unknown): Ttl | undefined => (v === '5m' || v === '1h' ? v : undefined)

// The lifetime the person already chose, in the order the engine applies them; null when nothing was chosen.
export function chosenTtl(i: {
  force?: string | null
  env?: string | null
  setting?: unknown
  oneHour?: string | null
}): { ttl: Ttl; source: string } | null {
  if (isTruthy(i.force)) return { ttl: '5m', source: 'FORCE_PROMPT_CACHING_5M' }
  const env = asTtl(i.env)
  if (env) return { ttl: env, source: 'CLAUDE_CODE_PROMPT_CACHE_TTL' }
  const setting = asTtl(i.setting)
  if (setting) return { ttl: setting, source: 'promptCacheTtl setting' }
  if (isTruthy(i.oneHour)) return { ttl: '1h', source: 'ENABLE_PROMPT_CACHING_1H' }
  return null
}

// ---- cache clock ------------------------------------------------------------------------------

export type CacheState = 'unknown' | 'warm' | 'low' | 'cold'
const LOW_MS = 60_000

export function cacheState(i: { lastRequestAt: number; ttl: Ttl; now: number; isCold: boolean }): {
  state: CacheState
  leftMs: number
} {
  if (i.isCold) return { state: 'cold', leftMs: 0 }
  if (!i.lastRequestAt) return { state: 'unknown', leftMs: 0 }
  const leftMs = TTL_MS[i.ttl] - (i.now - i.lastRequestAt)
  if (leftMs <= 0) return { state: 'cold', leftMs: 0 }
  return { state: leftMs < LOW_MS ? 'low' : 'warm', leftMs }
}

export function fmtClock(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / 1000))
  const s = total % 60
  return Math.floor(total / 60) + ':' + (s < 10 ? '0' : '') + s
}

export function fmtTokens(n: number): string {
  if (n < 1000) return String(n)
  if (n < 1_000_000) return Math.round(n / 1000) + 'k'
  return (n / 1_000_000).toFixed(1).replace(/\.0$/, '') + 'M'
}

// ---- when to act ------------------------------------------------------------------------------

export const SUMMARY_MIN_LEFT_MS = 180_000
const SUMMARY_SLACK_MS = 30_000
// Chance the person comes back before the cache would have expired anyway.
export const P_RETURN_IDLE = 0.15
const WRITE_MULT: Record<Ttl, number> = { '5m': 1.25, '1h': 2 }
const READ_MULT = 0.1

export const warmDueAt = (lastRequestAt: number, ttl: Ttl, s: Settings): number =>
  lastRequestAt + (TTL_MS[ttl] * s.warmAtPct) / 100

// Past the midpoint between the due time and expiry the window is missed (the machine slept): stop, do not warm.
export const warmLateAt = (lastRequestAt: number, ttl: Ttl, s: Settings): number => {
  const due = (TTL_MS[ttl] * s.warmAtPct) / 100
  return lastRequestAt + due + (TTL_MS[ttl] - due) / 2
}

// The resume note takes the slot the next warm-up would have had, or earlier so the fork still has cache to read.
export const noteDueAt = (lastRequestAt: number, ttl: Ttl, s: Settings): number =>
  lastRequestAt + Math.min((TTL_MS[ttl] * s.warmAtPct) / 100, TTL_MS[ttl] - SUMMARY_MIN_LEFT_MS - SUMMARY_SLACK_MS)

// Expected saving of one warm-up, in dollars: the rewrite it may avoid, minus what it costs to send.
export function expectedGainUsd(tokens: number, ttl: Ttl, pReturn: number, pricePerMtok: number): number {
  const perToken = pricePerMtok / 1_000_000
  return pReturn * tokens * (WRITE_MULT[ttl] - READ_MULT) * perToken - tokens * READ_MULT * perToken
}

// With no price the gate is open; the size limit still applies.
export const worthWarming = (tokens: number, ttl: Ttl, s: Settings): boolean =>
  s.pricePerMtok <= 0 || expectedGainUsd(tokens, ttl, P_RETURN_IDLE, s.pricePerMtok) >= s.minGainUsd

export type ChainStatus = 'none' | 'scheduled' | 'stopped' | 'capped'
export type Action =
  | { kind: 'idle' }
  | { kind: 'warm' }
  | { kind: 'note' }
  | { kind: 'finish' }
  | { kind: 'stop'; reason: string }

export interface DecideInput {
  now: number
  lastRequestAt: number
  ttl: Ttl
  status: ChainStatus
  count: number
  anchorTokens: number
  hasNote: boolean
  isBusy: boolean
  s: Settings
}

// One decision per tick. Everything the clock and the chain say lives here.
export function decide(i: DecideInput): Action {
  const { s } = i
  if (!s.enabled || i.isBusy || !i.lastRequestAt || i.status !== 'scheduled' || i.anchorTokens < s.minTokens) {
    return { kind: 'idle' }
  }
  const age = i.now - i.lastRequestAt

  if (i.count >= s.cap) {
    if (!s.summaryAtCap || i.hasNote) return { kind: 'finish' }
    if (i.now < noteDueAt(i.lastRequestAt, i.ttl, s)) return { kind: 'idle' }
    if (TTL_MS[i.ttl] - age < SUMMARY_MIN_LEFT_MS) return { kind: 'stop', reason: 'too little cache left to write the note' }
    return { kind: 'note' }
  }

  if (i.now < warmDueAt(i.lastRequestAt, i.ttl, s)) return { kind: 'idle' }
  if (i.now > warmLateAt(i.lastRequestAt, i.ttl, s)) return { kind: 'stop', reason: 'the warm-up window was missed' }
  if (!worthWarming(i.anchorTokens, i.ttl, s)) return { kind: 'stop', reason: 'a warm-up costs more than it should save' }
  return { kind: 'warm' }
}

// ---- warm-up results and prompts --------------------------------------------------------------

export interface Usage {
  input_tokens: number
  cache_read_input_tokens: number
  cache_creation_input_tokens: number
}

export const promptTokens = (u: Usage): number => u.input_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens

// A warm-up counts only if it read at least half of the prompt it was warming from the cache.
export const wasWarmed = (anchorTokens: number, u: Usage | undefined): boolean =>
  !!u && u.cache_read_input_tokens * 2 >= anchorTokens

const PERSON_KINDS = ['composer', 'bridge', 'sdk', 'slack-ping']

// A prompt from a person. Slash commands and task notifications do not count as someone being there.
export function isPersonPrompt(kind: string, text: string): boolean {
  const t = text.trimStart()
  return PERSON_KINDS.includes(kind) && !t.startsWith('/') && !t.startsWith('<task-notification>')
}

export const WARM_PROMPT =
  'This is a cache warm-up from the warm-cache mod, not a question. Reply with the single word: ok. Use no tools.'

// The cap-time fork writes the same log the session-end skill writes.
export const SESSION_LOG_PROMPT = [
  'Write the session log for this session so a fresh agent can resume with no other context. Use no tools. Output exactly:',
  'line 1: "SLUG: " then a lowercase kebab-case name for the work, at most 5 words;',
  'line 2: "SUMMARY: " then one sentence, with no double quotes;',
  'then a blank line, then Markdown with these sections, dense and specific, no vague bullets:',
  '### Done (what changed or was decided; mark each item verified or unverified);',
  '### Decisions (what, why, what follows);',
  '### Dead Ends (what was tried and why it failed);',
  '### State at Close (working; blocked or open; uncommitted changes);',
  '### Next Session -- Start Here (one NEXT line exact enough to run, then follow-on steps);',
  '### Technical Facts (a table of item and value, only what the code cannot answer);',
  '### Resume block (a fenced block that starts "=== RESUME: <slug> ===" and holds BRANCH, STATUS, NEXT, AVOID,',
  'NON-OBVIOUS FACTS, and ends "=== END RESUME ===").',
  'Leave out anything git or the code answers. Redact keys, passwords, tokens and personal data.',
].join(' ')

// Lowercase kebab-case, at most 5 words; 'session' when nothing usable is left.
export function kebab(text: string): string {
  const words = text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .split('-')
    .filter(Boolean)
    .slice(0, 5)
  return words.length ? words.join('-') : 'session'
}

// Split the fork's reply into its two header lines and the body.
export function parseLogReply(text: string): { slug: string; summary: string; body: string } {
  const lines = text.trim().split('\n')
  let slug = ''
  let summary = ''
  let at = 0
  for (; at < Math.min(lines.length, 6); at++) {
    const line = (lines[at] ?? '').trim()
    if (/^SLUG:/i.test(line)) slug = line.replace(/^SLUG:\s*/i, '')
    else if (/^SUMMARY:/i.test(line)) summary = line.replace(/^SUMMARY:\s*/i, '')
    else if (line !== '') break
  }
  return {
    slug: kebab(slug),
    summary: summary.replace(/["\r\n]+/g, ' ').replace(/\s+/g, ' ').trim() || 'Automatic session log written at the cache warm-up cap',
    body: lines.slice(at).join('\n').trim(),
  }
}

// session-YYYY-MM-DD.md, then _2, _3 for later logs on the same day in the same folder.
export function logName(date: string, existing: readonly string[]): string {
  const taken = existing.filter((n) => new RegExp('^session-' + date + '(_\\d+)?\\.md$').test(n)).length
  return taken === 0 ? 'session-' + date + '.md' : 'session-' + date + '_' + (taken + 1) + '.md'
}

const two = (n: number): string => (n < 10 ? '0' : '') + n

export function dateOf(ms: number): string {
  const d = new Date(ms)
  return d.getFullYear() + '-' + two(d.getMonth() + 1) + '-' + two(d.getDate())
}

export function timeOf(ms: number): string {
  const d = new Date(ms)
  return two(d.getHours()) + ':' + two(d.getMinutes())
}

// A log that satisfies the vault schema and the session-end layout.
export function buildLog(i: { slug: string; summary: string; body: string; now: number }): string {
  const date = dateOf(i.now)
  const time = timeOf(i.now)
  return [
    '---',
    'type: log',
    'status: active',
    'domain: general',
    'summary: "' + i.summary + '"',
    'updated: ' + date,
    'tags: [session]',
    '---',
    '',
    '# ' + i.slug + ' -- ' + date,
    '',
    '## ' + time,
    '',
    '**Closed:** ' + time + ' (written automatically at the cache warm-up cap)',
    '',
    i.body,
    '',
  ].join('\n')
}

// ---- the status row ---------------------------------------------------------------------------

export interface Piece {
  text: string
  color?: string
  dimColor?: boolean
  bold?: boolean
  backgroundColor?: string
}

const CALM = { color: 'green', dimColor: true }
const chip = (backgroundColor: string, text: string): Piece => ({
  text: ' ' + text + ' ',
  backgroundColor,
  color: backgroundColor === 'red' ? 'white' : 'black',
  bold: true,
})
const SEGMENTS = 10
const meter = (filled: number): string => '\u2588'.repeat(filled) + '\u2591'.repeat(SEGMENTS - filled)

export function cachePieces(c: { state: CacheState; leftMs: number; ttl: Ttl }): Piece[] {
  if (c.state === 'unknown') return []
  if (c.state === 'cold') return [chip('red', 'cache cold')]
  const style = c.state === 'low' ? { color: 'yellow' } : CALM
  const filled = Math.max(1, Math.round((c.leftMs / TTL_MS[c.ttl]) * SEGMENTS))
  const left = c.state === 'low' ? fmtClock(c.leftMs) : Math.floor(c.leftMs / 60_000) + 'm'
  return [{ text: 'cache ' + meter(filled) + ' ' + left, ...style }]
}

export function warmPieces(i: {
  enabled: boolean
  status: ChainStatus
  count: number
  cap: number
  hasNote: boolean
  noteFailed: boolean
}): Piece[] {
  if (!i.enabled || i.status === 'none') return []
  const out: Piece[] = []
  if (i.status === 'stopped') out.push(chip('yellow', 'warm stopped'))
  else out.push({ text: 'warm ' + Math.min(i.count, i.cap) + '/' + i.cap, ...CALM })
  if (i.hasNote) out.push({ text: ' note saved', ...CALM })
  if (i.noteFailed) out.push(chip('yellow', 'note not saved'))
  return out
}
