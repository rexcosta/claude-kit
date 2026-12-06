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

// The topic comes last: it can be a draft of many lines, and it ends where the prompt ends.
const fill = (lens: Lens, topic: string) => `Fill in the [blanks] in this prompt from my topic and our conversation. Ask me for anything still missing that a good answer needs and only I know. Choose the rest yourself. Then run the prompt.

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
