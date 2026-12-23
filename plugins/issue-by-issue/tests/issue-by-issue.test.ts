import type { SessionMessage } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

// A slash command as the person types it at the prompt, in the fullscreen layout of an 80-column terminal.
const TYPED = { origin: { kind: 'composer' }, presentation: { isFullscreen: true, columns: 80 } } as const

// Findings as /code-review reports them: the input of its ReportFindings call.
const F1 = {
  file: 'src/cart.js',
  line: 42,
  severity: 'important',
  summary: 'The total skips the discount when the cart has one item.',
  failure_scenario: '1 item + a 10% code → the full price is charged.',
}
const F2 = {
  file: 'src/util.js',
  severity: 'nit',
  summary: 'The helper name does not say what it returns.',
  failure_scenario: 'A reader calls it for a count and gets a list.',
}
const F3 = {
  file: 'src/api.js',
  line: 7,
  severity: 'pre_existing',
  outcome: 'fixed',
  summary: 'The timeout is in seconds, the client sends milliseconds.',
  failure_scenario: 'A 5 s timeout waits 83 minutes.',
}
// F1 with the short title that a review can give.
const TITLED = { ...F1, short_summary: 'One-item carts lose the discount' }

// The titles of the cards of F1, F2 and F3: the first sentence, here the whole summary.
const T1 = 'The total skips the discount when the cart has one item'
const T2 = 'The helper name does not say what it returns'
const T3 = 'The timeout is in seconds, the client sends milliseconds'

// An answer that never comes: the dialog stays open, and the test looks at the card above it.
const OPEN = Symbol('open')

// The rows of a transcript with one ReportFindings call of the main conversation for each review.
const review = (...reviews: readonly unknown[]): SessionMessage[] =>
  reviews.map((findings, i) => ({
    role: 'assistant',
    text: '',
    toolUses: [{ tool_use_id: `r${i}`, tool: 'ReportFindings', input: { findings } }],
  }))

const said = (text: string): SessionMessage => ({ role: 'user', text, toolUses: [] })

// The end of a background agent as the terminal puts it into the conversation (2.1.353): it writes <, > and & of the
// result as entities. An agent that failed or was stopped has no result.
const ended = (
  result: string | undefined,
  { id = 'a1', name = '/code-review medium', status = 'completed' }: { id?: string; name?: string; status?: string } = {},
) =>
  said(
    [
      '<task-notification>',
      `<task-id>${id}</task-id>`,
      `<output-file>/tmp/tasks/${id}.output</output-file>`,
      `<status>${status}</status>`,
      `<summary>Agent "${name}" ${status === 'completed' ? 'finished' : 'was stopped by user'}</summary>`,
      '<note>A task-notification fires each time this agent stops with no live background children of its own.</note>',
      ...(result === undefined
        ? []
        : [`<result>${result.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')}</result>`]),
      '<usage><subagent_tokens>2</subagent_tokens><tool_uses>0</tool_uses><duration_ms>61</duration_ms></usage>',
      '</task-notification>',
    ].join('\n'),
  )

// The list of a review from the medium level up, as its instructions ask for it.
const listOf = (...findings: readonly unknown[]) => '```json\n' + JSON.stringify(findings, null, 2) + '\n```'

const REVIEWED = {
  file: 'src/sum.ts',
  line: 9,
  severity: 'important',
  summary:
    'An empty cart shows a wrong total. `sum<T>()` in `total` starts at 1 && never checks `items.length > 0`. Fix: start the sum at 0.',
  failure_scenario: 'No items → the page shows 1, not 0. The text </result> stays text.',
}

type Rows = SessionMessage[] | { deny: string }

type Options = {
  rows?: Rows
  // What the person answers in each dialog, in order: a label, typed text, null for Esc, or OPEN.
  answers?: (string | null | typeof OPEN)[]
  isPromptDropped?: boolean
  // Whether the engine gives an error for each prompt.
  isPromptFailed?: boolean
  // What the engine says to a row for a card: it draws the row, it does not, or a hook above the mod refuses it.
  rowAnswer?: 'drawn' | 'not drawn' | 'refused'
  // Runs while the engine places the first row.
  duringFirstRow?: () => Promise<unknown>
}

type Drawn = { type?: string; props?: Record<string, unknown>; children?: unknown[] }

const textOf = (node: unknown): string => {
  if (typeof node === 'string') {
    return node
  }

  if (Array.isArray(node)) {
    return node.map(textOf).join('')
  }

  if (typeof node !== 'object' || node === null) {
    return ''
  }

  const { props = {}, children = [] } = node as Drawn

  return typeof props.text === 'string' ? props.text : textOf(children)
}

// The texts of a drawing from top to bottom: one for each element that is not a Box.
const linesOf = (node: unknown): string[] => {
  if (typeof node !== 'object' || node === null) {
    return typeof node === 'string' ? [node] : []
  }

  const { type, children = [] } = node as Drawn

  return type === 'Box' ? children.flat().flatMap(linesOf) : [textOf(node)]
}

// The engine the mod runs on. lines, commands, prompts, asked and rowIds list what the mod logged, registered,
// submitted, asked in the dialog, and placed in the transcript.
const setup = ($: Parameters<TestBody>[0], on: Parameters<TestBody>[1], options: Options = {}) => {
  const lines: string[] = []
  const commands: string[] = []
  const prompts: string[] = []
  const origins: unknown[] = []
  const asked: { question: string; header: string; options: string[] }[] = []
  const rowIds: string[] = []
  const answers = [...(options.answers ?? [])]
  let rows: Rows = options.rows ?? []
  let sessionId = 's1'
  const clock = mock.clock(on)
  const session = mock.session(on)

  on('ui.log', (_, e) => {
    lines.push(e.text)

    return { value: undefined }
  })
  on('command.register', (_, e) => {
    commands.push(e.name)

    return { value: { command: e.name } }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.messages', () => ({ value: rows }))
  on('session.id', () => ({ value: sessionId }))
  // The engine puts a summary in the place of the conversation.
  on('session.compact', () => ({ messages: [said('This session is being continued from a previous conversation.')] }))
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('tool.call', { tool: 'AskUserQuestion' }, (_, e) => {
    const [first] = e.questions

    if (first === undefined) {
      return { deny: 'no question' }
    }

    asked.push({ question: first.question, header: first.header, options: first.options.map(option => option.label) })

    const answer = answers.shift()

    if (answer === undefined || answer === null) {
      return { deny: 'dismissed' }
    }

    if (answer === OPEN) {
      return new Promise<never>(() => {})
    }

    return { result: { questions: e.questions, answers: { [first.question]: answer } } }
  })
  on('ui.place', async (_, e) => {
    if (options.rowAnswer === 'refused') {
      return { deny: 'no rows here' }
    }

    if (options.rowAnswer === 'not drawn') {
      return { value: { isPlaced: false, reason: 'no room for the row' } }
    }

    rowIds.push(e.id)

    if (rowIds.length === 1) {
      await options.duringFirstRow?.()
    }

    return { value: { isPlaced: true, requestId: `row-${e.id}` } }
  })
  on('prompt.submit', (_, e) => {
    prompts.push(e.text)
    origins.push(e.origin)

    if (options.isPromptFailed) {
      throw new Error('no prompt here')
    }

    return options.isPromptDropped ? { drop: 'refused' } : { text: e.text }
  })

  const start = (isInteractive = true) =>
    $.session.start({ cwd: '/projects/a', surface: isInteractive ? 'terminal' : null, isInteractive })

  // What /issue-by-issue answers, once the work it started has settled.
  const run = async () => {
    const { text } = await $.command.run({ command: 'issue-by-issue', args: '', ...TYPED })
    await clock.settle()

    return text ?? ''
  }

  const startTurn = (turnId: string, text: string, agentId?: string) =>
    $.turn.start({ turnId, text, ...(agentId === undefined ? {} : { agentId }) })

  // The end of a turn that started: of the main conversation, or of a subagent with agentId.
  const completeTurn = async (turnId: string, { agentId, isAborted = false }: { agentId?: string; isAborted?: boolean } = {}) => {
    await $.turn.complete({
      answer: '',
      durationMs: 1,
      isAborted,
      turnId,
      reason: isAborted ? 'aborted' : 'answer',
      ...(agentId === undefined ? {} : { agentId }),
    })
    await clock.settle()
  }

  // A whole turn of Claude. It starts with the last prompt of the mod, unless a test gives another text.
  const endTurn = async ({ text = prompts.at(-1) ?? '', ...end }: { text?: string; agentId?: string; isAborted?: boolean } = {}) => {
    await startTurn('t', text, end.agentId)
    await completeTurn('t', end)
  }

  const setRows = (next: Rows) => {
    rows = next
  }

  // A /compact: rest is what the conversation keeps, or gets, after the summary.
  const compact = async (...rest: SessionMessage[]) => {
    const { messages = [] } = await $.session.compact({ trigger: 'manual', messages: Array.isArray(rows) ? rows : [] })

    rows = [...messages, ...rest]
  }

  // A /clear: an empty conversation, in a session with another ID.
  const clear = () => {
    rows = []
    sessionId = 's2'
  }

  // A row as a terminal of that many columns draws it, or a surface that did not measure its width.
  const mountRow = (id: string, columns?: number) =>
    $.ui.mount({
      plugin: 'issue-by-issue',
      surface: 'terminal',
      component: 'Placed',
      props: { id, plugin: 'issue-by-issue' },
      ...(columns === undefined ? {} : { viewport: { columns, rows: 40 } }),
    })

  // The rows that the mod placed, in order, each as the texts that it shows now.
  const cards = async () => {
    const shown: string[][] = []

    for (const id of rowIds) {
      const ui = await mountRow(id)

      shown.push(linesOf(await ui.drawn()))
      await ui.unmount()
    }

    return shown
  }

  return {
    lines, commands, prompts, origins, asked, rowIds, appended: session.appended, clock, start, run, startTurn, completeTurn, endTurn, setRows, compact, clear, mountRow, cards,
  }
}

test('a session start registers /issue-by-issue', async ($, on) => {
  const { commands, start } = setup($, on)

  await start()
  expect(commands).toEqual(['issue-by-issue'])
})

const UNREADABLE =
  'The last /code-review gave no list of issues that this command can read. With --fix or --comment, a review can end without it.'

test('with no review in the session, the command says so in one line and asks nothing', async ($, on) => {
  const { asked, start, run } = setup($, on, {
    rows: [
      { role: 'user', text: 'Check the cart', toolUses: [] },
      { role: 'assistant', text: 'Done', toolUses: [{ tool_use_id: 'b1', tool: 'Bash', input: { command: 'ls' } }] },
    ],
  })

  await start()

  const text = await run()

  expect(text).toBe('No /code-review result in this session. Run /code-review first, then /issue-by-issue.')
  expect(text.split('\n')).toHaveLength(1)
  expect(asked).toEqual([])
})

test('a review with no issues says so and asks nothing', async ($, on) => {
  const { asked, start, run } = setup($, on, { rows: review([]) })

  await start()
  expect(await run()).toBe('The last /code-review found no issues.')
  expect(asked).toEqual([])
})

test('the answer counts the issues of the review', async ($, on) => {
  const { start, run, setRows } = setup($, on, { rows: review([F1]) })

  await start()
  expect(await run()).toBe('1 issue from the last review')

  setRows(review([F1, F2]))
  expect(await run()).toBe('2 issues from the last review')
})

test('the last review counts, also when it found nothing', async ($, on) => {
  const { asked, start, run, setRows } = setup($, on, { rows: review([F1], []) })

  await start()
  expect(await run()).toBe('The last /code-review found no issues.')
  expect(asked).toEqual([])

  setRows(review([], [F1, F2]))
  expect(await run()).toBe('2 issues from the last review')
})

test('a report that the mod cannot read stops with a message', async ($, on) => {
  const { asked, start, run, setRows } = setup($, on)

  await start()

  for (const input of [{ findings: 'x' }, { findings: [{ file: 'a.js' }] }, {}]) {
    setRows([{ role: 'assistant', text: '', toolUses: [{ tool_use_id: 'r', tool: 'ReportFindings', input }] }])
    expect(await run(), JSON.stringify(input)).toBe(UNREADABLE)
  }

  expect(asked).toEqual([])
})

const NO_ISSUES = 'The last /code-review found no issues.'
const RUNNING = 'The last /code-review has no result yet. When it ends, type /issue-by-issue again.'
const STOPPED = 'The last /code-review stopped before its end, so it has no result. Run it again, then type /issue-by-issue.'

test('after a /code-review in the terminal, the issues come from the message at its end', async ($, on) => {
  // Claude Code can put a note before the result, and the review can write words around its list.
  const note = 'Note: claude-sonnet-5[1m] (the safety classifier) was unavailable when reviewing this subagent\'s work.\n\n'
  const rows = [said('/code-review medium'), ended(`${note}Two issues:\n\n${listOf(REVIEWED, F2)}\n\n[Done]`)]
  const { cards, start, run } = setup($, on, { rows, answers: ['Skip', OPEN] })

  await start()
  expect(await run()).toBe('2 issues from the last review')
  expect(await cards()).toEqual([
    ['1 of 2 · skipped · An empty cart shows a wrong total'],
    [`● nit  ${T2}`, '  src/util.js', 'How it fails', F2.failure_scenario],
  ])
})

test('the card of a review in the terminal shows its text as the review wrote it', async ($, on) => {
  const { cards, start, run } = setup($, on, { rows: [ended(JSON.stringify([REVIEWED]))], answers: [OPEN] })

  await start()
  await run()
  expect(await cards()).toEqual([
    [
      '● important  An empty cart shows a wrong total',
      '  src/sum.ts:9',
      '`sum<T>()` in `total` starts at 1 && never checks `items.length > 0`.',
      'How it fails',
      'No items → the page shows 1, not 0. The text </result> stays text.',
      'Fix',
      'Start the sum at 0.',
    ],
  ])
})

test('a low review gives one line for each issue', async ($, on) => {
  const result = [
    'src/my-cart.js:42 — Important — The total is wrong. `[{}]` costs 1. Fix: start the sum at 0.',
    '- `src/log in.js:3` — **pre_existing** — [security] The log keeps the token.',
    '2. `src/util.js — nit — The name `getItems` is wrong. Fix: rename it.`',
    '',
    'That is all - nothing important - in the other files.',
  ].join('\n')
  const { cards, start, run } = setup($, on, { rows: [said('/code-review low'), ended(result, { name: '/code-review low' })], answers: ['Skip', 'Skip', OPEN] })

  await start()
  expect(await run()).toBe('3 issues from the last review')
  expect(await cards()).toEqual([
    ['1 of 3 · skipped · The total is wrong'],
    ['2 of 3 · skipped · [security] The log keeps the token'],
    ['● nit  The name getItems is wrong', '  src/util.js', 'Fix', 'Rename it.'],
  ])
})

test('a low review loses no issue: a severity that the mod does not know, no severity, and text on the next line', async ($, on) => {
  const result = [
    'Seven issues:',
    'src/a.js:12 — critical — The total is wrong.',
    '  It starts at 1.',
    '  Fix: start at 0.',
    '- `src/b.js:3-9` - The log keeps the token.',
    '',
    'src/c.js:7 — nit — The name is wrong.',
    '',
    'src/d.js:8: nit-pick: the date is wrong.',
    '',
    '**src/e.js:9** (important): The list is empty. It shows:',
    '',
    '```',
    '[]',
    '```',
    '',
    'src/f.js:10 **nit** — The word is wrong.',
    '',
    'src/g.js:11 Important users see a blank page.',
    '',
    'I did not look at the tests. The fix of src/c.js:7 — a new name — is easy.',
  ].join('\n')
  const skips = ['Skip', 'Skip', 'Skip', 'Skip', 'Skip', 'Skip']
  const { cards, start, run } = setup($, on, { rows: [ended(result)], answers: ['Skip', 'Skip', 'Skip', 'Skip', OPEN, ...skips, OPEN] })

  await start()
  expect(await run()).toBe('7 issues from the last review')
  expect(await cards()).toEqual([
    ['1 of 7 · skipped · critical — The total is wrong'],
    ['2 of 7 · skipped · The log keeps the token'],
    ['3 of 7 · skipped · The name is wrong'],
    ['4 of 7 · skipped · nit-pick: the date is wrong'],
    ['● important  The list is empty', '  src/e.js:9', 'It shows:'],
  ])

  await run()
  expect((await cards()).slice(-2)).toEqual([
    ['6 of 7 · skipped · The word is wrong'],
    ['Important users see a blank page', 'src/g.js:11'],
  ])
})

test('the list of a review can stand in words or in an object, and code in the words is no list', async ($, on) => {
  const { start, run, setRows } = setup($, on)
  const list = JSON.stringify([REVIEWED, F2])

  await start()

  for (const result of [`Findings: ${list} in \`items[0]\`.`, `{"findings": ${list}}`, `\`[]\` and [{"a": 1}] are code.\n${list}`]) {
    setRows([ended(result)])
    expect(await run(), result.slice(0, 30)).toBe('2 issues from the last review')
  }
})

test('an issue with no failure of its own goes to Claude with its full text and nothing more', async ($, on) => {
  const rows = [ended('src/a.js:4 — important — The total is wrong. Fix: start at 0.')]
  const { prompts, start, run, endTurn } = setup($, on, { rows, answers: ['Explain more', 'Save to comment'] })

  await start()
  await run()
  await endTurn()
  expect(prompts).toHaveLength(2)
  expect(prompts[0]).toContain('\n\nIssue 1 of 1 · important · src/a.js:4\nThe total is wrong. Fix: start at 0.\n\n')
  expect(prompts[1]).toContain('Issues I saved to comment:\n1. src/a.js:4 · The total is wrong. Fix: start at 0.\n\n')
})

test('a review in the terminal with no issues says so', async ($, on) => {
  const { asked, start, run, setRows } = setup($, on)

  await start()

  for (const result of ['[]', '```json\n[]\n```', '{"findings": []}', '[]\n\nAll is good.', '(none)', 'I read the diff.\n\n(none)']) {
    setRows([...review([F1]), said('/code-review'), ended(result)])
    expect(await run(), result).toBe(NO_ISSUES)
  }

  expect(asked).toEqual([])
})

test('a review that did not end yet says so, and an older review does not come back', async ($, on) => {
  const { asked, start, run, setRows } = setup($, on)
  const skill = (isError: boolean): SessionMessage => ({
    role: 'assistant',
    text: '',
    toolUses: [{ tool_use_id: 's1', tool: 'Skill', input: { skill: 'code-review', args: 'low' }, ...(isError ? { isError } : {}) }],
  })

  await start()

  for (const row of [said('/code-review'), said('/code-review high src/cart.js'), skill(false)]) {
    setRows([...review([F1]), row])
    expect(await run(), row.text).toBe(RUNNING)
  }

  setRows([said('/code-reviewer'), said('Use /code-review later'), skill(true)])
  expect(await run()).toBe('No /code-review result in this session. Run /code-review first, then /issue-by-issue.')
  expect(asked).toEqual([])
})

test('a review that failed or was stopped says so, and an older review does not come back', async ($, on) => {
  const { asked, start, run, setRows } = setup($, on)

  await start()

  for (const status of ['failed', 'killed']) {
    setRows([ended(listOf(F1), { id: 'a1' }), said('/code-review'), ended(undefined, { id: 'a2', status })])
    expect(await run(), status).toBe(STOPPED)
  }

  expect(asked).toEqual([])
})

test('a review that ends with no list says so', async ($, on) => {
  const { asked, start, run, setRows } = setup($, on)

  await start()

  // The words of a review with --fix can name a file and a line, as an issue does.
  const texts = [
    'I fixed the total and skipped the name.',
    'src/cart.js:42 — the sum now starts at 0.\nsrc/util.js:3 — skipped, the name is right.',
    'It returns [] for no items.',
    'For no items, it returns:\n\n```\n[]\n```\n\nThat is correct.',
    '[1, 2]',
    '[{"file": "a.js"}]',
    '[{"file": "a.js", "summary": "Cut',
    '',
  ]

  for (const result of texts) {
    setRows([...review([F1]), said('/code-review'), ended(result)])
    expect(await run(), result).toBe(UNREADABLE)
  }

  expect(asked).toEqual([])
})

test('the list of a review stays, also when its agent answers a question later', async ($, on) => {
  const { start, run, setRows } = setup($, on)
  const first = ended(listOf(F1, F2), { id: 'a1' })
  // Each answer names one issue again, or has a list that is code.
  const answers = [
    'Yes, I am sure:\n\nsrc/cart.js:42 — the loop starts at the second item.',
    'This one is the worst:\n\nsrc/cart.js:42 — important — The total skips the discount.',
    'It returns this list:\n\n```\n[]\n```',
    listOf(F1),
  ]

  await start()

  for (const answer of answers) {
    setRows([first, ended(answer, { id: 'a1' }), ended(undefined, { id: 'a1', status: 'killed' })])
    expect(await run(), answer).toBe('2 issues from the last review')
  }

  // A review that gave no list, or found nothing, can give its issues later.
  for (const result of ['All is in the list above.', '(none)']) {
    setRows([ended(result, { id: 'a1' }), ended(listOf(F1, F2), { id: 'a1' })])
    expect(await run(), result).toBe('2 issues from the last review')
  }

  setRows([first, said('/code-review'), ended('Nothing to list.', { id: 'a2' })])
  expect(await run()).toBe(UNREADABLE)
})

test('an answer from the agent of an older review does not replace the last review', async ($, on) => {
  const { start, run, setRows } = setup($, on)
  const older = ended(listOf(F3), { id: 'a1' })
  const answers = [ended('Yes, I am sure.', { id: 'a1' }), older, ended(undefined, { id: 'a1', status: 'killed' })]

  await start()

  setRows([older, said('/code-review'), ...answers])
  expect(await run()).toBe(RUNNING)

  setRows([older, said('/code-review'), ended(listOf(F1, F2), { id: 'a2' }), ...answers])
  expect(await run()).toBe('2 issues from the last review')

  setRows([older, said('/code-review'), ended(undefined, { id: 'a2', status: 'killed' }), ...answers])
  expect(await run()).toBe(STOPPED)
})

test('of two reviews at the same time, one with no list does not hide the list of the other one', async ($, on) => {
  const { start, run, setRows } = setup($, on)
  const both = [said('/code-review'), said('/code-review low src/cart.js'), ended(listOf(F1, F2), { id: 'a2' })]

  await start()

  for (const other of [ended(undefined, { id: 'a1', status: 'killed' }), ended('I fixed it.', { id: 'a1' }), ended('[]', { id: 'a1' })]) {
    setRows([...both, other])
    expect(await run(), other.text).toBe('2 issues from the last review')
  }
})

test('a review that a person stopped and then continued counts with its list', async ($, on) => {
  const { start, run } = setup($, on, {
    rows: [said('/code-review'), ended(undefined, { id: 'a1', status: 'killed' }), ended(listOf(F1, F2), { id: 'a1' })],
  })

  await start()
  expect(await run()).toBe('2 issues from the last review')
})

test('the last review counts, from the message at its end or from ReportFindings', async ($, on) => {
  const { start, run, setRows } = setup($, on)

  await start()

  setRows([...review([F1]), ended(listOf(F1, F2))])
  expect(await run()).toBe('2 issues from the last review')

  setRows([ended(listOf(F1, F2)), ...review([F1])])
  expect(await run()).toBe('1 issue from the last review')
})

test('after a /compact, the last review is still there, also after a second one', async ($, on) => {
  const { start, run, compact } = setup($, on, { rows: [said('/code-review medium'), ended(listOf(F1, F2))] })

  await start()
  await compact()
  expect(await run()).toBe('2 issues from the last review')

  await compact()
  expect(await run()).toBe('2 issues from the last review')
})

test('after a /compact, a newer review counts, and a later answer of the old one does not', async ($, on) => {
  const { start, run, compact, setRows } = setup($, on, { rows: [said('/code-review medium'), ended(listOf(F1, F2))] })

  await start()
  await compact(ended(listOf(F3)), ended('It fails for each cart.'))
  expect(await run()).toBe('2 issues from the last review')

  setRows([said('/code-review low')])
  expect(await run()).toBe(RUNNING)

  setRows([said('/code-review low'), ended(listOf(F3), { id: 'a2' })])
  expect(await run()).toBe('1 issue from the last review')
})

test('a review that runs during a /compact counts at its end', async ($, on) => {
  const { start, run, compact } = setup($, on, { rows: [said('/code-review medium')] })

  await start()
  await compact()
  expect(await run()).toBe(RUNNING)

  await compact(ended(listOf(F1)))
  expect(await run()).toBe('1 issue from the last review')
})

test('after a /compact that keeps the last messages, the review in them counts', async ($, on) => {
  const rows = [said('/code-review medium'), ended(listOf(F1, F2))]
  const { start, run, compact } = setup($, on, { rows })

  await start()
  await compact(...rows)
  expect(await run()).toBe('2 issues from the last review')
})

test('after a /clear, no review comes back', async ($, on) => {
  const { start, run, compact, clear } = setup($, on, { rows: [said('/code-review medium'), ended(listOf(F1))] })

  await start()
  await compact()
  clear()
  expect(await run()).toBe('No /code-review result in this session. Run /code-review first, then /issue-by-issue.')
})

test('the /compact of a subagent does not change the last review', async ($, on) => {
  const { start, run } = setup($, on)

  await start()
  await $.session.compact({ agentId: 'a1', trigger: 'auto', messages: review([F1]) })
  expect(await run()).toBe('No /code-review result in this session. Run /code-review first, then /issue-by-issue.')
})

test('the end of another agent is no review, and two ends can come in one message', async ($, on) => {
  const { start, run, setRows } = setup($, on)
  const other = ended(listOf(F1), { id: 'b1', name: 'Check the /code-review docs' })

  await start()

  setRows([other])
  expect(await run()).toBe('No /code-review result in this session. Run /code-review first, then /issue-by-issue.')

  setRows([said(`${ended(listOf(F1, F2)).text}\n${other.text}`)])
  expect(await run()).toBe('2 issues from the last review')
})

test('a session with nobody at the prompt does not start a walk', async ($, on) => {
  const { asked, start, run } = setup($, on, { rows: review([F1]) })

  await start(false)
  expect(await run()).toBe('This command needs an interactive session: it asks you about each issue in a dialog.')
  expect(asked).toEqual([])
})

test('a transcript that the session refuses to give stops with its reason', async ($, on) => {
  const { asked, start, run } = setup($, on, { rows: { deny: 'no' } })

  await start()
  expect(await run()).toBe('Cannot read this session: no')
  expect(asked).toEqual([])
})

// The engine puts "issue-by-issue: " before each line that the mod logs, so the lines start with the count.
const CHOICES = ['Skip', 'Save for later', 'Save to comment', 'Explain more']

const ASK = 'What do you want to do with this issue?'

test('a card above the dialog shows one issue: its severity, title, file and line, problem, and how it fails', async ($, on) => {
  const { asked, cards, start, run } = setup($, on, { rows: review([TITLED, F2, F3]), answers: [OPEN] })

  await start()
  await run()
  expect(await cards()).toEqual([
    ['● important  One-item carts lose the discount', '  src/cart.js:42', F1.summary, 'How it fails', F1.failure_scenario],
  ])
  expect(asked).toEqual([{ question: ASK, header: '1 of 3', options: CHOICES }])
})

test('a card shows no severity, line or failure that the review did not give, and it shows the outcome', async ($, on) => {
  const { cards, start, run, setRows } = setup($, on, { answers: [OPEN, OPEN, OPEN, OPEN, OPEN] })
  const fails = (finding: { failure_scenario: string }) => ['How it fails', finding.failure_scenario]
  const cases = [
    { finding: F2, shown: [`● nit  ${T2}`, '  src/util.js', ...fails(F2)] },
    { finding: F3, shown: [`● pre-existing  ${T3}`, '  src/api.js:7 · review outcome: fixed', ...fails(F3)] },
    { finding: { ...F1, severity: undefined }, shown: [T1, 'src/cart.js:42', ...fails(F1)] },
    { finding: { ...F1, failure_scenario: undefined }, shown: [`● important  ${T1}`, '  src/cart.js:42'] },
    { finding: { ...F1, failure_scenario: ' ' }, shown: [`● important  ${T1}`, '  src/cart.js:42'] },
  ]

  await start()

  for (const { finding, shown } of cases) {
    setRows(review([finding]))
    await run()
    expect((await cards()).at(-1), shown.join(' / ')).toEqual(shown)
  }
})

test('the title of a review is one line with no backticks, and a title that is empty or not a text does not count', async ($, on) => {
  const { cards, start, run, setRows } = setup($, on, { answers: [OPEN, OPEN, OPEN] })
  const cases = [
    { short_summary: ' `total()` skips\n the discount ', heading: '● important  total() skips the discount' },
    { short_summary: '  ', heading: `● important  ${T1}` },
    { short_summary: 42, heading: `● important  ${T1}` },
  ]

  await start()

  for (const { short_summary, heading } of cases) {
    setRows(review([{ ...F1, short_summary }]))
    await run()
    expect((await cards()).at(-1)?.[0]).toBe(heading)
  }
})

test('with no title from the review, the first sentence is the title, and the fix has a heading of its own', async ($, on) => {
  const long = `The total is wrong ${'for each cart with many small items '.repeat(5).trim()}. It starts at 1.`
  const cases = [
    { summary: 'The total is wrong. `sum` starts at 1. Fix: start it at 0.', shown: ['The total is wrong', '`sum` starts at 1.', 'Fix', 'Start it at 0.'] },
    { summary: 'The total is wrong. **Fix:** `sum` starts at 0.', shown: ['The total is wrong', 'Fix', '`sum` starts at 0.'] },
    { summary: '`a.b. C` in `x.ts` fails, e.g. On Mondays! It stops?', shown: ['a.b. C in x.ts fails, e.g. On Mondays!', 'It stops?'] },
    { summary: 'The total starts at 1', shown: ['The total starts at 1'] },
    { summary: long, shown: [long] },
    { summary: 'Two lines\nin one sentence. And more.', shown: ['Two lines\nin one sentence. And more.'] },
    { summary: 'Fix: start the sum at 0.', shown: ['Fix: start the sum at 0'] },
  ]
  const { cards, start, run, setRows } = setup($, on, { answers: cases.map(() => OPEN) })

  await start()

  for (const { summary, shown } of cases) {
    setRows(review([{ file: 'a.ts', summary }]))
    await run()

    // The file is below the title, or first when there is no title.
    expect((await cards()).at(-1)?.filter(line => line !== 'a.ts'), summary).toEqual(shown)
  }
})

test('each severity has its color', async ($, on) => {
  const { rowIds, mountRow, start, run, setRows } = setup($, on, { answers: [OPEN, OPEN, OPEN] })
  const colors: unknown[] = []

  await start()

  for (const finding of [F1, F3, F2]) {
    setRows(review([finding]))
    await run()

    const ui = await mountRow(rowIds.at(-1) ?? '')
    const marks = await ui.findAll({ type: 'Text', text: /^● \S+$/ })

    colors.push(marks.map(mark => mark.props.color).find(color => color !== undefined))
    await ui.unmount()
  }

  expect(colors).toEqual(['error', 'warning', 'inactive'])
})

test('all the cards have one width: the width of the terminal, but 100 columns at most', async ($, on) => {
  const { rowIds, mountRow, start, run, setRows } = setup($, on, { answers: [OPEN, OPEN] })
  const widths: unknown[] = []

  await start()

  for (const finding of [F1, F3]) {
    setRows(review([finding]))
    await run()

    for (const columns of [80, 200, undefined]) {
      const ui = await mountRow(rowIds.at(-1) ?? '', columns)

      widths.push((await ui.find({ type: 'Box' }))?.props.width)
      await ui.unmount()
    }
  }

  expect(widths).toEqual([80, 100, '100%', 80, 100, '100%'])
})

test('after a choice, the card folds to one line with the choice', async ($, on) => {
  const answers = ['Skip', 'Save for later', 'Save to comment']
  const { cards, start, run } = setup($, on, { rows: review([TITLED, F2, F3]), answers })

  await start()
  await run()
  expect(await cards()).toEqual([
    ['1 of 3 · skipped · One-item carts lose the discount'],
    [`2 of 3 · saved for later · ${T2}`],
    [`3 of 3 · saved to comment · ${T3}`],
  ])
})

test('after Explain more or a typed question, the issue gets a new card below the answer of Claude', async ($, on) => {
  const { cards, start, run, endTurn } = setup($, on, { rows: review([F1, F2]), answers: ['Explain more', 'why?', OPEN] })
  const explained = [`1 of 2 · explained below · ${T1}`]
  const answered = [`1 of 2 · answered below · ${T1}`]

  await start()
  await run()
  expect(await cards()).toEqual([explained])

  await endTurn()
  expect(await cards()).toEqual([explained, answered])

  await endTurn()
  expect(await cards()).toEqual([
    explained,
    answered,
    [`● important  ${T1}`, '  src/cart.js:42', 'How it fails', F1.failure_scenario],
  ])
})

test('Esc or an empty answer folds the card of the issue where the walk stopped', async ($, on) => {
  const { cards, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers: ['Skip', null, '  '] })

  await start()
  await run()
  await run()
  expect(await cards()).toEqual([
    [`1 of 3 · skipped · ${T1}`],
    [`2 of 3 · stopped here · ${T2}`],
    [`1 of 3 · stopped here · ${T1}`],
  ])
})

test('a question that Claude did not get keeps the card of the issue', async ($, on) => {
  const { asked, cards, start, run } = setup($, on, {
    rows: review([F1, F2]),
    answers: ['Explain more', OPEN],
    isPromptDropped: true,
  })

  await start()
  await run()
  expect(asked.map(({ question }) => question)).toEqual([ASK, ASK])
  expect(await cards()).toEqual([[`● important  ${T1}`, '  src/cart.js:42', 'How it fails', F1.failure_scenario]])
})

test('each card has a row of its own, also after the mod loads again', async ($, on) => {
  const { rowIds, clock, start, run } = setup($, on, { rows: review([F1, F2]), answers: ['Skip', 'Skip', 'Skip', 'Skip'] })

  await start()

  const loadedAt = clock.now()

  await run()
  await clock.advance(1000)
  await run()
  expect(new Set(rowIds).size).toBe(4)

  // A new load counts from the start again, and a row id that stands draws in its old place: the time keeps them apart.
  expect(rowIds[0]).toContain(String(loadedAt))
  expect(rowIds[2]).toContain(String(loadedAt + 1000))
})

test('a /issue-by-issue that comes while the old walk places its card gets the only dialog', async ($, on) => {
  const { asked, cards, start, run } = setup($, on, {
    rows: review([F1, F2]),
    answers: [OPEN],
    duringFirstRow: () => $.command.run({ command: 'issue-by-issue', args: '', ...TYPED }),
  })

  await start()
  await run()
  expect(asked).toHaveLength(1)
  expect((await cards()).map(([first]) => first)).toEqual([`1 of 2 · stopped here · ${T1}`, `● important  ${T1}`])
})

test('control characters in the text of a review do not hide the card', async ($, on) => {
  const finding = {
    ...F1,
    file: 'src/log\u0007.js',
    short_summary: 'The log is \u001b[31mred',
    summary: 'The log keeps \u001b[31mcolor codes\u001b[0m.\r\nA reader sees them.',
    failure_scenario: 'A bell \u0007 rings.\tAlways.',
  }
  const { cards, start, run } = setup($, on, { rows: review([finding]), answers: ['Skip', OPEN] })

  await start()
  await run()
  await run()
  expect(await cards()).toEqual([
    ['1 of 1 · skipped · The log is [31mred'],
    [
      '● important  The log is [31mred',
      '  src/log.js:42',
      'The log keeps [31mcolor codes[0m.\nA reader sees them.',
      'How it fails',
      'A bell  rings.\tAlways.',
    ],
  ])
})

test('a row that the mod did not place stays as Claude Code draws it', async ($, on) => {
  const { mountRow, start } = setup($, on)

  on('ui.render', { component: 'Placed' }, ($, e) => $.ui.resolve(e).Text({ children: 'engine' }))
  await start()

  const ui = await mountRow('a-row-of-another-mod')

  expect(linesOf(await ui.drawn())).toEqual(['engine'])
  await ui.unmount()
})

test('where Claude Code does not draw the card, the dialog shows the whole issue', async ($, on) => {
  const { asked, cards, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers: ['Skip', null], rowAnswer: 'not drawn' })

  await start()
  await run()
  expect(asked[0]).toEqual({
    question:
      'Issue 1 of 3 · important · src/cart.js:42\n' +
      'The total skips the discount when the cart has one item.\n' +
      'How it fails: 1 item + a 10% code → the full price is charged.\n\n' +
      'What do you want to do with this issue?',
    header: '1 of 3',
    options: CHOICES,
  })
  expect(await cards()).toEqual([])
})

test('where a row is refused, the dialog shows the whole issue, with no line or severity that the review did not give', async ($, on) => {
  const { asked, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers: ['Skip', 'Skip', null], rowAnswer: 'refused' })

  await start()
  await run()
  expect(asked.map(({ question }) => question.split('\n').slice(0, 3))).toEqual([
    expect.any(Array),
    ['Issue 2 of 3 · nit · src/util.js', F2.summary, `How it fails: ${F2.failure_scenario}`],
    ['Issue 3 of 3 · pre-existing · src/api.js:7 · review outcome: fixed', F3.summary, `How it fails: ${F3.failure_scenario}`],
  ])
})

test('Skip, Save for later and Save to comment show the next issue at once', async ($, on) => {
  const answers = ['Skip', 'Save for later', 'Save to comment']
  const { asked, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers })

  await start()
  await run()
  expect(asked.map(({ header }) => header)).toEqual(['1 of 3', '2 of 3', '3 of 3'])
})

test('after the last issue, one line gives the counts', async ($, on) => {
  const answers = ['Skip', 'Save for later', 'Save to comment']
  const { lines, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers })

  await start()
  await run()
  expect(lines).toEqual(['3 issues · 1 skipped · 1 saved for later · 1 saved to comment · 0 not looked at'])
})

test('the counts line says 1 issue for a review of one', async ($, on) => {
  const { lines, start, run } = setup($, on, { rows: review([F1]), answers: ['Skip'] })

  await start()
  await run()
  expect(lines).toEqual(['1 issue · 1 skipped · 0 saved for later · 0 saved to comment · 0 not looked at'])
})

test('Esc stops the walk, and the issues from there count as not looked at', async ($, on) => {
  const { asked, lines, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers: ['Skip', null, 'Skip'] })

  await start()
  await run()
  expect(asked).toHaveLength(2)
  expect(lines).toEqual(['3 issues · 1 skipped · 0 saved for later · 0 saved to comment · 2 not looked at'])
})

test('an empty answer stops the walk as Esc does, and records no choice', async ($, on) => {
  const { asked, lines, prompts, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers: ['Skip', '  ', 'Skip'] })

  await start()
  await run()
  expect(asked).toHaveLength(2)
  expect(lines).toEqual(['3 issues · 1 skipped · 0 saved for later · 0 saved to comment · 2 not looked at'])
  expect(prompts).toEqual([])
})

test('when nothing is saved, the end is the counts line alone', async ($, on) => {
  const { lines, prompts, appended, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers: ['Skip', 'Skip', 'Skip'] })

  await start()
  await run()
  expect(lines).toEqual(['3 issues · 3 skipped · 0 saved for later · 0 saved to comment · 0 not looked at'])
  expect(prompts).toEqual([])
  expect(appended()).toEqual([])
})

const CLOSING =
  "Don't change any file, and don't ask me what to do with the issue: the issue-by-issue dialog asks me after your answer."

test('Explain more asks Claude about that issue, and the same issue comes back after the turn', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, prompts, start, run, endTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()
  expect(prompts).toHaveLength(1)
  expect(prompts[0]).toStartWith('Explain issue 1 of 2 of the last code review in more detail.')
  expect(prompts[0]).toContain('Issue 1 of 2 · important · src/cart.js:42')
  expect(prompts[0]).toContain(F1.summary)
  expect(prompts[0]).toContain(F1.failure_scenario)
  expect(asked).toHaveLength(1)

  await endTurn()
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
})

test('a typed answer goes to Claude as a question about the issue', async ($, on) => {
  const answers = ['is this a real bug?', 'Skip', 'Skip']
  const { asked, prompts, start, run, endTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()
  expect(prompts).toHaveLength(1)
  expect(prompts[0]).toStartWith('About issue 1 of 2 of the last code review: is this a real bug?')
  expect(prompts[0]).toContain('Issue 1 of 2 · important · src/cart.js:42')

  await endTurn()
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
})

test('a typed word that each object has is a question, not a choice', async ($, on) => {
  const { prompts, start, run } = setup($, on, { rows: review([F1]), answers: ['toString'] })

  await start()
  await run()
  expect(prompts[0]).toStartWith('About issue 1 of 1 of the last code review: toString')
})

test('the prompts tell Claude to change no file and to leave the choice to the dialog', async ($, on) => {
  const answers = ['Explain more', 'why?', 'Skip', 'Skip']
  const { prompts, start, run, endTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()
  await endTurn()
  expect(prompts).toHaveLength(2)

  for (const prompt of prompts) {
    expect(prompt).toEndWith(`\n\n${CLOSING}`)
  }
})

test('an interrupted answer brings the same issue back', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, start, run, endTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()
  await endTurn({ isAborted: true })
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
})

test("the end of a subagent's turn does not bring the dialog back", async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, start, run, endTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()
  await endTurn({ agentId: 'a1' })
  expect(asked).toHaveLength(1)

  await endTurn()
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
})

test('a turn that ran already when the person asked does not bring the dialog back at its end', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, prompts, start, run, startTurn, completeTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await startTurn('before', 'Check the cart')
  await run()
  await completeTurn('before')
  expect(asked).toHaveLength(1)

  await startTurn('mine', prompts[0] ?? '')
  await completeTurn('mine')
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
})

test('the message of a background agent does not bring the dialog back, before or during the answer', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, prompts, start, run, startTurn, completeTurn } = setup($, on, { rows: review([F1, F2]), answers })
  const { text } = ended('done')

  await start()
  await run()
  await startTurn('agent 1', text)
  await completeTurn('agent 1')
  await startTurn('mine', prompts[0] ?? '')
  await startTurn('agent 2', text)
  await completeTurn('agent 2')
  expect(asked).toHaveLength(1)

  await completeTurn('mine')
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
})

test('the dialog comes back also when another plugin changed the words of the question', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, start, run, endTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()
  await endTurn({ text: 'Tell me more about the first issue.' })
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
})

test('a refused prompt brings the same issue back at once', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, lines, prompts, start, run } = setup($, on, { rows: review([F1, F2]), answers, isPromptDropped: true })

  await start()
  await run()
  expect(prompts).toHaveLength(1)
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
  expect(lines[0]).toBe('Claude did not get the question. Choose again.')
})

test('a prompt that gives an error brings the same issue back at once', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, lines, start, run } = setup($, on, { rows: review([F1, F2]), answers, isPromptFailed: true })

  await start()
  await run()
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
  expect(lines[0]).toBe('Claude did not get the question. Choose again.')
})

test('each prompt goes to Claude as the words of the person', async ($, on) => {
  const answers = ['Explain more', 'why?', 'Save to comment']
  const { origins, start, run, endTurn } = setup($, on, { rows: review([F1]), answers })

  await start()
  await run()
  await endTurn()
  await endTurn()
  expect(origins).toHaveLength(3)

  for (const origin of origins) {
    expect(origin).toMatchObject({ kind: 'plugin', name: 'issue-by-issue', asUser: true })
  }
})

test('a new /issue-by-issue while Claude answers starts again, and the old walk stays closed', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, lines, start, run, endTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()
  await run()
  await endTurn()
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
  expect(lines).toEqual(['2 issues · 2 skipped · 0 saved for later · 0 saved to comment · 0 not looked at'])
})

test('a new /issue-by-issue says that the choices of the open walk are not kept', async ($, on) => {
  const answers: Options['answers'] = ['Skip', 'Explain more', OPEN]
  const { lines, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers })

  await start()
  await run()
  await run()
  expect(lines).toEqual(['The previous /issue-by-issue stopped at 2 of 3. Its 1 choice was not kept.'])
})

test('two choices that are not kept are choices, and a walk that ended loses none', async ($, on) => {
  const answers: Options['answers'] = ['Skip', 'Save for later', 'Explain more', 'Skip', 'Skip', 'Skip', OPEN]
  const { lines, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers })

  await start()
  await run()
  await run()
  await run()
  expect(lines).toEqual([
    'The previous /issue-by-issue stopped at 3 of 3. Its 2 choices were not kept.',
    '3 issues · 3 skipped · 0 saved for later · 0 saved to comment · 0 not looked at',
  ])
})

const ITEM_1 = `1. src/cart.js:42 · ${F1.summary}\n   How it fails: ${F1.failure_scenario}`
const ITEM_2 = `2. src/util.js · ${F2.summary}\n   How it fails: ${F2.failure_scenario}`
const ITEM_3 = `3. src/api.js:7 · ${F3.summary}\n   How it fails: ${F3.failure_scenario}`

// The rows that the mod appended to the session: their type, and their text.
const rowsOf = (appended: () => readonly { message: { type: string; content: readonly unknown[] } }[]) =>
  appended().map(({ message }) => ({
    type: message.type,
    text: message.content.map(block => (block as { text?: string }).text ?? '').join(''),
  }))

test('issues saved to comment go to Claude in one prompt, with the rule to post only after a yes', async ($, on) => {
  const answers = ['Save to comment', 'Skip', 'Save to comment']
  const { prompts, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers })

  await start()
  await run()
  expect(prompts).toHaveLength(1)

  const [prompt = ''] = prompts

  expect(prompt).toStartWith('I went through the issues of the last code review with /issue-by-issue.')
  expect(prompt).toContain(`Issues I saved to comment:\n${ITEM_1}\n${ITEM_3}`)

  for (const words of ['only after I say yes', 'inline comments', 'in one review', 'give me the texts to paste']) {
    expect(prompt, words).toContain(words)
  }

  expect(prompt).not.toContain(F2.summary)
  expect(prompt).not.toContain('saved for later')
})

test('with comments, the issues saved for later go in the same prompt', async ($, on) => {
  const { prompts, appended, start, run } = setup($, on, { rows: review([F1, F2]), answers: ['Save to comment', 'Save for later'] })

  await start()
  await run()
  expect(prompts).toHaveLength(1)
  expect(prompts[0]).toEndWith(`Issues I saved for later (no action now):\n${ITEM_2}`)
  expect(appended()).toEqual([])
})

test('issues saved for later with no comments show as a short list, and go to Claude as a row, with no turn', async ($, on) => {
  const { lines, prompts, appended, start, run } = setup($, on, { rows: review([F1, F2]), answers: ['Save for later', 'Skip'] })

  await start()
  await run()
  expect(prompts).toEqual([])
  expect(lines.slice(1)).toEqual(['Saved for later:', `1. src/cart.js:42 · ${T1}`])
  expect(rowsOf(appended)).toEqual([
    {
      type: 'user',
      text: `The user saved these issues of the last code review for later, with /issue-by-issue. Do nothing with them now:\n${ITEM_1}`,
    },
  ])
})

test('the list for later has no control characters', async ($, on) => {
  const colored = { ...F1, summary: 'The \u001b[31mtotal\u001b[0m skips the discount.' }
  const { lines, start, run } = setup($, on, { rows: review([colored]), answers: ['Save for later'] })

  await start()
  await run()
  expect(lines[2]).toBe('1. src/cart.js:42 · The [31mtotal[0m skips the discount')
})

test('an issue with no title shows in the list with the start of its problem', async ($, on) => {
  const long = { ...F1, summary: `${'The total skips the discount and '.repeat(10)}more.\nSecond line.` }
  const { lines, start, run } = setup($, on, { rows: review([long]), answers: ['Save for later'] })

  await start()
  await run()
  expect(lines[2]).toBe(`1. src/cart.js:42 · ${long.summary.slice(0, 139)}…`)
})

test('the lists keep the numbers and the order of the review', async ($, on) => {
  const answers = ['Save for later', 'Save to comment', 'Save for later']
  const { prompts, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers })

  await start()
  await run()
  expect(prompts[0]).toContain(`Issues I saved to comment:\n${ITEM_2}\n`)
  expect(prompts[0]).toEndWith(`Issues I saved for later (no action now):\n${ITEM_1}\n${ITEM_3}`)
})

test('after Esc, the end still gives the comments of the issues before it', async ($, on) => {
  const { prompts, start, run } = setup($, on, { rows: review([F1, F2]), answers: ['Save to comment', null] })

  await start()
  await run()
  expect(prompts).toHaveLength(1)
  expect(prompts[0]).toContain(`Issues I saved to comment:\n${ITEM_1}\n`)
  expect(prompts[0]).not.toContain(F2.summary)
})

test('when the end prompt does not enter, the person sees the choices, and Claude can read them later', async ($, on) => {
  const answers = ['Save to comment', 'Save for later']
  const { lines, prompts, appended, start, run } = setup($, on, { rows: review([F1, F2]), answers, isPromptDropped: true })

  await start()
  await run()
  expect(prompts).toHaveLength(1)
  expect(lines.slice(1)).toEqual([
    'Claude did not get the prompt for the comments. To continue, ask Claude to write them.',
    'Saved to comment:',
    `1. src/cart.js:42 · ${T1}`,
    'Saved for later:',
    `2. src/util.js · ${T2}`,
  ])

  const [row, ...others] = rowsOf(appended)

  expect(others).toEqual([])
  expect(row?.type).toBe('user')
  expect(row?.text).toStartWith('The user went through the issues of the last code review with /issue-by-issue. Do nothing with them now.')
  expect(row?.text).toContain(`Issues the user saved to comment:\n${ITEM_1}`)
  expect(row?.text).toContain('only after I say yes')
  expect(row?.text).toEndWith(`Issues the user saved for later:\n${ITEM_2}`)
})

test('a /issue-by-issue typed while Claude answers closes the old walk before its dialog opens again', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Save to comment']
  const { asked, lines, prompts, clock, start, run, startTurn } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()

  await startTurn('t', prompts[0] ?? '')

  // The engine runs a command that the person typed during a turn only after the turn ends.
  await $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't', reason: 'answer' })
  await $.command.run({ command: 'issue-by-issue', args: '', ...TYPED })
  await clock.settle()

  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
  expect(lines).toEqual(['2 issues · 1 skipped · 0 saved for later · 1 saved to comment · 0 not looked at'])
})
