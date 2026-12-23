import type { EngineInterface } from 'claude-code'

import { foldCard, showCard } from './card'
import type { Finding } from './findings'
import {
  ANSWERED,
  ASK,
  askPrompt,
  CHOICES,
  countsLine,
  endNotSent,
  endPrompt,
  EXPLAINED,
  explainPrompt,
  header,
  laterForClaude,
  laterNotice,
  NOT_SENT,
  PICKED,
  question,
  STOPPED,
} from './texts'
import type { Numbered } from './texts'

// The choices that the walk records. Explain more and typed text ask Claude, and record nothing.
type Pick = 'Skip' | 'Save for later' | 'Save to comment'

export type Walk = {
  findings: readonly Finding[]
  // The issue that the dialog asks about, from 0.
  index: number
  // One choice for each issue before index, in the order of the review.
  picks: Pick[]
  // True while Claude answers about the issue at index.
  isWaiting: boolean
  // The row of the open card, the one of the issue at index.
  card?: string
}

// The one open walk. A new /issue-by-issue replaces it; a reload of the module drops it.
let current: Walk | undefined

const isPick = (answer: string): answer is Pick =>
  answer === 'Skip' || answer === 'Save for later' || answer === 'Save to comment'

// The functions that take $ are function declarations: the engine follows $ out of a hook's file only into those.

// Shows the card of the issue at walk.index and asks about it. Resolves to the answer, or undefined when the walk stops
// there: Esc, nobody can answer, an answer that the person did not type (as when the dialog resolved while nobody was
// there), or a new walk that replaced this one.
async function answerTo($: EngineInterface, walk: Walk, finding: Finding): Promise<string | undefined> {
  const i = walk.index + 1
  const n = walk.findings.length

  // A command typed during Claude's answer runs after the turn ends: when it replaced this walk while the dialog
  // waited to open, the dialog stays closed.
  if (walk !== current) {
    return undefined
  }

  // The card is there already when Claude did not get a question about the issue.
  walk.card ??= await showCard($, finding, i, n)

  // The new walk can also come while the engine places the card.
  if (walk !== current) {
    return undefined
  }

  try {
    const answer = await $.ui.ask(walk.card === undefined ? question(finding, i, n) : ASK, {
      options: [...CHOICES],
      header: header(i, n),
    })

    return walk !== current || answer.trim() === '' ? undefined : answer
  } catch {
    return undefined
  }
}

// Asks about the issue at walk.index, then about each next one, until the end or a stop. A walk that a new one
// replaced asks nothing more.
async function ask($: EngineInterface, walk: Walk): Promise<void> {
  const n = walk.findings.length

  for (let finding = walk.findings[walk.index]; finding !== undefined; finding = walk.findings[walk.index]) {
    const answer = await answerTo($, walk, finding)
    const { card } = walk

    if (answer === undefined) {
      foldCard($, card, STOPPED)

      return finish($, walk)
    }

    // The next dialog gets a card of its own: of the next issue, or of this one again, below the answer of Claude.
    walk.card = undefined

    if (isPick(answer)) {
      foldCard($, card, PICKED[answer])
      walk.picks.push(answer)
      walk.index += 1
      continue
    }

    const isExplain = answer === 'Explain more'
    const i = walk.index + 1

    // Wait for the end of Claude's turn: resume() asks again about this issue then.
    walk.isWaiting = true

    const isSent = await send(
      $,
      isExplain ? explainPrompt(finding, i, n) : askPrompt(finding, i, n, answer),
      isExplain ? 'Picked "Explain more" in /issue-by-issue' : 'Typed a question in /issue-by-issue',
    )

    if (isSent) {
      foldCard($, card, isExplain ? EXPLAINED : ANSWERED)

      return
    }

    // No turn comes for a prompt that did not enter: ask again about this issue now, under the same card.
    walk.card = card
    walk.isWaiting = false

    if (walk === current) {
      $.ui.log(NOT_SENT)
    }
  }

  return finish($, walk)
}

// Sends a question about an issue as the person's own prompt. False when it did not enter.
async function send($: EngineInterface, text: string, consent: string): Promise<boolean> {
  try {
    const result = await $.prompt.submit({ text, asUser: true, consent })

    return result.drop === undefined
  } catch {
    return false
  }
}

// The end of a turn of the main conversation: when the open walk waits for Claude, the same issue comes back.
export function resume($: EngineInterface): void {
  const walk = current

  if (walk === undefined || !walk.isWaiting) {
    return
  }

  walk.isWaiting = false
  $.clock.after(0, () => void ask($, walk))
}

export function startWalk($: EngineInterface, findings: readonly Finding[]): void {
  const walk: Walk = { findings, index: 0, picks: [], isWaiting: false }

  current = walk
  // A hook has a budget of seconds, and a dialog waits for a person: the dialog opens after the hook returns.
  $.clock.after(0, () => void ask($, walk))
}

// Adds a text to the session: a notice that the person sees, or a row that Claude reads at its next request.
async function append($: EngineInterface, type: 'system' | 'user', text: string): Promise<void> {
  await $.session.append({ message: { type, content: [{ type: 'text', text }] } })
}

// The end of a walk, once: the counts; then the issues to comment on go to Claude with the issues for later, or the
// issues for later alone go into the session with no turn of Claude.
export async function finish($: EngineInterface, walk: Walk): Promise<void> {
  if (walk !== current) {
    return
  }

  current = undefined

  const count = (pick: Pick) => walk.picks.filter(one => one === pick).length

  $.ui.log(
    countsLine({
      total: walk.findings.length,
      skipped: count('Skip'),
      later: count('Save for later'),
      comment: count('Save to comment'),
      notLooked: walk.findings.length - walk.picks.length,
    }),
  )

  const numbered = (pick: Pick): Numbered[] =>
    walk.picks.flatMap((one, i) => {
      const finding = walk.findings[i]

      return one === pick && finding !== undefined ? [{ number: i + 1, finding }] : []
    })
  const comments = numbered('Save to comment')
  const later = numbered('Save for later')

  if (comments.length > 0 && (await send($, endPrompt(comments, later), 'Ended /issue-by-issue'))) {
    return
  }

  if (comments.length > 0) {
    await append($, 'system', endNotSent(comments, later))
  } else if (later.length > 0) {
    await append($, 'system', laterNotice(later))
  }

  if (later.length > 0) {
    await append($, 'user', laterForClaude(later))
  }
}
