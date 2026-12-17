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

const place = ({ file, line }: Finding) => (line === undefined ? file : `${file}:${line}`)

// The block of an issue, three lines: its place in the review (i counts from 1), severity, file and line, and the
// outcome when the review applied fixes; the problem; how it fails.
export const describe = (finding: Finding, i: number, n: number) => {
  const { severity, outcome } = finding
  const first = [
    `Issue ${i} of ${n}`,
    ...(severity === undefined ? [] : [SEVERITY[severity]]),
    place(finding),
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

// An issue in a list of the end, with its number in the review.
export type Numbered = { number: number; finding: Finding }

export const listItem = ({ number, finding }: Numbered) =>
  `${number}. ${place(finding)} · ${finding.summary}\n   How it fails: ${finding.failureScenario}`

const list = (items: readonly Numbered[]) => items.map(listItem).join('\n')

const COMMENT_RULES =
  'Write a short PR review comment for each of these issues, and show me all the comments. Post them on the PR only ' +
  'after I say yes: as inline comments at the file and line of each issue, in one review. A comment whose line is ' +
  'not in the diff of the PR goes in the body of the review. If this review was not of a PR, give me the texts to ' +
  'paste instead. The PR is the one that the review was of; if that is not clear, use gh pr view for the current branch.'

// The prompt of the end, when there are issues to comment on. The issues for later go with it.
export const endPrompt = (comments: readonly Numbered[], later: readonly Numbered[]) =>
  [
    'I went through the issues of the last code review with /issue-by-issue.',
    ...(comments.length === 0 ? [] : [`Issues I saved to comment:\n${list(comments)}`, COMMENT_RULES]),
    ...(later.length === 0 ? [] : [`Issues I saved for later (no action now):\n${list(later)}`]),
  ].join('\n\n')

// The list for later as the person sees it, and as Claude reads it.
export const laterNotice = (later: readonly Numbered[]) => `Saved for later by /issue-by-issue:\n${list(later)}`

export const laterForClaude = (later: readonly Numbered[]) =>
  `The user saved these issues of the last code review for later, with /issue-by-issue. Do nothing with them now:\n${list(later)}`

// The choices as a notice, when the prompt of the end did not enter: they are not lost.
export const endNotSent = (comments: readonly Numbered[], later: readonly Numbered[]) =>
  [
    'Claude did not get the end of /issue-by-issue. Your choices:',
    ...(comments.length === 0 ? [] : [`Saved to comment:\n${list(comments)}`]),
    ...(later.length === 0 ? [] : [`Saved for later:\n${list(later)}`]),
  ].join('\n\n')
