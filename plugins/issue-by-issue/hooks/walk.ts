import type { EngineInterface } from 'claude-code'

import type { Finding } from './findings'
import { CHOICES, countsLine, header, question } from './texts'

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
}

// The one open walk. A new /issue-by-issue replaces it; a reload of the module drops it.
let current: Walk | undefined

const isPick = (answer: string): answer is Pick =>
  answer === 'Skip' || answer === 'Save for later' || answer === 'Save to comment'

// The functions that take $ are function declarations: the engine follows $ out of a hook's file only into those.

// Asks about the issue at walk.index, then about each next one, until the end or a stop. A walk that a new one
// replaced asks nothing more.
async function ask($: EngineInterface, walk: Walk): Promise<void> {
  const n = walk.findings.length

  for (let finding = walk.findings[walk.index]; finding !== undefined; finding = walk.findings[walk.index]) {
    let answer: string

    try {
      answer = await $.ui.ask(question(finding, walk.index + 1, n), {
        options: [...CHOICES],
        header: header(walk.index + 1, n),
      })
    } catch {
      // Esc, or nobody can answer.
      return finish($, walk)
    }

    if (walk !== current) {
      return
    }

    if (!isPick(answer)) {
      // An empty answer stops the walk. Explain more and typed text: Task 4.
      return finish($, walk)
    }

    walk.picks.push(answer)
    walk.index += 1
  }

  return finish($, walk)
}

export function startWalk($: EngineInterface, findings: readonly Finding[]): void {
  const walk: Walk = { findings, index: 0, picks: [], isWaiting: false }

  current = walk
  // A hook has a budget of seconds, and a dialog waits for a person: the dialog opens after the hook returns.
  $.clock.after(0, () => void ask($, walk))
}

// The end of a walk, once: the counts.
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
}
