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

// The rows of a transcript with one ReportFindings call of the main conversation for each review.
const review = (...reviews: readonly unknown[]): SessionMessage[] =>
  reviews.map((findings, i) => ({
    role: 'assistant',
    text: '',
    toolUses: [{ tool_use_id: `r${i}`, tool: 'ReportFindings', input: { findings } }],
  }))

type Rows = SessionMessage[] | { deny: string }

type Options = {
  rows?: Rows
  // What the person answers in each dialog, in order: a label, typed text, or null for Esc.
  answers?: (string | null)[]
  isPromptDropped?: boolean
}

// The engine the mod runs on. lines, commands, prompts and asked list what the mod logged, registered, submitted
// and asked in the dialog.
const setup = ($: Parameters<TestBody>[0], on: Parameters<TestBody>[1], options: Options = {}) => {
  const lines: string[] = []
  const commands: string[] = []
  const prompts: string[] = []
  const asked: { question: string; header: string; options: string[] }[] = []
  const answers = [...(options.answers ?? [])]
  let rows: Rows = options.rows ?? []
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

    return { result: { questions: e.questions, answers: { [first.question]: answer } } }
  })
  on('prompt.submit', (_, e) => {
    prompts.push(e.text)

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

  // The end of a turn of Claude: of the main conversation, or of a subagent with agentId.
  const endTurn = async ({ agentId, isAborted = false }: { agentId?: string; isAborted?: boolean } = {}) => {
    await $.turn.complete({
      answer: '',
      durationMs: 1,
      isAborted,
      turnId: 't',
      reason: isAborted ? 'aborted' : 'answer',
      ...(agentId === undefined ? {} : { agentId }),
    })
    await clock.settle()
  }

  const setRows = (next: Rows) => {
    rows = next
  }

  return { lines, commands, prompts, asked, appended: session.appended, start, run, endTurn, setRows }
}

test('a session start registers /issue-by-issue', async ($, on) => {
  const { commands, start } = setup($, on)

  await start()
  expect(commands).toEqual(['issue-by-issue'])
})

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
  const unreadable = '/issue-by-issue cannot read the last /code-review result. This version of Claude Code may report reviews in a new form.'

  await start()

  for (const input of [{ findings: 'x' }, { findings: [{ file: 'a.js' }] }, {}]) {
    setRows([{ role: 'assistant', text: '', toolUses: [{ tool_use_id: 'r', tool: 'ReportFindings', input }] }])
    expect(await run(), JSON.stringify(input)).toBe(unreadable)
  }

  expect(asked).toEqual([])
})

test('a session with nobody at the prompt does not start a walk', async ($, on) => {
  const { asked, start, run } = setup($, on, { rows: review([F1]) })

  await start(false)
  expect(await run()).toBe('/issue-by-issue needs an interactive session: it asks you about each issue in a dialog.')
  expect(asked).toEqual([])
})

test('a transcript that the session refuses to give stops with its reason', async ($, on) => {
  const { asked, start, run } = setup($, on, { rows: { deny: 'no' } })

  await start()
  expect(await run()).toBe('/issue-by-issue cannot read this session: no')
  expect(asked).toEqual([])
})
