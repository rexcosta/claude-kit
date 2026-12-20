import type { Register, SessionMessage } from 'claude-code'

import { cardOf, drawCard } from './card'
import { lastFindings } from './findings'
import {
  cannotRead,
  NO_ISSUES,
  NO_REVIEW,
  NOT_INTERACTIVE,
  REVIEW_RUNNING,
  REVIEW_STOPPED,
  started,
  UNREADABLE,
} from './texts'
import { resume, startWalk } from './walk'

// Whether a person is at the prompt: only then can the dialog ask. A reload of the module runs session.start again.
let isInteractive = false

// The answer of the command when the last review has no list of issues.
const NO_LIST = { none: NO_REVIEW, running: REVIEW_RUNNING, stopped: REVIEW_STOPPED, unreadable: UNREADABLE }

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    isInteractive = e.isInteractive

    await $.command.register({
      name: 'issue-by-issue',
      description: 'Go through the issues of the last /code-review one at a time',
    })

    return next(e)
  })

  on('ui.render', { component: 'Placed' }, async ($, e, next) => {
    const card = cardOf(e.props.id)

    return card === undefined ? next(e) : drawCard($.ui.resolve(e), card, e.viewport?.columns)
  })

  // A subagent's turn can end while Claude explains: only the end of the main conversation's turn counts.
  on('turn.complete', async ($, e, next) => {
    const result = await next(e)

    if (e.agentId === undefined) {
      resume($)
    }

    return result
  })

  on('command.run', { command: 'issue-by-issue' }, async $ => {
    if (!isInteractive) {
      return { text: NOT_INTERACTIVE }
    }

    // The type has no refusal for a read of the main conversation, but a hook above the mod can refuse it.
    const rows = (await $.session.messages()) as SessionMessage[] | { deny: string }

    if (!Array.isArray(rows)) {
      return { text: cannotRead(rows.deny) }
    }

    const found = lastFindings(rows)

    if (found.kind !== 'found') {
      return { text: NO_LIST[found.kind] }
    }

    if (found.findings.length === 0) {
      return { text: NO_ISSUES }
    }

    startWalk($, found.findings)

    return { text: started(found.findings.length) }
  })
}
