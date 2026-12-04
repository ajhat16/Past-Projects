import { atom, read, update } from 'claude-code'
import type { EngineInterface, PluginState, Register } from 'claude-code'
import {
  DEFAULTS,
  SESSION_LOG_PROMPT,
  TTL_MS,
  WARM_PROMPT,
  buildLog,
  cachePieces,
  cacheState,
  chosenTtl,
  dateOf,
  decide,
  fmtClock,
  fmtTokens,
  isPersonPrompt,
  logName,
  noteDueAt,
  parseLogReply,
  promptTokens,
  readSettings,
  warmDueAt,
  warmPieces,
  wasWarmed,
} from './policy'
import type { Piece, Ttl } from './policy'

type Chain = PluginState['warm-cache']['chain']
type Lifetime = PluginState['warm-cache']['lifetime']

// State lives in $.state, so a hot reload keeps the clock and the chain.
const clockAtom = atom({ plugin: 'warm-cache', key: 'clock' } as const, { lastRequestAt: 0, isCold: false })
const NO_CHAIN: Chain = { status: 'none', count: 0, anchorTokens: 0, generation: 0 }
const chainAtom = atom({ plugin: 'warm-cache', key: 'chain' } as const, NO_CHAIN)
const UNRESOLVED: Lifetime = { ttl: null, source: '', isOurs: false }
const lifetimeAtom = atom({ plugin: 'warm-cache', key: 'lifetime' } as const, UNRESOLVED)

// What a cleared chain looks like. The generation is bumped separately, never reset.
const CLEARED: Partial<Chain> = { status: 'none', count: 0, anchorTokens: 0, stopReason: undefined, notePath: undefined }

// Module variables start over on a reload; the next turn refills them. The options fill `s` in register.
let s = DEFAULTS
let tokens = 0
let isTurnRunning = false
let isForking = false
let hasTicker = false
let drawn = ''

const messageOf = (err: unknown): string => (err instanceof Error ? err.message : String(err))
const minutesTo = (at: number, now: number): number => Math.max(0, Math.ceil((at - now) / 60_000))

const patchChain = ($: EngineInterface, patch: Partial<Chain>) => update($, chainAtom, (c) => ({ ...c, ...patch }))

// A new chain: apply the patch and bump the generation. A fork that returns under another generation was
// overtaken by a newer request and applies nothing.
const reanchor = ($: EngineInterface, patch: Partial<Chain>) =>
  update($, chainAtom, (c) => ({ ...c, ...patch, generation: c.generation + 1 }))

const isCurrent = async ($: EngineInterface, generation: number) => (await read($, chainAtom)).generation === generation
const ttlOf = async ($: EngineInterface): Promise<Ttl> => (await read($, lifetimeAtom)).ttl ?? '1h'

async function touchClock($: EngineInterface, isCold = false) {
  const at = await $.clock.now()
  await update($, clockAtom, () => ({ lastRequestAt: at, isCold }))
}

// ---- cache lifetime ------------------------------------------------------------------------------

async function resolveLifetime($: EngineInterface) {
  try {
    let setting: unknown
    try {
      setting = (await $.settings.read()).promptCacheTtl
    } catch {
      // no setting known
    }
    const chosen = chosenTtl({
      force: await $.env.get('FORCE_PROMPT_CACHING_5M'),
      env: await $.env.get('CLAUDE_CODE_PROMPT_CACHE_TTL'),
      oneHour: await $.env.get('ENABLE_PROMPT_CACHING_1H'),
      setting,
    })
    const before = await read($, lifetimeAtom)
    if (chosen) {
      // A 1h env var this mod set on an earlier start is still ours.
      const isOurs = before.isOurs && chosen.source === 'CLAUDE_CODE_PROMPT_CACHE_TTL' && chosen.ttl === '1h'
      await update($, lifetimeAtom, () => ({
        ttl: chosen.ttl,
        source: isOurs ? 'CLAUDE_CODE_PROMPT_CACHE_TTL, set by warm-cache' : chosen.source,
        isOurs,
      }))
    } else if (s.setOneHour) {
      await $.env.set('CLAUDE_CODE_PROMPT_CACHE_TTL', '1h')
      await update($, lifetimeAtom, (): Lifetime => ({ ttl: '1h', source: 'set by warm-cache', isOurs: true }))
    } else {
      await update($, lifetimeAtom, (): Lifetime => ({ ttl: '5m', source: 'engine default (assumed 5m)', isOurs: false }))
    }
  } catch (err) {
    $.ui.log('cache lifetime not resolved (' + messageOf(err) + ')')
  }
}

// The engine reports the real lifetime on a model switch; it overrides what was assumed.
async function noteReportedTtl($: EngineInterface, reported: unknown) {
  if (reported === '5m' || reported === '1h') {
    await update($, lifetimeAtom, (l): Lifetime => ({ ...l, ttl: reported, source: 'reported by the engine' }))
  }
}

// ---- warming -------------------------------------------------------------------------------------

async function stopChain($: EngineInterface, reason: string, generation: number) {
  if (!(await isCurrent($, generation))) return
  await patchChain($, { status: 'stopped', stopReason: reason })
  $.ui.log('warming stopped (' + reason + ')')
  $.ui.toast('Cache warming stopped: ' + reason)
  $.ui.invalidate('ui.render')
}

// Idle and a warm-up is due: a tool-less fork that answers "ok" and adds nothing to the conversation.
async function warmUp($: EngineInterface, chain: Chain) {
  isForking = true
  try {
    const reply = await $.model.fork({ prompt: WARM_PROMPT })
    if (!(await isCurrent($, chain.generation))) return $.ui.log('warm-up dropped, a newer request started')
    if (!reply.isAnswered) return await stopChain($, 'warm-up failed: ' + reply.reason, chain.generation)
    if (!wasWarmed(chain.anchorTokens, reply.usage)) {
      const got = fmtTokens(reply.usage.cache_read_input_tokens)
      return await stopChain($, 'warm-up read ' + got + ' of ' + fmtTokens(chain.anchorTokens) + ' tokens from the cache', chain.generation)
    }
    await touchClock($)
    await patchChain($, { count: chain.count + 1, anchorTokens: promptTokens(reply.usage) })
    $.ui.log('warmed ' + fmtTokens(promptTokens(reply.usage)) + ' tokens')
    $.ui.invalidate('ui.render')
  } catch (err) {
    await stopChain($, 'warm-up failed: ' + messageOf(err), chain.generation)
  } finally {
    isForking = false
  }
}

// Where session-end writes its logs: the vault's sessions folder when the vault-mcp server is installed,
// else ~/.claude/session-logs.
async function logRoot($: EngineInterface): Promise<string | undefined> {
  const configDir = await $.env.get('CLAUDE_CONFIG_DIR')
  const home = (await $.env.get('HOME')) || (await $.env.get('USERPROFILE'))
  const base = (configDir || (home ? home + '/.claude' : '')).replace(/[\\/]+$/, '')
  if (!base) return undefined
  try {
    const cfg = JSON.parse(String(await $.fs.read(base + '/vault-mcp/config.json')))
    const root = typeof cfg.vault_root === 'string' ? cfg.vault_root.replace(/[\\/]+$/, '') : ''
    if (root && (await $.fs.exists(root))) return root + '/sessions'
  } catch {
    // no vault installed: fall through
  }
  return base + '/session-logs'
}

// At the cap: fork the warm conversation for the session log while the cache is still alive.
async function writeLog($: EngineInterface, chain: Chain) {
  isForking = true
  let logPath: string | undefined
  let error = ''
  try {
    const root = await logRoot($)
    if (!root) {
      error = 'no home folder found'
    } else {
      const reply = await $.model.fork({ prompt: SESSION_LOG_PROMPT })
      if (!reply.isAnswered) {
        error = reply.reason
      } else {
        // The fork read or rewrote the prefix, so the cache is fresh again, unless a newer request has since run.
        const touched = reply.usage.cache_read_input_tokens + reply.usage.cache_creation_input_tokens > 0
        if (touched && (await isCurrent($, chain.generation))) await touchClock($)
        const now = await $.clock.now()
        const parsed = parseLogReply(reply.text)
        const dir = root + '/' + parsed.slug
        const existing = (await $.fs.exists(dir)) ? (await $.fs.list(dir)).map((f) => f.name) : []
        logPath = dir + '/' + logName(dateOf(now), existing)
        await $.fs.write(logPath, buildLog({ ...parsed, now }))
      }
    }
  } catch (err) {
    error = messageOf(err)
  } finally {
    isForking = false
  }
  if (!(await isCurrent($, chain.generation))) return $.ui.log('session log dropped, a newer request started')
  if (logPath) {
    await patchChain($, { notePath: logPath, status: 'capped' })
    $.ui.log('session log saved at ' + logPath)
    $.ui.toast('Session log saved before the cache expired')
  } else {
    await patchChain($, { notePath: '', status: 'capped' })
    $.ui.log('session log not saved (' + error + ')')
    $.ui.toast('Session log not saved (' + error + ')')
  }
  $.ui.invalidate('ui.render')
}

// ---- the ticker ----------------------------------------------------------------------------------

async function tick($: EngineInterface) {
  const now = await $.clock.now()
  const clock = await read($, clockAtom)
  if (!clock.lastRequestAt) return
  const ttl = await ttlOf($)
  const cache = cacheState({ ...clock, ttl, now })

  // Redraw only when the visible text changes: each minute, then each second in the last one.
  const text = cache.state + ':' + (cache.state === 'low' ? fmtClock(cache.leftMs) : Math.floor(cache.leftMs / 60_000))
  if (text !== drawn) {
    drawn = text
    $.ui.invalidate('ui.render')
  }

  const chain = await read($, chainAtom)
  const action = decide({
    now,
    lastRequestAt: clock.lastRequestAt,
    ttl,
    status: chain.status,
    count: chain.count,
    anchorTokens: chain.anchorTokens,
    hasNote: chain.notePath !== undefined,
    isBusy: isTurnRunning || isForking,
    s,
  })
  switch (action.kind) {
    case 'warm':
      return warmUp($, chain)
    case 'note':
      return writeLog($, chain)
    case 'stop':
      return stopChain($, action.reason, chain.generation)
    case 'finish': {
      await patchChain($, { status: 'capped' })
      const done = 'cap of ' + s.cap + ' reached; the cache expires in ' + minutesTo(clock.lastRequestAt + TTL_MS[ttl], now) + 'm'
      $.ui.log(done)
      $.ui.toast('Cache warming done: ' + done)
      return $.ui.invalidate('ui.render')
    }
    default:
      return
  }
}

// One timer per module load. Started from session.start and from the first draw: a hot reload cancels the
// old timer and session.start does not fire again.
function startTicker($: EngineInterface) {
  if (hasTicker) return
  hasTicker = true
  $.clock.every(1000, async () => {
    try {
      await tick($)
    } catch (err) {
      // A throw would end the interval and freeze the row.
      $.ui.log('tick failed (' + messageOf(err) + ')')
    }
  })
}

// ---- the module ----------------------------------------------------------------------------------

export const register: Register = (on, options) => {
  s = readSettings(options)

  on('session.start', async ($, e, next) => {
    await resolveLifetime($)
    if (e.isInteractive) startTicker($)
    // Registered last: a taken name throws and would skip the rest.
    await $.command.register({ name: 'warm-cache', description: 'Show prompt-cache time left and warming status' })
    return next(e)
  })

  // /clear and /resume start a different conversation: the cache clock and the chain go with the old one.
  on('session.end', async ($, e, next) => {
    tokens = 0
    drawn = ''
    await update($, clockAtom, () => ({ lastRequestAt: 0, isCold: false }))
    await reanchor($, CLEARED)
    return next(e)
  })

  // Only a person's prompt starts the idle count over.
  on('prompt.submit', async ($, e, next) => {
    if (isPersonPrompt(e.origin.kind, e.text)) await reanchor($, { count: 0, notePath: undefined })
    return next(e)
  })

  // Each main-thread request restarts the cache clock and re-anchors the chain at its prompt size.
  on('turn.step', async function* ($, e, next) {
    if (e.agentId) return yield* next(e)
    isTurnRunning = true
    await touchClock($)
    await reanchor($, {})
    try {
      const result = yield* next(e)
      await touchClock($)
      if (result.usage) tokens = promptTokens(result.usage)
      await patchChain($, { status: 'scheduled', anchorTokens: tokens, stopReason: undefined })
      $.ui.invalidate('ui.render')
      return result
    } finally {
      isTurnRunning = false
    }
  })

  // A compaction of the main conversation: the chain warmed a conversation that no longer exists.
  on('session.compact', async ($, e, next) => {
    const result = await next(e)
    if (!e.agentId && e.trigger !== 'precompute' && result.messages) await reanchor($, CLEARED)
    return result
  })

  on('classic.PreModelSwitch', async ($, e, next) => {
    await noteReportedTtl($, e.cache_ttl)
    return next(e)
  })

  // A switch to a model whose cache is not warm forfeits the cache.
  on('classic.PostModelSwitch', async ($, e, next) => {
    await noteReportedTtl($, e.cache_ttl)
    if (!e.prompt_cache_warm) await update($, clockAtom, (c) => ({ ...c, isCold: true }))
    await reanchor($, CLEARED)
    $.ui.invalidate('ui.render')
    return next(e)
  })

  // A resumed conversation seeds the cache clock from how long it sat idle.
  on('classic.SessionStart', async ($, e, next) => {
    if (e.source === 'resume' || e.source === 'fork') {
      if (e.prompt_cache_likely_expired) {
        await update($, clockAtom, (c) => ({ ...c, isCold: true }))
      } else if (typeof e.seconds_since_last_response === 'number') {
        const at = (await $.clock.now()) - e.seconds_since_last_response * 1000
        await update($, clockAtom, () => ({ lastRequestAt: at, isCold: false }))
      }
      $.ui.invalidate('ui.render')
    }
    return next(e)
  })

  // The row above the prompt.
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    startTicker($)
    if (e.props.hasSurvey) return next(e)
    const now = await $.clock.now()
    const clock = await read($, clockAtom)
    const chain = await read($, chainAtom)
    const ttl = await ttlOf($)
    const cache = cacheState({ ...clock, ttl, now })
    const groups: Piece[][] = [
      cachePieces({ ...cache, ttl }),
      warmPieces({
        enabled: s.enabled,
        status: chain.status,
        count: chain.count,
        cap: s.cap,
        hasNote: !!chain.notePath,
        noteFailed: chain.notePath === '',
      }),
    ].filter((g) => g.length > 0)
    if (groups.length === 0) return next(e)

    const { Box, Text } = $.ui.resolve(e)
    const item = (pieces: Piece[]) =>
      Box({ flexDirection: 'row', children: pieces.map(({ text, ...style }) => Text({ ...style, children: [text] })) })
    const mine = Box({ flexDirection: 'row', columnGap: 2, children: groups.map(item) })
    // Keep what the mods after this one draw.
    const theirs = await next(e)
    return theirs ? Box({ flexDirection: 'column', children: [theirs, mine] }) : mine
  })

  on('command.run', { command: 'warm-cache' }, async ($) => {
    const now = await $.clock.now()
    const clock = await read($, clockAtom)
    const chain = await read($, chainAtom)
    const life = await read($, lifetimeAtom)
    const ttl = await ttlOf($)
    const cache = cacheState({ ...clock, ttl, now })
    const lines: string[] = []
    lines.push(
      cache.state === 'unknown'
        ? 'cache: no request yet'
        : cache.state === 'cold'
          ? 'cache: cold'
          : 'cache: ' + fmtClock(cache.leftMs) + ' left of ' + TTL_MS[ttl] / 60_000 + 'm',
    )
    if (life.ttl) lines.push('lifetime: ' + life.ttl + ' (' + life.source + ')')
    if (!s.enabled) lines.push('warming: off')
    else if (chain.status === 'stopped') lines.push('warming: stopped (' + chain.stopReason + '), ' + chain.count + ' sent')
    else if (chain.status === 'scheduled' && clock.lastRequestAt) {
      const isCap = chain.count >= s.cap
      const nextAt = isCap ? noteDueAt(clock.lastRequestAt, ttl, s) : warmDueAt(clock.lastRequestAt, ttl, s)
      lines.push('warming: on, ' + chain.count + '/' + s.cap + ' sent, ' + (isCap ? 'log' : 'next') + ' in ' + minutesTo(nextAt, now) + 'm')
    } else lines.push('warming: on, ' + chain.status)
    if (chain.notePath) lines.push('session log: ' + chain.notePath)
    if (chain.notePath === '') lines.push('session log: not saved')
    return { text: lines.join('\n') }
  })
}
