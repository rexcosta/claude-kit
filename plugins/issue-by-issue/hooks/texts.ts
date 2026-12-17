// Every text that the mod shows or sends. The terminal puts "issue-by-issue: " before a line that the mod logs and
// before the text of its command, so these texts do not start with the name of the mod.

import type { Finding } from './findings'

export const NO_REVIEW = 'No /code-review result in this session. Run /code-review first, then /issue-by-issue.'

export const NO_ISSUES = 'The last /code-review found no issues.'

export const UNREADABLE =
  'Cannot read the last /code-review result. This version of Claude Code may report reviews in a new form.'

export const NOT_INTERACTIVE = 'This command needs an interactive session: it asks you about each issue in a dialog.'

export const cannotRead = (deny: string) => `Cannot read this session: ${deny}`

const issues = (n: number) => `${n} ${n === 1 ? 'issue' : 'issues'}`

export const started = (n: number) => `${issues(n)} from the last review`

// The options of the dialog, in this order. The dialog adds its own row for typed text.
export const CHOICES = ['Skip', 'Save for later', 'Save to comment', 'Explain more'] as const

export type Choice = (typeof CHOICES)[number]

const SEVERITY = { important: 'important', pre_existing: 'pre-existing', nit: 'nit' } as const

const OUTCOME = { fixed: 'fixed', skipped: 'skipped', no_change_needed: 'no change needed' } as const

// The block of an issue, three lines: its place in the review (i counts from 1), severity, file and line, and the
// outcome when the review applied fixes; the problem; how it fails.
export const describe = (finding: Finding, i: number, n: number) => {
  const { file, line, severity, outcome } = finding
  const first = [
    `Issue ${i} of ${n}`,
    ...(severity === undefined ? [] : [SEVERITY[severity]]),
    line === undefined ? file : `${file}:${line}`,
    ...(outcome === undefined ? [] : [`review outcome: ${OUTCOME[outcome]}`]),
  ].join(' · ')

  return `${first}\n${finding.summary}\nHow it fails: ${finding.failureScenario}`
}

export const question = (finding: Finding, i: number, n: number) =>
  `${describe(finding, i, n)}\n\nWhat do you want to do with this issue?`

export const header = (i: number, n: number) => `${i} of ${n}`

export type Counts = { total: number; skipped: number; later: number; comment: number; notLooked: number }

export const countsLine = ({ total, skipped, later, comment, notLooked }: Counts) =>
  [
    issues(total),
    `${skipped} skipped`,
    `${later} saved for later`,
    `${comment} saved to comment`,
    `${notLooked} not looked at`,
  ].join(' · ')

// The end of each question to Claude: the dialog, not Claude, takes the choice, and nothing changes meanwhile.
const CLOSING =
  "Don't change any file, and don't ask me what to do with the issue: the issue-by-issue dialog asks me after your answer."

// The block goes with each question: the dialog is not in the transcript, and the review can be far above.
export const explainPrompt = (finding: Finding, i: number, n: number) =>
  `Explain issue ${i} of ${n} of the last code review in more detail.\n\n${describe(finding, i, n)}\n\n${CLOSING}`

export const askPrompt = (finding: Finding, i: number, n: number, typed: string) =>
  `About issue ${i} of ${n} of the last code review: ${typed}\n\n${describe(finding, i, n)}\n\n${CLOSING}`

export const NOT_SENT = 'Claude did not get the question. Choose again.'
