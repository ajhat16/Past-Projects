import { expect, test } from 'claude-code/testing'

import {
  DEFAULTS,
  TTL_MS,
  cacheState,
  chosenTtl,
  decide,
  expectedGainUsd,
  isPersonPrompt,
  noteDueAt,
  readSettings,
  warmDueAt,
  warmLateAt,
  wasWarmed,
  buildLog,
  kebab,
  logName,
  parseLogReply,
} from '../hooks/policy'
import type { DecideInput } from '../hooks/policy'

const s = DEFAULTS
const T0 = 1_000_000
const base: DecideInput = {
  now: T0,
  lastRequestAt: T0,
  ttl: '1h',
  status: 'scheduled',
  count: 0,
  anchorTokens: 100_000,
  hasNote: false,
  isBusy: false,
  s,
}
const at = (ms: number, over: Partial<DecideInput> = {}): DecideInput => ({ ...base, now: T0 + ms, ...over })

test('waits until 90 percent of the lifetime, then warms', async () => {
  expect(warmDueAt(T0, '1h', s)).toBe(T0 + 54 * 60_000)
  expect(warmDueAt(T0, '5m', s)).toBe(T0 + 270_000)
  expect(decide(at(53 * 60_000)).kind).toBe('idle')
  expect(decide(at(54 * 60_000)).kind).toBe('warm')
})

test('a missed window stops warming instead of warming a dead cache', async () => {
  const late = warmLateAt(T0, '1h', s) - T0
  expect(decide(at(late)).kind).toBe('warm')
  expect(decide(at(late + 1))).toEqual({ kind: 'stop', reason: 'the warm-up window was missed' })
})

test('nothing happens when off, busy, small, unanchored or not scheduled', async () => {
  const due = 54 * 60_000
  expect(decide(at(due, { s: { ...s, enabled: false } })).kind).toBe('idle')
  expect(decide(at(due, { isBusy: true })).kind).toBe('idle')
  expect(decide(at(due, { anchorTokens: 19_999 })).kind).toBe('idle')
  expect(decide(at(due, { lastRequestAt: 0 })).kind).toBe('idle')
  for (const status of ['none', 'stopped', 'capped'] as const) expect(decide(at(due, { status })).kind).toBe('idle')
})

test('at the cap the log takes the next slot, once', async () => {
  expect(s.cap).toBe(3)
  const capped = { count: 3 }
  expect(decide(at(10 * 60_000, capped)).kind).toBe('idle')
  expect(decide(at(54 * 60_000, capped)).kind).toBe('note')
  expect(decide(at(54 * 60_000, { ...capped, hasNote: true })).kind).toBe('finish')
  expect(decide(at(54 * 60_000, { ...capped, s: { ...s, summaryAtCap: false } })).kind).toBe('finish')
})

test('the note is refused when too little cache is left for the fork', async () => {
  const late = 59 * 60_000
  // Past the note slot with under 3 minutes left on a 1 hour cache.
  expect(decide(at(late, { count: 3 })).kind).toBe('stop')
})

test('the note slot opens early on a short lifetime', async () => {
  expect(noteDueAt(T0, '5m', s)).toBe(T0 + 90_000)
  expect(noteDueAt(T0, '1h', s)).toBe(T0 + 54 * 60_000)
})

test('the cost gate is open without a price and closes when the saving is too small', async () => {
  const due = 54 * 60_000
  expect(decide(at(due)).kind).toBe('warm')
  const priced = { ...s, pricePerMtok: 3 }
  expect(expectedGainUsd(20_000, '1h', 0.15, 3)).toBeLessThan(0.05)
  expect(decide(at(due, { s: priced, anchorTokens: 20_000 })).kind).toBe('stop')
  expect(decide(at(due, { s: priced, anchorTokens: 400_000 })).kind).toBe('warm')
})

test('a warm-up counts only if it read half the prompt from the cache', async () => {
  const usage = (read: number) => ({ input_tokens: 10, cache_read_input_tokens: read, cache_creation_input_tokens: 0 })
  expect(wasWarmed(100_000, usage(50_000))).toBe(true)
  expect(wasWarmed(100_000, usage(49_999))).toBe(false)
  expect(wasWarmed(100_000, undefined)).toBe(false)
})

test('only a person at the keyboard resets the count', async () => {
  expect(isPersonPrompt('composer', 'fix the bug')).toBe(true)
  expect(isPersonPrompt('composer', '/clear')).toBe(false)
  expect(isPersonPrompt('composer', '<task-notification>done')).toBe(false)
  expect(isPersonPrompt('scheduled-trigger', 'tick')).toBe(false)
})

test('the lifetime the person chose wins, in the engine order', async () => {
  expect(chosenTtl({ force: '1', env: '1h' })?.ttl).toBe('5m')
  expect(chosenTtl({ env: '5m', setting: '1h' })?.ttl).toBe('5m')
  expect(chosenTtl({ setting: '1h' })?.source).toBe('promptCacheTtl setting')
  expect(chosenTtl({ oneHour: 'true' })?.ttl).toBe('1h')
  expect(chosenTtl({ force: '0', env: 'bogus' })).toBeNull()
})

test('settings are clamped so a bad entry cannot loop', async () => {
  const bad = readSettings({ warm_cap: 9999, warm_at_pct: 1, min_warm_tokens: -5, input_price_per_mtok: 'x' })
  expect(bad.cap).toBe(20)
  expect(bad.warmAtPct).toBe(50)
  expect(bad.minTokens).toBe(0)
  expect(bad.pricePerMtok).toBe(0)
  expect(readSettings(undefined)).toEqual(DEFAULTS)
})

test('cache state reads cold, low and warm from the clock', async () => {
  const c = { lastRequestAt: T0, ttl: '5m' as const, isCold: false }
  expect(cacheState({ ...c, now: T0 + 10_000 }).state).toBe('warm')
  expect(cacheState({ ...c, now: T0 + TTL_MS['5m'] - 30_000 }).state).toBe('low')
  expect(cacheState({ ...c, now: T0 + TTL_MS['5m'] }).state).toBe('cold')
  expect(cacheState({ ...c, now: T0, isCold: true }).state).toBe('cold')
  expect(cacheState({ ...c, lastRequestAt: 0, now: T0 }).state).toBe('unknown')
})

test('a slug is kebab-case, at most five words, never empty', async () => {
  expect(kebab('Fix The Parser: Edge Cases In Unicode Input')).toBe('fix-the-parser-edge-cases')
  expect(kebab('  !!! ')).toBe('session')
})

test('the fork reply is split into slug, summary and body', async () => {
  const out = parseLogReply('SLUG: Parser Fix\nSUMMARY: Fixed the "edge" case\n\n### Done\n- x')
  expect(out.slug).toBe('parser-fix')
  expect(out.summary).toBe('Fixed the edge case')
  expect(out.body.startsWith('### Done')).toBe(true)
  const bare = parseLogReply('### Done\n- x')
  expect(bare.slug).toBe('session')
  expect(bare.body).toBe('### Done\n- x')
})

test('log names count up within a day and a folder', async () => {
  expect(logName('2026-01-31', [])).toBe('session-2026-01-31.md')
  expect(logName('2026-01-31', ['session-2026-01-31.md'])).toBe('session-2026-01-31_2.md')
  expect(logName('2026-01-31', ['session-2026-01-31.md', 'session-2026-01-31_2.md', 'session-2026-01-30.md'])).toBe('session-2026-01-31_3.md')
})

test('the built log has the vault frontmatter and the session-end layout', async () => {
  const log = buildLog({ slug: 'parser-fix', summary: 'Fixed it', body: '### Done\n- x', now: new Date(2026, 0, 31, 14, 5).getTime() })
  expect(log.startsWith('---\ntype: log\nstatus: active\ndomain: general\nsummary: "Fixed it"\nupdated: 2026-01-31\ntags: [session]\n---\n')).toBe(true)
  expect(log).toContain('# parser-fix -- 2026-01-31')
  expect(log).toContain('**Closed:** 14:05')
  expect(log).toContain('### Done')
})
