import type { Register, SessionMessage } from 'claude-code'

import { cardOf, drawCard } from './card'
import { reviewsIn } from './findings'
import type { Reviews } from './findings'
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
import { resume, startWalk, turnStarted } from './walk'

// Whether a person is at the prompt: only then can the dialog ask. A reload of the module runs session.start again.
let isInteractive = false

// The reviews of a conversation before its last /compact, which puts a summary in the place of their rows. A /clear gives
// the session another ID, and a reload of the module drops them.
let compacted: { sessionId: string; reviews: Reviews } | undefined

const before = (sessionId: string) => (compacted?.sessionId === sessionId ? compacted.reviews : undefined)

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

  // A subagent has turns too: only those of the main conversation can answer a question of the dialog.
  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {
      turnStarted(e.turnId, e.text)
    }

    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    try {
      return await next(e)
    } finally {
      if (e.agentId === undefined) {
        resume($, e.turnId)
      }
    }
  })

  on('session.compact', async ($, e, next) => {
    if (e.agentId === undefined) {
      const sessionId = await $.session.id()

      compacted = { sessionId, reviews: reviewsIn(e.messages, before(sessionId)) }
    }

    return next(e)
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

    const found = reviewsIn(rows, before(await $.session.id())).last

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
