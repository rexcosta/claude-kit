import { expect, mock, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

const BAND = {
  plugin: 'header-title',
  component: 'AbovePrompt',
  surface: 'terminal',
  // The band reads hasSurvey, isWorking and maxRows. A maxRows of 40 is more than the band takes, so it shows whole.
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 40,
    bodyColumns: 120,
    scroll: { offset: 0, bodyRows: 40 },
    view: {},
  },
} as const

// A slash command as the person types it at the prompt, on the main screen of an 80-column terminal.
const TYPED = { origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 80 } } as const

type Git = { exitCode: number; stdout: string }
type RateLimit = { kind: string; percentUsed: number; resetsAt?: string }
type Authorization = { handle: string; kind: 'bearer' | 'api-key' } | null
type Answer = { status: number; text: string }
type Request = { url: string; auth: string | undefined; beta: string | undefined }

// The engine the band runs on, its clock at `now` when given. A test changes what the engine answers
// through `state`; greps and renames list each transcript search and each /rename.
const setup = ($: Parameters<TestBody>[0], on: Parameters<TestBody>[1], now?: number) => {
  const state = {
    cwd: '/projects/a',
    model: 'Opus 5.5',
    percent: 10 as number | undefined,
    usageDeny: undefined as string | undefined,
    rateLimits: [] as RateLimit[],
    git: (_argv: readonly string[]): Git => ({ exitCode: 128, stdout: '' }),
    transcript: '',
    grepExitCode: undefined as number | undefined,
    greps: [] as string[][],
    renames: [] as string[],
    commandText: '',
    sessionId: 'sess-1',
    settingsUltracode: false,
    // CLAUDE_CONFIG_DIR as the environment has it: not set until a test sets it.
    configDir: undefined as string | undefined,
    // The session's Anthropic credential as $.session.authorize answers it: none until a test signs in.
    auth: null as Authorization,
    // What GET /api/oauth/usage answers, and each request the band sent to it.
    usage: { status: 200, text: '{}' } as Answer,
    requests: [] as Request[],
    // How long the endpoint takes to answer, in milliseconds of the clock.
    usageDelay: 0,
  }
  mock.store(on)

  const clock = now === undefined ? mock.clock(on) : mock.clock(on, { now })

  on('session.id', () => ({ value: state.sessionId }))
  on('settings.read', () => ({ value: state.settingsUltracode ? { ultracode: true } : {} }))
  on('env.get', (_, e) => ({ value: e.name === 'HOME' ? '/home/me' : e.name === 'CLAUDE_CONFIG_DIR' ? state.configDir : undefined }))
  on('session.cwd', () => ({ value: state.cwd }))
  on('session.model', () => ({ value: state.model }))
  on('session.usage', () =>
    state.usageDeny === undefined
      ? {
          value: {
            startedAt: 0,
            context: { window: 200000, ...(state.percent === undefined ? {} : { percent: state.percent }) },
            rateLimits: state.rateLimits,
          },
        }
      : { deny: state.usageDeny },
  )
  on('process.run', (_, e) => {
    const isGit = e.argv[0] === 'git'

    if (!isGit) {
      state.greps.push([...e.argv])
    }

    // As grep -o prints them: each match of the -e patterns, in the order the transcript holds them.
    const patterns = e.argv.filter((_, i) => e.argv[i - 1] === '-e').map(pattern => `(?:${pattern})`)
    const matches = isGit ? [] : [...state.transcript.matchAll(new RegExp(patterns.join('|'), 'g'))].map(([match]) => match)
    const { exitCode, stdout } = isGit
      ? state.git(e.argv)
      : { exitCode: state.grepExitCode ?? (matches.length > 0 ? 0 : 1), stdout: matches.map(match => `${match}\n`).join('') }

    return { value: { exitCode, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('command.run', (_, e) => {
    state.renames.push(e.args)

    return { text: state.commandText }
  })
  on('session.authorize', () => ({ value: state.auth }))
  on('http.fetch', async (_, e) => {
    state.requests.push({ url: e.url, auth: e.init?.auth, beta: e.init?.headers?.['anthropic-beta'] })
    const { status, text } = state.usage

    if (state.usageDelay > 0) {
      await clock.sleep(state.usageDelay)
    }

    return { value: { status, ok: status >= 200 && status < 300, headers: { 'content-type': 'application/json' }, text } }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('turn.complete', () => ({ text: '' }))
  on('turn.step', async function* (_, e) {
    return { turnId: e.turnId, index: e.index, answer: '', toolUses: [], stopReason: null, usage: null }
  })

  // The band sends its usage request after the hook returns: settle lets the request and its answer run.
  const start = async () => {
    await $.session.start({ cwd: state.cwd, surface: 'terminal', isInteractive: true })
    await clock.settle()
  }

  // One model request: the first of a main loop turn unless told, with no effort for a model that takes none.
  const step = async (effort?: 'low' | 'xhigh' | 'max' | number, { agentId, index = 0 }: { agentId?: string; index?: number } = {}) => {
    const stream = $.turn.step({
      turnId: 't1',
      index,
      model: 'claude-opus-5-5',
      messageCount: 1,
      ...(effort === undefined ? {} : { effort }),
      ...(agentId === undefined ? {} : { agentId }),
    })

    for await (const _ of stream) {
      // The bottom answers without chunks.
    }
  }

  const modelLine = async () => {
    const ui = await $.ui.mount(BAND)
    const found = (await ui.find({ type: 'Text', text: /Opus|Fable/ }))?.text
    await ui.unmount()

    return found
  }

  const title = async () => {
    const ui = await $.ui.mount(BAND)
    const found = (await ui.find({ type: 'Text', text: /^(?!\/|ctx:|  \||  run|● |○ )/ }))?.text
    await ui.unmount()

    return found
  }

  const shellLines = async () => {
    const ui = await $.ui.mount(BAND)
    const found = await ui.findAll({ type: 'Text', text: /^⚙|^  \+/ })
    await ui.unmount()

    return found.map(one => `${one.props.color ?? 'dim'}: ${one.text}`)
  }

  // The band's rows as text, drawn in `maxRows` rows.
  const rows = async (maxRows: number = BAND.props.maxRows) => {
    const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows } })
    const drawn = await ui.drawn()
    await ui.unmount()

    return rowsOf(drawn)
  }

  const fableRow = async () => (await rows()).find(row => row.startsWith('fable:'))

  return { state, clock, start, step, title, modelLine, shellLines, rows, fableRow }
}

type Drawn = { props?: Record<string, unknown>; children?: unknown[] }

const textOf = (node: unknown): string =>
  typeof node === 'string'
    ? node
    : Array.isArray(node)
      ? node.map(textOf).join('')
      : node !== null && typeof node === 'object'
        ? ((node as Drawn).children ?? []).map(textOf).join('')
        : ''

// The band's rows as text: an empty row for each row of top margin, then one row per child of its column.
const rowsOf = (tree: unknown) => {
  const { props = {}, children = [] } = tree as Drawn
  const drawn = children.flat().filter(child => typeof child === 'string' || (child !== null && typeof child === 'object'))

  return [...Array.from({ length: Number(props.marginTop ?? 0) }, () => ''), ...drawn.map(textOf)]
}

// The 5h and 7-day windows as the status line has them, for a clock at 2026-10-22T10:00:00Z.
const WINDOWS = [
  { kind: 'five_hour', percentUsed: 20, resetsAt: '2026-10-22T12:14:00Z' },
  { kind: 'seven_day', percentUsed: 42, resetsAt: '2026-10-25T13:30:00Z' },
]

// A claude.ai sign-in, as $.session.authorize answers it.
const SIGNED_IN = { handle: 'handle-1', kind: 'bearer' } as const

// 2026-10-25T13:30:00Z in seconds: the usage endpoint can give a reset time as a number.
const FABLE_RESETS_AT = 1792935000

// A 200 answer of GET /api/oauth/usage: the plan's windows, and the weekly windows of single models in
// `limits`, with a Fable one when given.
const usageAnswer = (fable?: { percent: number; resets_at: number | string }): Answer => ({
  status: 200,
  text: JSON.stringify({
    five_hour: { utilization: 20, resets_at: '2026-10-22T12:14:00Z' },
    seven_day: { utilization: 42, resets_at: '2026-10-25T13:30:00Z' },
    limits: [
      { kind: 'weekly_scoped', scope: { model: { display_name: 'Sonnet' } }, percent: 12, percent_precise: 12.4, resets_at: 1793088000 },
      ...(fable ? [{ kind: 'weekly_scoped', scope: { model: { display_name: 'Fable' } }, percent_precise: fable.percent, ...fable }] : []),
    ],
  }),
})

test('the band shows the last /rename name in the transcript, and Unnamed session without one', async ($, on) => {
  const { state, start, title } = setup($, on)

  await start()
  expect(await title()).toBe('Unnamed session')
  expect(state.greps[0]?.slice(-2)).toEqual(['--include=sess-1.jsonl', '/home/me/.claude/projects'])

  state.transcript = '"customTitle":"Old name"\n"customTitle":"Search \\"v2\\" refactor"\n'
  await start()
  expect(await title()).toBe('Search "v2" refactor')
})

test('the transcript search uses the projects folder of CLAUDE_CONFIG_DIR', async ($, on) => {
  const { state, start } = setup($, on)
  state.configDir = '/custom/config'
  await start()

  expect(state.greps[0]?.slice(-2)).toEqual(['--include=sess-1.jsonl', '/custom/config/projects'])
})

test('/rename updates the band at once, from its args or, bare, from the transcript', async ($, on) => {
  const { state, start, title } = setup($, on)
  await start()

  await $.command.run({ command: 'rename', args: '  Search refactor ', ...TYPED })
  expect(state.renames).toEqual(['  Search refactor '])
  expect(await title()).toBe('Search refactor')

  state.transcript = '"customTitle":"Search refactor"\n"customTitle":"made-up-name"\n'
  await $.command.run({ command: 'rename', args: '', ...TYPED })
  expect(await title()).toBe('made-up-name')
})

test('/clear and /resume show the session the process goes on under, with no session.start for it', async ($, on) => {
  const { state, start, title } = setup($, on)

  const ctx = async () => {
    const ui = await $.ui.mount(BAND)
    const found = (await ui.find({ type: 'Text', text: /^ctx:/ }))?.text
    await ui.unmount()

    return found
  }

  state.transcript = '"customTitle":"Search refactor"\n'
  await start()
  expect(await title()).toBe('Search refactor')
  expect(await ctx()).toBe('ctx: 10% used')

  // A fresh session: no transcript yet, and no response to measure the context from.
  state.sessionId = 'sess-2'
  state.transcript = ''
  state.percent = undefined
  await $.command.run({ command: 'clear', args: '', ...TYPED })
  expect(await title()).toBe('Unnamed session')
  expect(await ctx()).toBe('ctx: --')

  state.sessionId = 'sess-1'
  state.transcript = '"customTitle":"Search refactor"\n'
  state.percent = 42
  await $.command.run({ command: 'resume', args: 'sess-1', ...TYPED })
  expect(await title()).toBe('Search refactor')
  expect(await ctx()).toBe('ctx: 42% used')
})

test("the end of a subagent's turn reads the usage again and does no transcript search", async ($, on) => {
  const { state, start } = setup($, on)

  const ctx = async () => {
    const ui = await $.ui.mount(BAND)
    const found = (await ui.find({ type: 'Text', text: /^ctx:/ }))?.text
    await ui.unmount()

    return found
  }
  const complete = (agentId?: string) =>
    $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer', ...(agentId ? { agentId } : {}) })

  await start()
  expect(state.greps).toHaveLength(1)

  // The name and the ultracode rows change only at a command or a prompt of the main loop.
  state.percent = 42
  await complete('a1')
  expect(await ctx()).toBe('ctx: 42% used')
  expect(state.greps).toHaveLength(1)

  await complete()
  expect(state.greps).toHaveLength(2)
})

test('a refresh that fails at the start still starts the refresh of each minute', async ($, on) => {
  const { state, clock, start } = setup($, on)

  const ctx = async () => {
    const ui = await $.ui.mount(BAND)
    const found = (await ui.find({ type: 'Text', text: /^ctx:/ }))?.text
    await ui.unmount()

    return found
  }

  state.usageDeny = 'no usage yet'
  await start()
  expect(await ctx()).toBeUndefined()

  state.usageDeny = undefined
  await clock.advance(60_000)
  expect(await ctx()).toBe('ctx: 10% used')
})

test('a failed transcript search keeps the name the band has', async ($, on) => {
  const { state, start, title } = setup($, on)
  state.transcript = '"customTitle":"Search refactor"\n'
  await start()
  expect(await title()).toBe('Search refactor')

  // grep exits 2 when it could not read a file under projects: with nothing printed, the name is unknown.
  state.transcript = ''
  state.grepExitCode = 2
  await start()
  expect(await title()).toBe('Search refactor')

  // Exit 2 with rows printed: the last one stands.
  state.transcript = '"customTitle":"Search refactor"\n"customTitle":"Login screen"\n'
  await start()
  expect(await title()).toBe('Login screen')

  // A row that does not parse is a failed search too.
  state.transcript = '"customTitle":"bad \\x escape"\n'
  state.grepExitCode = undefined
  await start()
  expect(await title()).toBe('Login screen')

  // Exit 1, nothing matched: the session has no name.
  state.transcript = ''
  await start()
  expect(await title()).toBe('Unnamed session')
})

test('the context reads bold past 50% and red past 70%', async ($, on) => {
  const { state, start } = setup($, on)

  const ctx = async () => {
    const ui = await $.ui.mount(BAND)
    const found = await ui.find({ type: 'Text', text: /^ctx:/ })
    await ui.unmount()

    return { text: found?.text, isBold: found?.props.bold === true, color: found?.props.color }
  }

  for (const [value, isBold, color] of [[42, false, undefined], [50, false, undefined], [51, true, undefined], [70, true, undefined], [71, true, 'red']] as const) {
    state.percent = value
    await start()
    expect(await ctx()).toEqual({ text: `ctx: ${value}% used`, isBold, color })
  }
})

// An ultracode reminder as the transcript holds it; its own "type":"attachment" is no match.
const ultracodeRow = (type: 'ultra_effort_enter' | 'ultra_effort_exit') =>
  `{"parentUuid":"p1","isSidechain":false,"attachment":{"type":"${type}"},"type":"attachment","uuid":"u1"}\n`

test("the model adds the effort of the main loop turn's first request, and 💪 at max", async ($, on) => {
  const { start, step, modelLine } = setup($, on)
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5')

  await step('xhigh')
  expect(await modelLine()).toBe('  |  Opus 5.5 · xhigh')

  // A subagent runs at its own effort, and a skill's effort raises only the rest of its turn.
  await step('low', { agentId: 'a1' })
  await step('max', { index: 3 })
  expect(await modelLine()).toBe('  |  Opus 5.5 · xhigh')

  await step('max')
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪')

  // A model that takes no effort; a number stays as the request carried it.
  await step()
  expect(await modelLine()).toBe('  |  Opus 5.5')
  await step(42)
  expect(await modelLine()).toBe('  |  Opus 5.5 · 42')
})

test('a Fable model adds 📖 after its name', async ($, on) => {
  const { state, start, step, modelLine } = setup($, on)
  state.model = 'Fable 5.2'
  await start()
  expect(await modelLine()).toBe('  |  Fable 5.2 📖')

  await step('max')
  expect(await modelLine()).toBe('  |  Fable 5.2 📖 · max 💪')
})

test('/model shows the new model at once, not at the next refresh of each minute', async ($, on) => {
  const { state, start, modelLine } = setup($, on)
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5')

  state.model = 'Fable 5.2'
  state.commandText = 'Set model to Fable 5.2'
  await $.command.run({ command: 'model', args: 'fable', ...TYPED })
  expect(await modelLine()).toBe('  |  Fable 5.2 📖')
})

test('🤔 follows the ultracode rows the session writes, found by the same search as the name', async ($, on) => {
  const { state, start, step, title, modelLine } = setup($, on)
  await start()
  await step('max')

  state.transcript = `{"type":"custom-title","customTitle":"Login screen","sessionId":"sess-1"}\n${ultracodeRow('ultra_effort_enter')}`
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪 🤔')
  expect(await title()).toBe('Login screen')
  expect(state.greps).toHaveLength(2)

  // Still on, then off.
  state.transcript += ultracodeRow('ultra_effort_enter')
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪 🤔')

  state.transcript += ultracodeRow('ultra_effort_exit')
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪')
})

test("a new process starts ultracode from the settings, not from an earlier process's rows", async ($, on) => {
  const { state, start, modelLine } = setup($, on)
  // A resumed session that ended with ultracode on: a toggle never outlives its process.
  state.transcript = ultracodeRow('ultra_effort_enter')
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5')

  // Its first prompt writes the exit row.
  state.transcript += ultracodeRow('ultra_effort_exit')
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5')

  // Another session, with ultracode on in the settings.
  state.settingsUltracode = true
  state.sessionId = 'sess-2'
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5 🤔')
})

test('a failed transcript search, or a name row that does not parse, keeps ultracode right', async ($, on) => {
  const { state, start, title, modelLine } = setup($, on)
  await start()
  state.transcript = ultracodeRow('ultra_effort_enter')
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5 🤔')

  state.transcript = ''
  state.grepExitCode = 2
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5 🤔')

  // Rows printed: the session's own file was read, whatever else grep could not read.
  state.transcript = `"customTitle":"Login screen"\n${ultracodeRow('ultra_effort_enter')}${ultracodeRow('ultra_effort_exit')}`
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5')
  expect(await title()).toBe('Login screen')

  state.grepExitCode = undefined
  state.transcript += `"customTitle":"bad \\x escape"\n${ultracodeRow('ultra_effort_enter')}`
  await start()
  expect(await modelLine()).toBe('  |  Opus 5.5 🤔')
  expect(await title()).toBe('Login screen')
})

test('/effort changes the band at once when its answer says so, until a later row', async ($, on) => {
  const { state, start, step, modelLine } = setup($, on)
  await start()
  await step('xhigh')

  const effort = async (args: string, text: string) => {
    state.commandText = text
    await $.command.run({ command: 'effort', args, ...TYPED })

    return modelLine()
  }
  const complete = (agentId?: string) =>
    $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer', ...(agentId ? { agentId } : {}) })

  expect(await effort('max', 'Set effort level to max (this session only): Maximum capability with deepest reasoning.')).toBe(
    '  |  Opus 5.5 · max 💪',
  )
  expect(await effort('ultracode', 'Ultracode on (this session only): standing orchestration. Effort stays max.')).toBe(
    '  |  Opus 5.5 · max 💪 🤔',
  )

  // Its row comes with the next prompt: a search before it, as a subagent ends, keeps the answer.
  await complete('a1')
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪 🤔')

  state.transcript = ultracodeRow('ultra_effort_enter')
  await complete()
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪 🤔')

  // Off in the middle of a turn: its end still finds the enter row last.
  expect(await effort('ultracode off', 'Ultracode off. Effort stays max.')).toBe('  |  Opus 5.5 · max 💪')
  await complete()
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪')

  // The picker answers the level first and ultracode after it.
  expect(await effort('', 'Set effort level to high (this session only): Deeper reasoning. · Ultracode on')).toBe(
    '  |  Opus 5.5 · high 🤔',
  )

  // Answers that changed nothing, or do not say what changed.
  expect(await effort('ultracode off', "Ultracode isn't available on claude-haiku-4-5. Valid options are: low, high")).toBe(
    '  |  Opus 5.5 · high 🤔',
  )
  expect(await effort('auto', 'Effort level set to auto')).toBe('  |  Opus 5.5 · high 🤔')
  expect(await effort('max', 'Failed to set effort level: busy')).toBe('  |  Opus 5.5 · high 🤔')
})

test('ultracode off in the middle of a turn stays off when the turn ends on the enter row of its prompt', async ($, on) => {
  const { state, start, step, modelLine } = setup($, on)
  await start()
  await step('max')

  const effort = async (args: string, text: string) => {
    state.commandText = text
    await $.command.run({ command: 'effort', args, ...TYPED })
  }
  const complete = () => $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer' })

  await effort('ultracode', 'Ultracode on (this session only): standing orchestration. Effort stays max.')
  state.transcript = ultracodeRow('ultra_effort_enter')
  await complete()
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪 🤔')

  // The next prompt writes its enter row, and the band does no search before /effort runs.
  state.transcript += ultracodeRow('ultra_effort_enter')
  await effort('ultracode off', 'Ultracode off. Effort stays max.')
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪')

  await complete()
  expect(await modelLine()).toBe('  |  Opus 5.5 · max 💪')
})

test('the path line adds the branch, or the worktree, and nothing outside git', async ($, on) => {
  const { state, start } = setup($, on)
  const top = '/Users/me/Documents/Projects/my-app'
  state.cwd = top

  const pathLine = async () => {
    await start()
    const ui = await $.ui.mount(BAND)
    const found = await ui.find({ type: 'Text', text: /^\.\.\// })
    const model = await ui.find({ type: 'Text', text: /Opus/ })
    await ui.unmount()
    expect(model?.text).toBe('  |  Opus 5.5')

    return found?.text
  }

  state.git = () => ({ exitCode: 0, stdout: `main\n${top}/.git\n${top}/.git\n${top}\n` })
  expect(await pathLine()).toBe('../Projects/my-app  |  ⎇ main')

  state.git = () => ({ exitCode: 0, stdout: 'feat/x\n/repo/.git/worktrees/wt-feat\n/repo/.git\n/Users/me/wt-feat\n' })
  expect(await pathLine()).toBe('../Projects/my-app  |  🌳 worktree wt-feat (feat/x)')

  state.git = () => ({ exitCode: 128, stdout: '' })
  expect(await pathLine()).toBe('../Projects/my-app')
})

test('a repository with no commit yet shows its branch', async ($, on) => {
  const { state, start } = setup($, on)
  const top = '/Users/me/Documents/Projects/my-app'
  state.cwd = top
  // As git answers before the first commit: HEAD names a branch that rev-parse cannot resolve.
  state.git = argv =>
    argv.includes('--abbrev-ref')
      ? { exitCode: 128, stdout: 'HEAD\n' }
      : argv.includes('symbolic-ref')
        ? { exitCode: 0, stdout: 'main\n' }
        : { exitCode: 0, stdout: `${top}/.git\n${top}/.git\n${top}\n` }

  await start()
  const ui = await $.ui.mount(BAND)
  expect((await ui.find({ type: 'Text', text: /^\.\.\// }))?.text).toBe('../Projects/my-app  |  ⎇ main')
  await ui.unmount()
})

test('a detached HEAD reads as detached, not as a branch with the name HEAD', async ($, on) => {
  const { state, start } = setup($, on)
  const top = '/Users/me/Documents/Projects/my-app'
  state.cwd = top
  // As git answers with a detached HEAD: --abbrev-ref prints HEAD, and the exit status is 0.
  state.git = () => ({ exitCode: 0, stdout: `HEAD\n${top}/.git\n${top}/.git\n${top}\n` })

  await start()
  const ui = await $.ui.mount(BAND)
  expect((await ui.find({ type: 'Text', text: /^\.\.\// }))?.text).toBe('../Projects/my-app  |  ⎇ detached')
  await ui.unmount()
})

test('a subfolder of the main checkout reads as its branch, not as a worktree', async ($, on) => {
  const { state, start } = setup($, on)
  state.cwd = '/Users/me/repo/Apps'
  // As git answers in a subfolder: --git-common-dir comes back relative, unless an earlier
  // --path-format=absolute covers it.
  state.git = argv => {
    const flag = argv.indexOf('--path-format=absolute')
    const commonDir = flag !== -1 && flag < argv.indexOf('--git-common-dir') ? '/Users/me/repo/.git' : '../.git'

    return { exitCode: 0, stdout: `main\n/Users/me/repo/.git\n${commonDir}\n/Users/me/repo\n` }
  }

  await start()
  const ui = await $.ui.mount(BAND)
  expect((await ui.find({ type: 'Text', text: /^\.\.\// }))?.text).toBe('../repo/Apps  |  ⎇ main')
  await ui.unmount()
})

test('the path line cuts a long folder name in the middle', async ($, on) => {
  const { state, start } = setup($, on)

  const pathLine = async () => {
    await start()
    const ui = await $.ui.mount(BAND)
    const found = await ui.find({ type: 'Text', text: /^(\.\.)?\// })
    await ui.unmount()

    return found?.text
  }

  state.cwd = '/Users/me/sdafnsadsadfsadfsadfsafasdfasdfsadfasdfsadfsf/my-app-ios'
  expect(await pathLine()).toBe('../sdafns...sadfsf/my-app-ios')

  // Exactly 15 characters stays whole; a short path is clipped too.
  state.cwd = '/Users/me/fifteen-chars-a/my-app-ios'
  expect(await pathLine()).toBe('../fifteen-chars-a/my-app-ios')
  state.cwd = '/sdafnsadsadfsadfsadfsafasdfasdfsadfasdfsadfsf'
  expect(await pathLine()).toBe('/sdafns...sadfsf')
})

test('the title, its hint, the path and the model cut at the edge instead of wrapping', async ($, on) => {
  const { start } = setup($, on)
  await start()

  const wraps = async () => {
    const ui = await $.ui.mount(BAND)
    const found = await ui.findAll({ type: 'Text', text: /^(Login screen|  run \/rename|\/projects\/a|  \|  Opus)/ })
    await ui.unmount()

    return found.map(one => `${one.text}: ${String(one.props.wrap)}`)
  }

  expect(await wraps()).toEqual([
    '  run /rename <name> to set one: truncate-end',
    '/projects/a: truncate-end',
    '  |  Opus 5.5: truncate-end',
  ])

  await $.command.run({ command: 'rename', args: 'Login screen', ...TYPED })
  expect(await wraps()).toEqual(['Login screen: truncate-end', '/projects/a: truncate-end', '  |  Opus 5.5: truncate-end'])
})

test('each Text of the 5h, week and Fable rows cuts at the edge instead of wrapping', async ($, on) => {
  const { state, clock, start } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.auth = SIGNED_IN

  // How many Texts the rows of the windows have in a band of `maxRows` rows, and which of them wrap.
  const windows = async (limits: readonly RateLimit[], fable: { percent: number; resets_at: string }, maxRows: number) => {
    state.rateLimits = [...limits]
    state.usage = usageAnswer(fable)
    await clock.advance(300_000)
    await start()
    const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, maxRows } })
    const found = await ui.findAll({ type: 'Text', text: /^(5h|week|fable):|resets in|^  ·  $/ })
    await ui.unmount()

    return { texts: found.length, wrapping: found.filter(one => one.props.wrap !== 'truncate-end').map(one => one.text) }
  }
  const later = '2026-10-25T13:30:00Z'
  const before = '2026-10-22T09:00:00Z'

  for (const [five, week, fable, maxRows, texts] of [
    // Each window with its countdown: 6 Texts.
    [20, 42, 63, 40, 6],
    // Short of rows, the 5h and week windows are on one row, with a separator: 7 Texts.
    [20, 42, 63, 7, 7],
    // The red forms, and a limit that is reached.
    [73, 81, 100, 40, 6],
  ] as const) {
    const limits = [
      { kind: 'five_hour', percentUsed: five, resetsAt: later },
      { kind: 'seven_day', percentUsed: week, resetsAt: later },
    ]
    expect(await windows(limits, { percent: fable, resets_at: later }, maxRows)).toEqual({ texts, wrapping: [] })
  }

  // The three windows past their reset: one Text each.
  const past = [
    { kind: 'five_hour', percentUsed: 96, resetsAt: before },
    { kind: 'seven_day', percentUsed: 100, resetsAt: before },
  ]
  expect(await windows(past, { percent: 96, resets_at: before }, 40)).toEqual({ texts: 3, wrapping: [] })
})

test('the 5h line reads like the context, with the time to its reset', async ($, on) => {
  const { state, start } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.rateLimits = [{ kind: 'five_hour', percentUsed: 73, resetsAt: '2026-10-22T12:14:00Z' }]

  await start()
  const ui = await $.ui.mount(BAND)
  const limit = await ui.find({ type: 'Text', text: /^5h:/ })
  expect(limit?.text).toBe('5h: 73% used')
  expect(limit?.props.color).toBe('red')
  expect((await ui.find({ type: 'Text', text: /resets in/ }))?.text).toBe('  |  resets in 2h 14m')
  await ui.unmount()
})

test('the week line goes bold red past 80% and says limit reached at 100%', async ($, on) => {
  const { state, start } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))

  const week = async (percentUsed: number) => {
    state.rateLimits = [
      { kind: 'five_hour', percentUsed: 20, resetsAt: '2026-10-22T12:14:00Z' },
      { kind: 'seven_day', percentUsed, resetsAt: '2026-10-25T13:30:00Z' },
    ]
    await start()
    const ui = await $.ui.mount(BAND)
    const found = await ui.find({ type: 'Text', text: /^week:/ })
    const reset = await ui.find({ type: 'Text', text: /resets in \d+d/ })
    await ui.unmount()

    return { text: found?.text, isBold: found?.props.bold === true, color: found?.props.color, reset: reset?.text }
  }

  for (const [value, text, isBold, color] of [
    [42, 'week: 42% used', false, undefined],
    [80, 'week: 80% used', false, undefined],
    [81, 'week: 81% used', true, 'red'],
    [100, 'week: limit reached', true, 'red'],
    [104, 'week: limit reached', true, 'red'],
  ] as const) {
    expect(await week(value)).toEqual({ text, isBold, color, reset: '  |  resets in 3d 3h' })
  }
})

test('a window past its reset reads as reset, not as the last response left it', async ($, on) => {
  const { state, start } = setup($, on, Date.parse('2026-10-22T13:00:00Z'))

  const windows = async (weekResetsAt: string) => {
    // The figures the last response reported, from before the 5h window reset at 12:14.
    state.rateLimits = [
      { kind: 'five_hour', percentUsed: 96, resetsAt: '2026-10-22T12:14:00Z' },
      { kind: 'seven_day', percentUsed: 100, resetsAt: weekResetsAt },
    ]
    await start()
    const ui = await $.ui.mount(BAND)
    const found = await ui.findAll({ type: 'Text', text: /^(5h|week):|resets in/ })
    await ui.unmount()

    return found.map(one => `${one.props.color ?? (one.props.dimColor === true ? 'dim' : 'plain')}: ${one.text}`)
  }

  expect(await windows('2026-10-25T13:00:00Z')).toEqual([
    'dim: 5h: reset',
    'red: week: limit reached',
    'dim:   |  resets in 3d 0h',
  ])

  // The minute of the reset itself counts as past it.
  expect(await windows('2026-10-22T13:00:00Z')).toEqual(['dim: 5h: reset', 'dim: week: reset'])
})

test('a band short of rows drops its top margin and puts both windows on one row', async ($, on) => {
  const { state, start, rows } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.rateLimits = WINDOWS
  await start()

  // The whole band takes 7 rows.
  expect(await rows(7)).toEqual([
    '',
    'Unnamed session  run /rename <name> to set one',
    '/projects/a',
    'ctx: 10% used  |  Opus 5.5',
    '5h: 20% used  |  resets in 2h 14m',
    'week: 42% used  |  resets in 3d 3h',
    '○ waiting for input',
  ])
  expect(await rows(6)).toEqual([
    'Unnamed session  run /rename <name> to set one',
    '/projects/a',
    'ctx: 10% used  |  Opus 5.5',
    '5h: 20% used  |  resets in 2h 14m  ·  week: 42% used  |  resets in 3d 3h',
    '○ waiting for input',
  ])
})

test('the shells are in the count of rows: with two shells, a band of 8 rows is short of rows', async ($, on) => {
  const { state, start, rows } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  const backgroundIds = ['b1', 'b2']
  state.rateLimits = WINDOWS

  on('tool.call', () => ({ result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: backgroundIds.shift() } }))
  await start()

  for (const description of ['Dev server', 'Log']) {
    await $.tool.call({ tool: 'Bash', command: 'sleep 60', description, run_in_background: true })
  }

  // The whole band takes 9 rows: the 7 rows of a band with no shell, and a row for each shell.
  expect(await rows(9)).toEqual([
    '',
    'Unnamed session  run /rename <name> to set one',
    '/projects/a',
    'ctx: 10% used  |  Opus 5.5',
    '5h: 20% used  |  resets in 2h 14m',
    'week: 42% used  |  resets in 3d 3h',
    '○ waiting for input',
    '⚙ Dev server  · background',
    '⚙ Log  · background',
  ])
  expect(await rows(8)).toEqual([
    'Unnamed session  run /rename <name> to set one',
    '/projects/a',
    'ctx: 10% used  |  Opus 5.5',
    '5h: 20% used  |  resets in 2h 14m  ·  week: 42% used  |  resets in 3d 3h',
    '○ waiting for input',
    '⚙ Dev server  · background',
    '⚙ Log  · background',
  ])
})

test('a band short of rows keeps one window on a row of its own', async ($, on) => {
  const { state, start, rows } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.rateLimits = [{ kind: 'five_hour', percentUsed: 20, resetsAt: '2026-10-22T12:14:00Z' }]
  await start()

  // The whole band takes 6 rows. With no second window, the row has no separator.
  expect(await rows(5)).toEqual([
    'Unnamed session  run /rename <name> to set one',
    '/projects/a',
    'ctx: 10% used  |  Opus 5.5',
    '5h: 20% used  |  resets in 2h 14m',
    '○ waiting for input',
  ])
})

test('the band shows the Fable limit under the week, from the usage endpoint, whatever the model', async ($, on) => {
  const { state, start, rows } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.rateLimits = WINDOWS
  state.auth = SIGNED_IN
  state.usage = usageAnswer({ percent: 63, resets_at: FABLE_RESETS_AT })
  await start()

  expect(await rows()).toEqual([
    '',
    'Unnamed session  run /rename <name> to set one',
    '/projects/a',
    'ctx: 10% used  |  Opus 5.5',
    '5h: 20% used  |  resets in 2h 14m',
    'week: 42% used  |  resets in 3d 3h',
    'fable: 63% used  |  resets in 3d 3h',
    '○ waiting for input',
  ])
  expect(state.requests).toEqual([
    { url: 'https://api.anthropic.com/api/oauth/usage', auth: 'handle-1', beta: 'oauth-2025-04-20' },
  ])
})

test('without a claude.ai sign-in the band sends no usage request and shows no Fable row', async ($, on) => {
  const { state, start, fableRow } = setup($, on)
  state.usage = usageAnswer({ percent: 63, resets_at: FABLE_RESETS_AT })

  // No first-party credential, then an API key, which the usage endpoint does not take.
  for (const auth of [null, { handle: 'key-1', kind: 'api-key' }] as const) {
    state.auth = auth
    await start()
    expect(await fableRow()).toBeUndefined()
  }

  expect(state.requests).toEqual([])
})

test('a failed usage request keeps the Fable row, and an answer without a Fable limit removes it', async ($, on) => {
  const { state, clock, start, fableRow } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.auth = SIGNED_IN
  state.usage = usageAnswer({ percent: 63, resets_at: FABLE_RESETS_AT })
  await start()
  expect(await fableRow()).toBe('fable: 63% used  |  resets in 3d 3h')

  // Refused, a server error, a body that is not JSON, and an answer with no list of limits: none says
  // what Fable used.
  for (const usage of [
    { status: 429, text: '{"error":{"type":"rate_limit_error"}}' },
    { status: 500, text: '' },
    { status: 200, text: '<html>' },
    { status: 200, text: '{"five_hour":null,"seven_day":null}' },
  ]) {
    state.usage = usage
    await clock.advance(300_000)
    await start()
    expect(await fableRow()).toBe('fable: 63% used  |  resets in 3d 3h')
  }

  // A list of limits without a Fable one: the account has no Fable limit now.
  state.usage = usageAnswer()
  await clock.advance(300_000)
  await start()
  expect(await fableRow()).toBeUndefined()
  expect(state.requests).toHaveLength(6)
})

test('the Fable row reads like the week: bold red past 80%, and limit reached at 100%', async ($, on) => {
  const { state, clock, start } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.auth = SIGNED_IN

  const fable = async (percent: number) => {
    state.usage = usageAnswer({ percent, resets_at: FABLE_RESETS_AT })
    await clock.advance(300_000)
    await start()
    const ui = await $.ui.mount(BAND)
    const found = await ui.find({ type: 'Text', text: /^fable:/ })
    await ui.unmount()

    return { text: found?.text, isBold: found?.props.bold === true, color: found?.props.color }
  }

  for (const [value, text, isBold, color] of [
    [42, 'fable: 42% used', false, undefined],
    [80, 'fable: 80% used', false, undefined],
    [81, 'fable: 81% used', true, 'red'],
    [100, 'fable: limit reached', true, 'red'],
  ] as const) {
    expect(await fable(value)).toEqual({ text, isBold, color })
  }
})

test('the Fable row reads as reset once its reset time passes, with no new request', async ($, on) => {
  const { state, clock, start, fableRow } = setup($, on, Date.parse('2026-10-22T12:10:00Z'))
  state.auth = SIGNED_IN
  // The reset time as an ISO string, the other form the endpoint can give.
  state.usage = usageAnswer({ percent: 96, resets_at: '2026-10-22T12:14:00Z' })
  await start()
  expect(await fableRow()).toBe('fable: 96% used  |  resets in 0h 4m')

  // The refresh of each minute moves the clock of the band.
  await clock.advance(240_000)
  expect(await fableRow()).toBe('fable: reset')
  expect(state.requests).toHaveLength(1)
})

test('a Fable reset time that is not a date shows the row with no countdown', async ($, on) => {
  const { state, start, fableRow } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.auth = SIGNED_IN
  state.usage = usageAnswer({ percent: 63, resets_at: 'soon' })
  await start()

  expect(await fableRow()).toBe('fable: 63% used')
})

test('the band asks the usage endpoint at most once in 5 minutes', async ($, on) => {
  const { state, clock, start } = setup($, on)
  state.auth = SIGNED_IN
  state.usage = usageAnswer({ percent: 63, resets_at: FABLE_RESETS_AT })
  // The request runs after the hook returns: settle lets it run before the count.
  const complete = async () => {
    await $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer' })
    await clock.settle()
  }

  await start()
  await complete()
  await clock.advance(299_000)
  await complete()
  expect(state.requests).toHaveLength(1)

  await clock.advance(1_000)
  await complete()
  expect(state.requests).toHaveLength(2)
})

test('the start of the session and the end of a turn do not wait for the usage request', async ($, on) => {
  const { state, clock, fableRow } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.auth = SIGNED_IN
  state.usage = usageAnswer({ percent: 63, resets_at: FABLE_RESETS_AT })
  // The endpoint answers after 2 s.
  state.usageDelay = 2000
  let isStarted = false
  let isComplete = false

  void $.session.start({ cwd: state.cwd, surface: 'terminal', isInteractive: true }).then(() => {
    isStarted = true
  })
  await clock.settle()
  expect(isStarted).toBe(true)
  expect(state.requests).toHaveLength(1)
  expect(await fableRow()).toBeUndefined()

  await clock.advance(2000)
  expect(await fableRow()).toBe('fable: 63% used  |  resets in 3d 3h')

  // 5 minutes later, the end of a turn asks again and does not wait for the answer.
  state.usage = usageAnswer({ percent: 64, resets_at: FABLE_RESETS_AT })
  await clock.advance(300_000)
  void $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer' }).then(() => {
    isComplete = true
  })
  await clock.settle()
  expect(isComplete).toBe(true)
  expect(state.requests).toHaveLength(2)
  expect(await fableRow()).toBe('fable: 63% used  |  resets in 3d 3h')

  await clock.advance(2000)
  expect(await fableRow()).toBe('fable: 64% used  |  resets in 3d 3h')
})

test('a band short of rows keeps the Fable row on a row of its own', async ($, on) => {
  const { state, start, rows } = setup($, on, Date.parse('2026-10-22T10:00:00Z'))
  state.rateLimits = WINDOWS
  state.auth = SIGNED_IN
  state.usage = usageAnswer({ percent: 63, resets_at: FABLE_RESETS_AT })
  await start()

  // The whole band takes 8 rows.
  expect(await rows(8)).toContain('week: 42% used  |  resets in 3d 3h')
  expect(await rows(7)).toEqual([
    'Unnamed session  run /rename <name> to set one',
    '/projects/a',
    'ctx: 10% used  |  Opus 5.5',
    '5h: 20% used  |  resets in 2h 14m  ·  week: 42% used  |  resets in 3d 3h',
    'fable: 63% used  |  resets in 3d 3h',
    '○ waiting for input',
  ])
})

test('the last line says working during a turn and waiting for input otherwise', async ($, on) => {
  const { start } = setup($, on)
  await start()

  for (const [isWorking, text] of [[true, '● working'], [false, '○ waiting for input']] as const) {
    const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, isWorking } })
    expect((await ui.find({ type: 'Text', text: /^[●○] / }))?.text).toBe(text)
    await ui.unmount()
  }
})

test('the band gives its place to a survey', async ($, on) => {
  const { start } = setup($, on)
  await start()

  const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, hasSurvey: true } })
  expect(await ui.findAll({ type: 'Text' })).toEqual([])
  await ui.unmount()
})

test('an unnamed session hints at /rename; a named one shows its name alone', async ($, on) => {
  const { start } = setup($, on)
  await start()
  const hint = async () => {
    const ui = await $.ui.mount(BAND)
    const found = (await ui.find({ type: 'Text', text: /\/rename/ }))?.text
    await ui.unmount()

    return found
  }

  expect(await hint()).toBe('  run /rename <name> to set one')

  await $.command.run({ command: 'rename', args: 'Login screen', ...TYPED })
  expect(await hint()).toBeUndefined()
})

test('the last line waits for agents while subagents run, the main turn done', async ($, on) => {
  const { start } = setup($, on)
  await start()

  const status = async (isWorking: boolean) => {
    const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, isWorking } })
    const found = (await ui.find({ type: 'Text', text: /^[●○◐] / }))?.text
    await ui.unmount()

    return found
  }

  await $.turn.start({ text: 'a', turnId: 't1', agentId: 'a1' })
  await $.turn.start({ text: 'b', turnId: 't2', agentId: 'a2' })
  expect(await status(true)).toBe('● working · 2 agents running')
  expect(await status(false)).toBe('◐ waiting for 2 agents')

  await $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't1', agentId: 'a1', reason: 'answer' })
  expect(await status(false)).toBe('◐ waiting for 1 agent')

  await $.turn.complete({ answer: '', durationMs: 1, isAborted: true, turnId: 't2', agentId: 'a2', reason: 'aborted' })
  expect(await status(false)).toBe('○ waiting for input')
})

test('shell lines: yellow while a Bash call runs, magenta in the background until its notice', async ($, on) => {
  const { start, shellLines } = setup($, on)
  const backgroundIds = ['b1', 'b2', 'b3', 'b4']
  let duringCall: string[] = []

  on('tool.call', async (_, e) => {
    if (e.tool === 'TaskStop') {
      return { result: { message: 'stopped' } }
    }

    if (e.tool === 'Bash' && e.run_in_background === true) {
      return { result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: backgroundIds.shift() } }
    }

    duringCall = await shellLines()

    return { result: { stdout: 'ok', stderr: '', interrupted: false } }
  })
  on('prompt.submit', (_, e) => ({ text: e.text }))
  await start()

  await $.tool.call({ tool: 'Bash', command: 'xcodebuild build', description: 'Build the app', tool_use_id: 't1' })
  expect(duringCall).toEqual(['yellow: ⚙ Build the app'])
  expect(await shellLines()).toEqual([])

  await $.tool.call({ tool: 'Bash', command: 'tail -f build.log', run_in_background: true, tool_use_id: 't2' })
  expect(await shellLines()).toEqual(['magenta: ⚙ tail -f build.log  · background'])

  for (const id of ['t3', 't4', 't5']) {
    await $.tool.call({ tool: 'Bash', command: 'sleep 60', description: `Wait ${id}`, run_in_background: true, tool_use_id: id })
  }

  expect(await shellLines()).toEqual([
    'magenta: ⚙ tail -f build.log  · background',
    'magenta: ⚙ Wait t3  · background',
    'magenta: ⚙ Wait t4  · background',
    'dim:   +1 more',
  ])

  await $.prompt.submit({
    text: '<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n</task-notification>\n'
      + '<task-notification>\n<task-id>b3</task-id>\n<status>failed</status>\n</task-notification>',
    wait: false,
    origin: { kind: 'task-notification' },
  })
  expect(await shellLines()).toEqual(['magenta: ⚙ Wait t3  · background', 'magenta: ⚙ Wait t5  · background'])

  await $.tool.call({ tool: 'TaskStop', task_id: 'b4' })
  expect(await shellLines()).toEqual(['magenta: ⚙ Wait t3  · background'])
})

// The notices of a background shell as Claude Code 2.1.345 writes them. The notice of its end has a
// <status>. The notice that its output stopped at a question has none, and the shell still runs.
const endNotice = (taskId: string, label: string) =>
  `<task-notification>\n<task-id>${taskId}</task-id>\n<tool-use-id>toolu_${taskId}</tool-use-id>\n`
  + `<output-file>/tmp/tasks/${taskId}.output</output-file>\n<status>completed</status>\n`
  + `<summary>Background command "${label}" completed (exit code 0)</summary>\n</task-notification>`

const waitingNotice = (taskId: string, label: string) =>
  `<task-notification>\n<task-id>${taskId}</task-id>\n<tool-use-id>toolu_${taskId}</tool-use-id>\n`
  + `<output-file>/tmp/tasks/${taskId}.output</output-file>\n`
  + `<summary>Background command "${label}" appears to be waiting for interactive input</summary>\n`
  + '</task-notification>\nLast output:\nOk to proceed? (y/n)\n\n'
  + 'The command is likely blocked on an interactive prompt. Stop this task and re-run with piped input '
  + '(e.g., `echo y | command`) or a non-interactive flag if one exists.'

test('a background shell stays until the notice of its end: a notice that it waits for input has no status', async ($, on) => {
  const { start, shellLines } = setup($, on)
  const backgroundIds = ['b1', 'b2']

  on('tool.call', () => ({ result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: backgroundIds.shift() } }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  await start()

  for (const description of ['Make the app', 'Dev server']) {
    await $.tool.call({ tool: 'Bash', command: 'npm run', description, run_in_background: true })
  }

  const notify = (text: string) => $.prompt.submit({ text, wait: false, origin: { kind: 'task-notification' } })

  // One prompt can hold the notices of two shells: only the shell whose notice has a <status> ended.
  await notify(`${waitingNotice('b1', 'Make the app')}\n${endNotice('b2', 'Dev server')}`)
  expect(await shellLines()).toEqual(['magenta: ⚙ Make the app  · background'])

  await notify(endNotice('b1', 'Make the app'))
  expect(await shellLines()).toEqual([])
})

test('TaskStop removes a row only when it stopped the shell, by task_id or by the old shell_id', async ($, on) => {
  const { start, shellLines } = setup($, on)
  const backgroundIds = ['b1', 'b2']
  let isStopFailing = true

  on('tool.call', (_, e) => {
    if (e.tool === 'TaskStop') {
      return isStopFailing ? { result: { message: 'no such task' }, isError: true } : { result: { message: 'stopped' } }
    }

    return { result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: backgroundIds.shift() } }
  })
  await start()

  for (const description of ['Dev server', 'Log']) {
    await $.tool.call({ tool: 'Bash', command: 'sleep 60', description, run_in_background: true })
  }

  await $.tool.call({ tool: 'TaskStop', task_id: 'b1' })
  expect(await shellLines()).toEqual(['magenta: ⚙ Dev server  · background', 'magenta: ⚙ Log  · background'])

  isStopFailing = false
  await $.tool.call({ tool: 'TaskStop', shell_id: 'b1' })
  expect(await shellLines()).toEqual(['magenta: ⚙ Log  · background'])
})

test('a Bash call that fails with an error removes its row', async ($, on) => {
  const { start, shellLines } = setup($, on)
  let duringCall: string[] = []

  on('tool.call', async () => {
    duringCall = await shellLines()
    throw new Error('the tool failed')
  })
  await start()

  const outcome = await $.tool.call({ tool: 'Bash', command: 'make', description: 'Build the app' }).then(
    () => 'resolved',
    () => 'rejected',
  )
  expect(duringCall).toEqual(['yellow: ⚙ Build the app'])
  expect([outcome, await shellLines()]).toEqual(['rejected', []])
})

test('a Bash call running now shows ahead of the background shells', async ($, on) => {
  const { start, shellLines } = setup($, on)
  const backgroundIds = ['b1', 'b2', 'b3']
  let duringCall: string[] = []

  on('tool.call', async (_, e) => {
    if (e.tool === 'Bash' && e.run_in_background === true) {
      return { result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: backgroundIds.shift() } }
    }

    duringCall = await shellLines()

    return { result: { stdout: 'ok', stderr: '', interrupted: false } }
  })
  await start()

  for (const id of ['t1', 't2', 't3']) {
    await $.tool.call({ tool: 'Bash', command: 'sleep 60', description: `Wait ${id}`, run_in_background: true, tool_use_id: id })
  }

  await $.tool.call({ tool: 'Bash', command: 'xcodebuild build', description: 'Build the app', tool_use_id: 't4' })
  expect(duringCall).toEqual([
    'yellow: ⚙ Build the app',
    'magenta: ⚙ Wait t1  · background',
    'magenta: ⚙ Wait t2  · background',
    'dim:   +1 more',
  ])
})

test('a Bash call takes one row: a command or a description of several lines shows its first line', async ($, on) => {
  const { start, shellLines } = setup($, on)
  let duringCall: string[] = []

  on('tool.call', async () => {
    duringCall = await shellLines()

    return { result: { stdout: 'ok', stderr: '', interrupted: false } }
  })
  await start()

  // A Text draws a row for each line of its text, and the band counts one row for each call.
  for (const [input, line] of [
    [{ command: "python3 - <<'PY'\nimport os\nprint(os.getcwd())\nPY" }, "yellow: ⚙ python3 - <<'PY'…"],
    [{ command: 'git status' }, 'yellow: ⚙ git status'],
    [{ command: 'make', description: 'Build the app\nand its tests' }, 'yellow: ⚙ Build the app…'],
  ] as const) {
    await $.tool.call({ tool: 'Bash', ...input })
    expect(duringCall).toEqual([line])
  }
})

test("a subagent's shells go when its turn ends: the engine stops them with no notice", async ($, on) => {
  const { start, shellLines } = setup($, on)
  const backgroundIds = ['b1', 'b2', 'b3']

  on('tool.call', () => ({ result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: backgroundIds.shift() } }))
  await start()

  const background = (description: string, agentId?: string) =>
    $.tool.call({ tool: 'Bash', command: 'sleep 60', description, run_in_background: true, ...(agentId ? { agentId } : {}) })
  const complete = (agentId?: string) =>
    $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer', ...(agentId ? { agentId } : {}) })

  await background('Main loop')
  await background('Agent one', 'a1')
  await background('Agent two', 'a2')
  await complete('a1')
  expect(await shellLines()).toEqual(['magenta: ⚙ Main loop  · background', 'magenta: ⚙ Agent two  · background'])

  // The main loop's background shells outlive its turn.
  await complete()
  expect(await shellLines()).toEqual(['magenta: ⚙ Main loop  · background', 'magenta: ⚙ Agent two  · background'])
})

test('shells an earlier version stored, without their agent, are dropped', async ($, on) => {
  const { start, shellLines } = setup($, on)
  on('state.get', { plugin: 'header-title', key: 'shells' }, () => ({
    value: { value: [{ id: 't1', taskId: 'b1', label: 'Find turn.step dispatch sites' }], version: 1 },
  }))
  await start()

  expect(await shellLines()).toEqual([])
})
