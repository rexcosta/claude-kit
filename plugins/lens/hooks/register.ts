import type { EngineInterface, Register } from 'claude-code'

import { LENSES } from './lenses'
import type { Lens } from './lenses'
import { match, squash } from './match'

const row = (number: string, name: string, short: string, when: string) =>
  `${number.padStart(2)}  ${name.padEnd(16)}  ${short.padEnd(5)}  ${when}`

// The engine puts "lens: " before the first line, so a code block cannot come first.
const LIST = `${LENSES.length} thinking prompts

\`\`\`text
${row('#', 'Subcommand', 'Short', 'Use it when')}
${LENSES.map((lens, i) => row(String(i + 1), lens.name, lens.short, lens.when)).join('\n')}
\`\`\`

Examples:

\`\`\`text
/lens pre-mortem        shows the prompt in full, to copy
/lens pm my app launch  runs it on your topic
\`\`\``

// The topic comes last: it can be a draft of many lines, and it ends where the prompt ends. Each sentence before
// it answers what Claude did without it, in test conversations at the terminal: it asked in a multiple-choice
// dialog, whose options are guesses; it named the result before the steps of the prompt; and it began most answers
// with the prompt again, or with how it had filled the blanks.
const fill = (lens: Lens, topic: string) => `Run this prompt on my topic. Fill the [blanks] from my topic, our conversation and any file my topic points to, and choose the rest yourself. If the answer would be generic without a fact that only I know, ask me for it first, in one short plain message and not in a multiple-choice dialog. Otherwise run it straight away, in the order it asks for. Don't repeat the prompt or say how you filled it in; if you assumed something that matters, say so in one line.

Prompt: ${lens.prompt}

My topic: ${topic}`

// Typed at the terminal, the prompt starts a turn that counts as the person's own. From elsewhere, such as
// `claude -p`, the engine refuses a prompt until the command has ended: it goes out right after.
const submit = ($: EngineInterface, text: string) =>
  $.prompt.submit({ text, asUser: true, consent: 'Typed /lens' }).catch(() => {
    $.clock.after(0, () => void $.prompt.submit({ text, asUser: true }))
  })

// Sessions share the store: of two that start together, only the one whose write lands shows the line.
const remind = async ($: EngineInterface) => {
  const today = new Date(await $.clock.now()).toDateString()
  const { value, version } = await $.store.get('remindedOn', { isVersioned: true })

  if (value === today) {
    return
  }

  const { isSet } = await $.store.set('remindedOn', today, { ifVersion: version })

  if (isSet) {
    $.ui.log('Want a prompt reminder? Type /lens')
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'lens',
      description: 'List the thinking prompts, show one, or run one on your topic',
      argumentHint: '[subcommand] [topic]',
    })

    if (e.isInteractive) {
      await remind($)
    }

    return next(e)
  })

  on('command.run', { command: 'lens' }, async ($, e) => {
    const [word = ''] = e.args.trim().split(/\s/, 1)

    if (['', 'h', 'help'].includes(squash(word))) {
      return { text: LIST }
    }

    const found = match(e.args)

    if (!found) {
      const shown = word.length > 30 ? `${word.slice(0, 30)}…` : word

      return { text: `No lens matches "${shown}". Type /lens to see all ${LENSES.length}.` }
    }

    const { lens, topic } = found

    if (!topic) {
      const credit = `${lens.isChanged ? 'based on a prompt by' : 'by'} ${lens.source}`

      return { text: `**${lens.title}**, ${credit}\n\n${lens.prompt}` }
    }

    await submit($, fill(lens, topic))

    return { text: lens.title }
  })
}
