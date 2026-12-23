// Every text that the mod shows or sends. The terminal puts "issue-by-issue: " before a line that the mod logs and
// before the text of its command, so these texts do not start with the name of the mod.

import { partsOf } from './findings'
import type { Finding } from './findings'

export const NO_REVIEW = 'No /code-review result in this session. Run /code-review first, then /issue-by-issue.'

export const NO_ISSUES = 'The last /code-review found no issues.'

export const REVIEW_RUNNING = 'The last /code-review has no result yet. When it ends, type /issue-by-issue again.'

export const REVIEW_STOPPED =
  'The last /code-review stopped before its end, so it has no result. Run it again, then type /issue-by-issue.'

export const UNREADABLE =
  'The last /code-review gave no list of issues that this command can read. With --fix or --comment, a review can end without it.'

export const NOT_INTERACTIVE = 'This command needs an interactive session: it asks you about each issue in a dialog.'

export const cannotRead = (deny: string) => `Cannot read this session: ${deny}`

const issues = (n: number) => `${n} ${n === 1 ? 'issue' : 'issues'}`

export const started = (n: number) => `${issues(n)} from the last review`

// The options of the dialog, in this order. The dialog adds its own row for typed text.
export const CHOICES = ['Skip', 'Save for later', 'Save to comment', 'Explain more'] as const

export type Choice = (typeof CHOICES)[number]

// The engine refuses a drawing with a control character that is not a tab or a newline, as in a color code that a review
// quotes. Then the row is empty, and the dialog under it asks about an issue that nobody sees.
export const printable = (text: string) =>
  text.replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f]/g, '')

const SEVERITY = { important: 'important', pre_existing: 'pre-existing', nit: 'nit' } as const

const OUTCOME = { fixed: 'fixed', skipped: 'skipped', no_change_needed: 'no change needed' } as const

const place = ({ file, line }: Finding) => (line === undefined ? file : `${file}:${line}`)

// The file and line, and the outcome when the review applied fixes.
export const where = (finding: Finding) =>
  finding.outcome === undefined ? place(finding) : `${place(finding)} · review outcome: ${OUTCOME[finding.outcome]}`

export const severityOf = ({ severity }: Finding) => (severity === undefined ? undefined : SEVERITY[severity])

export const HOW_IT_FAILS = 'How it fails'

export const FIX = 'Fix'

// The problem as the review wrote it, with its fix, and how it fails when the review gave that apart.
const details = ({ summary, failureScenario }: Finding, indent = '') =>
  failureScenario === undefined ? summary : `${summary}\n${indent}${HOW_IT_FAILS}: ${failureScenario}`

// The block of an issue as plain text: one line with its place in the review (i counts from 1), severity, file and line,
// and outcome; then the details.
export const describe = (finding: Finding, i: number, n: number) => {
  const severity = severityOf(finding)
  const first = [`Issue ${i} of ${n}`, ...(severity === undefined ? [] : [severity]), where(finding)].join(' · ')

  return `${first}\n${details(finding)}`
}

// The question of the dialog, under the card of the issue.
export const ASK = 'What do you want to do with this issue?'

// The question when nothing draws the card: the dialog shows the issue itself.
export const question = (finding: Finding, i: number, n: number) => `${describe(finding, i, n)}\n\n${ASK}`

export const header = (i: number, n: number) => `${i} of ${n}`

// What a folded card says of its issue: the choice, where the answer of Claude is, or that the walk stopped there.
export const PICKED = { Skip: 'skipped', 'Save for later': 'saved for later', 'Save to comment': 'saved to comment' } as const

export const EXPLAINED = 'explained below'

export const ANSWERED = 'answered below'

export const STOPPED = 'stopped here'

export const foldedLine = (finding: Finding, i: number, n: number, end: string) =>
  `${header(i, n)} · ${end} · ${partsOf(finding).title ?? place(finding)}`

// The line of a walk that a new one replaced: i is the issue that it asked about.
export const replaced = (i: number, n: number, choices: number) =>
  `The previous /issue-by-issue stopped at ${header(i, n)}. ` +
  (choices === 1 ? 'Its 1 choice was not kept.' : `Its ${choices} choices were not kept.`)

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

export const listItem = ({ number, finding }: Numbered) => `${number}. ${place(finding)} · ${details(finding, '   ')}`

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

// The issues saved for later, as Claude reads them.
export const laterForClaude = (later: readonly Numbered[]) =>
  `The user saved these issues of the last code review for later, with /issue-by-issue. Do nothing with them now:\n${list(later)}`

// The choices as Claude reads them when the prompt of the end did not enter: the person can still ask for the comments.
export const endForClaude = (comments: readonly Numbered[], later: readonly Numbered[]) =>
  [
    'The user went through the issues of the last code review with /issue-by-issue. Do nothing with them now.',
    `Issues the user saved to comment:\n${list(comments)}`,
    `When the user asks for the comments, these are their rules: "${COMMENT_RULES}"`,
    ...(later.length === 0 ? [] : [`Issues the user saved for later:\n${list(later)}`]),
  ].join('\n\n')

// The longest text of an issue in a list for the person, who saw the whole issue on its card.
const MAX_SHORT = 140

const shortItem = ({ number, finding }: Numbered) => {
  const { title, problem } = partsOf(finding)
  const [first = ''] = problem.split('\n')
  const text = title ?? (first.length > MAX_SHORT ? `${first.slice(0, MAX_SHORT - 1)}…` : first)

  return printable(`${number}. ${place(finding)} · ${text}`)
}

const shortList = (heading: string, items: readonly Numbered[]) =>
  items.length === 0 ? [] : [heading, ...items.map(shortItem)]

// The issues saved for later, as the rows that the person sees. A row is one line: it cannot draw a line break.
export const laterRows = (later: readonly Numbered[]) => shortList('Saved for later:', later)

// The choices as the person sees them when the prompt of the end did not enter: they are not lost.
export const endNotSentRows = (comments: readonly Numbered[], later: readonly Numbered[]) => [
  'Claude did not get the prompt for the comments. To continue, ask Claude to write them.',
  ...shortList('Saved to comment:', comments),
  ...shortList('Saved for later:', later),
]
