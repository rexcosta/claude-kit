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

  return { lines, commands, prompts, asked, appended: session.appended, clock, start, run, endTurn, setRows }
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
  const unreadable = 'Cannot read the last /code-review result. This version of Claude Code may report reviews in a new form.'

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

test('the dialog shows one issue: its place, severity, file and line, problem, and how it fails', async ($, on) => {
  const { asked, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers: ['Skip', null] })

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
})

test('a finding with no line or severity shows neither, and an outcome of the review shows', async ($, on) => {
  const { asked, start, run } = setup($, on, { rows: review([F1, F2, F3]), answers: ['Skip', 'Skip', null] })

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

test('a refused prompt brings the same issue back at once', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Skip']
  const { asked, lines, prompts, start, run } = setup($, on, { rows: review([F1, F2]), answers, isPromptDropped: true })

  await start()
  await run()
  expect(prompts).toHaveLength(1)
  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
  expect(lines[0]).toBe('Claude did not get the question. Choose again.')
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

test('issues saved for later with no comments go into the session as a notice and as a row for Claude, with no turn', async ($, on) => {
  const { prompts, appended, start, run } = setup($, on, { rows: review([F1, F2]), answers: ['Save for later', 'Skip'] })

  await start()
  await run()
  expect(prompts).toEqual([])
  expect(rowsOf(appended)).toEqual([
    { type: 'system', text: `Saved for later by /issue-by-issue:\n${ITEM_1}` },
    {
      type: 'user',
      text: `The user saved these issues of the last code review for later, with /issue-by-issue. Do nothing with them now:\n${ITEM_1}`,
    },
  ])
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

test('when the end prompt does not enter, the choices stay in the session as a notice', async ($, on) => {
  const answers = ['Save to comment', 'Save for later']
  const { prompts, appended, start, run } = setup($, on, { rows: review([F1, F2]), answers, isPromptDropped: true })

  await start()
  await run()
  expect(prompts).toHaveLength(1)
  expect(rowsOf(appended)).toEqual([
    {
      type: 'system',
      text: `Claude did not get the end of /issue-by-issue. Your choices:\n\nSaved to comment:\n${ITEM_1}\n\nSaved for later:\n${ITEM_2}`,
    },
    {
      type: 'user',
      text: `The user saved these issues of the last code review for later, with /issue-by-issue. Do nothing with them now:\n${ITEM_2}`,
    },
  ])
})

test('a /issue-by-issue typed while Claude answers closes the old walk before its dialog opens again', async ($, on) => {
  const answers = ['Explain more', 'Skip', 'Save to comment']
  const { asked, lines, clock, start, run } = setup($, on, { rows: review([F1, F2]), answers })

  await start()
  await run()

  // The engine runs a command that the person typed during a turn only after the turn ends.
  await $.turn.complete({ answer: '', durationMs: 1, isAborted: false, turnId: 't', reason: 'answer' })
  await $.command.run({ command: 'issue-by-issue', args: '', ...TYPED })
  await clock.settle()

  expect(asked.map(({ header }) => header)).toEqual(['1 of 2', '1 of 2', '2 of 2'])
  expect(lines).toEqual(['2 issues · 1 skipped · 0 saved for later · 1 saved to comment · 0 not looked at'])
})
