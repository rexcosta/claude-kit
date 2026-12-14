import { expect, mock, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

// A slash command as the person types it at the prompt, in the fullscreen layout of an 80-column terminal.
const TYPED = { origin: { kind: 'composer' }, presentation: { isFullscreen: true, columns: 80 } } as const

// Each lens by its number: full name, short version, and words that only its prompt has.
const LENSES = [
  ['simplifier', 'si', 'to a 12-year-old'],
  ['gap-finder', 'gf', "Don't explain the topic to me"],
  ['80-20', '80', 'Which 20% of it gets 80% of the results?'],
  ['interviewer', 'iv', 'a world-class consultant would ask'],
  ['expert-panel', 'ep', '3 experts who disagree'],
  ['decision-matrix', 'dm', 'Score each option 1–10'],
  ['reverse-engineer', 're', 'Work backward from it'],
  ['devils-advocate', 'da', 'a smart competitor who wants me to fail'],
  ['pre-mortem', 'pm', "It's 6 months from now"],
  ['editor', 'ed', 'Cut 30% and keep my voice'],
] as const

// The engine the mod runs on. lines, commands and prompts list what the mod logged, registered and submitted.
const setup = ($: Parameters<TestBody>[0], on: Parameters<TestBody>[1], now = 0) => {
  const lines: string[] = []
  const commands: string[] = []
  const prompts: string[] = []
  mock.store(on)
  const clock = mock.clock(on, { now })

  on('ui.log', (_, e) => {
    lines.push(e.text)

    return { value: undefined }
  })
  on('command.register', (_, e) => {
    commands.push(e.name)

    return { value: { command: e.name } }
  })
  on('prompt.submit', (_, e) => {
    prompts.push(e.text)

    return { text: e.text }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))

  const start = (isInteractive = true) =>
    $.session.start({ cwd: '/projects/a', surface: isInteractive ? 'terminal' : null, isInteractive })

  // What /lens answers to `args`, once the prompt it may submit is out.
  const lens = async (args: string) => {
    const { text } = await $.command.run({ command: 'lens', args, ...TYPED })
    await clock.settle()

    return text ?? ''
  }

  return { lines, commands, prompts, clock, start, lens }
}

test('a session start registers /lens', async ($, on) => {
  const { commands, start } = setup($, on)

  await start()
  expect(commands).toEqual(['lens'])
})

test('/lens, /lens help and /lens h list the 10 subcommands in order, then the two examples', async ($, on) => {
  const { prompts, lens } = setup($, on)

  for (const args of ['', 'help', 'h', ' HELP ', '?', '--help']) {
    const rows = (await lens(args)).split('\n')
    const listed = rows.flatMap(row => {
      const [, number, name, short, when] = /^ ?(\d+)  (\S+) +(\S+) +(\S.*)$/.exec(row) ?? []

      return when === undefined ? [] : [[number, name, short]]
    })

    expect(listed, args).toEqual(LENSES.map(([name, short], i) => [String(i + 1), name, short]))
    expect(rows.filter(row => row.startsWith('/lens ')), args).toEqual([
      expect.stringMatching(/^\/lens pre-mortem  /),
      expect.stringMatching(/^\/lens pm my app launch  /),
    ])
  }

  expect(prompts).toEqual([])
})

test('the list fits an 80-column terminal, where the engine indents it by 5', async ($, on) => {
  const { lens } = setup($, on)

  for (const row of (await lens('')).split('\n')) {
    expect(row.length, row).toBeLessThanOrEqual(75)
  }
})

test('/lens with a full name, a short version or a number shows that prompt, as a paragraph of its own', async ($, on) => {
  const { prompts, lens } = setup($, on)

  for (const [i, [name, short, words]] of LENSES.entries()) {
    const shown = await lens(name)
    const paragraphs = shown.split('\n\n')

    expect(paragraphs, name).toHaveLength(2)
    expect(paragraphs[1], name).toContain(words)
    expect(await lens(short), short).toBe(shown)
    expect(await lens(String(i + 1)), String(i + 1)).toBe(shown)
  }

  expect(prompts).toEqual([])
})

test('a shown prompt names its source, and says when the mod changed the text', async ($, on) => {
  const { lens } = setup($, on)

  for (const [name] of LENSES) {
    expect((await lens(name)).split('\n\n')[0], name).toEndWith(' by Awa K. Penn')
  }

  expect(await lens('editor')).toStartWith('**The Editor**, by Awa K. Penn\n\n')
  expect(await lens('pre-mortem')).toStartWith('**The Pre-Mortem**, based on a prompt by Awa K. Penn\n\n')
})

test('/lens with a topic submits that prompt once, with the topic, and answers which lens it is', async ($, on) => {
  const { prompts, lens } = setup($, on)

  expect(await lens('pm my app launch')).toBe('The Pre-Mortem')
  expect(prompts).toHaveLength(1)
  expect(prompts[0]).toContain("It's 6 months from now and [project] failed.")
  expect(prompts[0]).toEndWith('My topic: my app launch')
})

test('the submitted prompt is the instruction, then the prompt, then the topic', async ($, on) => {
  const { prompts, lens } = setup($, on)

  await lens('pm my app launch')

  const [instruction, prompt, topic, ...more] = (prompts[0] ?? '').split('\n\n')

  expect(instruction).toStartWith('Run this prompt on my topic.')
  expect(prompt).toStartWith("Prompt: It's 6 months from now")
  expect(topic).toBe('My topic: my app launch')
  expect(more).toEqual([])
})

// The test conversations measured these four parts: change the words only with a new round of them.
test('the instruction says where the blanks come from, how to ask, to keep the order, and not to repeat', async ($, on) => {
  const { prompts, lens } = setup($, on)

  await lens('pm my app launch')

  const [instruction] = (prompts[0] ?? '').split('\n\n')

  expect(instruction).toContain('from my topic, our conversation and any file my topic points to')
  expect(instruction).toContain('in one short plain message and not in a multiple-choice dialog')
  expect(instruction).toContain('run it straight away, in the order it asks for')
  expect(instruction).toContain("Don't repeat the prompt or say how you filled it in")
})

test('a pasted topic keeps its line breaks', async ($, on) => {
  const { prompts, lens } = setup($, on)
  const draft = 'for investors:\n\nHi all,\n\n  - we grew 20%\n  - we hired Ana'

  await lens(`ed ${draft}`)
  await lens(`editor\n${draft}\n`)
  expect(prompts.map(prompt => prompt.split('My topic: ')[1])).toEqual([draft, draft])
})

test('a loosely typed name finds its lens, and leaves the topic whole', async ($, on) => {
  const { prompts, lens } = setup($, on)
  const typed: Record<(typeof LENSES)[number][0], string[]> = {
    'devils-advocate': ["devil's advocate", 'Devils Advocate:', 'devils-advocte', 'devil advocat', 'devil'],
    'expert-panel': ['expert panel', 'expert pannel', 'exprt-panel', 'expert'],
    'reverse-engineer': ['reverse engineer', 'reverse enginer', 'reverse-engineering', 'revrse'],
    'gap-finder': ['gap finder', 'gap findr', 'gapfinder', 'gap'],
    'pre-mortem': ['pre mortem', 'premortem', 'Pre-Mortem', 'the pre-mortem', 'pre-mortum', 'per mortem', 'PM'],
    interviewer: ['intreviewer', 'interviewr', 'interview'],
    simplifier: ['simplifer', 'simplify'],
    'decision-matrix': ['decision matrix', 'decison matrx', 'decision'],
    editor: ['edtior', 'editr', 'edit'],
    '80-20': ['80/20', '80 20', '8020', 'the 80/20', '#3'],
  }

  for (const [name, , words] of LENSES) {
    for (const one of typed[name]) {
      await lens(`${one} my app launch`)

      const prompt = prompts.pop()
      expect(prompt, one).toContain(words)
      expect(prompt, one).toEndWith('My topic: my app launch')
    }
  }
})

test('a topic keeps its first word when that word is not part of the name', async ($, on) => {
  const { prompts, lens } = setup($, on)

  for (const [args, words, topic] of [
    ['ed it or leave it', 'Cut 30%', 'it or leave it'],
    ['edit for investors: Hi all', 'Cut 30%', 'for investors: Hi all'],
    ['expert on pricing', '3 experts', 'on pricing'],
    ['gap in my sales plan', "Don't explain", 'in my sales plan'],
    ['re engineer my mornings', 'Work backward', 'engineer my mornings'],
    ['9 pm meetings', "It's 6 months", 'pm meetings'],
    ['80 words of Spanish', 'Which 20%', 'words of Spanish'],
    ['pre-mortum a launch', "It's 6 months", 'a launch'],
    ['expertpannel I should hire', '3 experts', 'I should hire'],
  ] as const) {
    await lens(args)

    const prompt = prompts.pop()
    expect(prompt, args).toContain(words)
    expect(prompt, args).toEndWith(`My topic: ${topic}`)
  }
})

test('a word that is near no lens, or as near to two, runs nothing and says so', async ($, on) => {
  const { prompts, lens } = setup($, on)

  // "devis" is one letter from "devil" and from "decis".
  for (const word of ['pn', 'in', 'my', 'should', 'exit', 'interval', 'revenue', 'devis', '0', '11', 'the']) {
    const answer = await lens(`${word} app launch`)

    expect(answer, word).toContain(`"${word}"`)
    expect(answer, word).toContain('/lens')
    expect(answer.split('\n'), word).toHaveLength(1)
  }

  expect(prompts).toEqual([])
})

test('a long text pasted with no lens in front is not repeated in the answer', async ($, on) => {
  const { prompts, lens } = setup($, on)
  const answer = await lens(`https://example.com/${'a'.repeat(20_000)}`)

  expect(answer).toContain('"https://example.com/aaaaaaaaaa…"')
  expect(answer.length).toBeLessThan(100)
  expect(prompts).toEqual([])
})

test('the first session of a day shows the reminder line, and the later ones do not', async ($, on) => {
  // Local times: the day is the person's own, not the UTC one.
  const { lines, clock, start } = setup($, on, new Date(2026, 6, 6, 9).getTime())

  await start()
  expect(lines).toEqual(['Want a prompt reminder? Type /lens'])

  await clock.set(new Date(2026, 6, 6, 23, 59).getTime())
  await start()
  expect(lines).toHaveLength(1)

  await clock.set(new Date(2026, 6, 7, 0, 1).getTime())
  await start()
  expect(lines).toHaveLength(2)
})

test('two sessions that start at the same moment show one line between them', async ($, on) => {
  const { lines, start } = setup($, on)

  await Promise.all([start(), start()])
  expect(lines).toHaveLength(1)
})

test('a run with nobody at the prompt shows no line, and leaves it for the next session', async ($, on) => {
  const { lines, start } = setup($, on)

  await start(false)
  expect(lines).toEqual([])

  await start()
  expect(lines).toHaveLength(1)
})
