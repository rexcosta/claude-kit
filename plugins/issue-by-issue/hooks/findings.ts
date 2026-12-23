import type { SessionMessage } from 'claude-code'

import { issuesIn, reviewEnds } from './review'

// One issue of a review, as /code-review reports it.
export type Finding = {
  file: string
  line?: number
  // The short title that a review can give, on one line and with no marks of code or bold: it is drawn as plain text.
  title?: string
  summary: string
  // A low review does not give it apart from the summary.
  failureScenario?: string
  severity?: 'important' | 'pre_existing' | 'nit'
  outcome?: 'fixed' | 'skipped' | 'no_change_needed'
}

export type Found =
  | { kind: 'none' }
  // The review started, and its end is not in the conversation yet.
  | { kind: 'running' }
  // The review failed, or a person stopped it.
  | { kind: 'stopped' }
  | { kind: 'unreadable' }
  | { kind: 'found'; findings: Finding[] }

const SEVERITIES = ['important', 'pre_existing', 'nit'] as const
const OUTCOMES = ['fixed', 'skipped', 'no_change_needed'] as const

const oneOf = <T extends string>(values: readonly T[], value: unknown): T | undefined => values.find(v => v === value)

const toTitle = (raw: unknown) => (typeof raw === 'string' ? raw.replace(/`|\*\*/g, '').replace(/\s+/g, ' ').trim() : '')

// A finding as the review reported it, or undefined when it has no file or no summary. A severity or an outcome that
// this version does not know is left out, not refused, and so is a title or a failure that is empty or not a text.
const toFinding = (raw: unknown): Finding | undefined => {
  if (typeof raw !== 'object' || raw === null) {
    return undefined
  }

  const { file, line, short_summary, summary, failure_scenario, severity, outcome } = raw as Record<string, unknown>

  if (typeof file !== 'string' || typeof summary !== 'string') {
    return undefined
  }

  const title = toTitle(short_summary)
  const failureScenario = typeof failure_scenario === 'string' ? failure_scenario.trim() : ''
  const knownSeverity = oneOf(SEVERITIES, severity)
  const knownOutcome = oneOf(OUTCOMES, outcome)

  return {
    file,
    summary,
    ...(typeof line === 'number' ? { line } : {}),
    ...(title === '' ? {} : { title }),
    ...(failureScenario === '' ? {} : { failureScenario }),
    ...(knownSeverity === undefined ? {} : { severity: knownSeverity }),
    ...(knownOutcome === undefined ? {} : { outcome: knownOutcome }),
  }
}

const read = (raw: unknown): Found => {
  const findings = Array.isArray(raw) ? raw.map(toFinding) : [undefined]

  return findings.every((finding): finding is Finding => finding !== undefined)
    ? { kind: 'found', findings }
    : { kind: 'unreadable' }
}

// Whether a review starts in a row: the person typed the command, or Claude started its skill.
const isStart = ({ role, text, toolUses }: SessionMessage) =>
  (role === 'user' && /^\/code-review(?:\s|$)/.test(text)) ||
  toolUses.some(({ tool, input, isError }) => tool === 'Skill' && input.skill === 'code-review' && isError !== true)

// What the rows of a conversation say of its reviews: the last one, and the agents that gave issues, by ID.
export type Reviews = { last: Found; listed: ReadonlySet<string> }

// The reviews in the transcript. A review in the terminal gives them in the message at its end;
// in other apps, Claude gives them to the ReportFindings tool. The last review counts also when it has no issues to
// show: an older review does not come back. before is what the rows said that a /compact took away.
export const reviewsIn = (rows: readonly SessionMessage[], before?: Reviews): Reviews => {
  let last: Found = before?.last ?? { kind: 'none' }
  // The agents of the reviews that ended, by ID, and whether they gave issues.
  const ends = new Map<string, boolean>()

  for (const row of rows) {
    if (isStart(row)) {
      last = { kind: 'running' }
    }

    for (const { id, result } of row.role === 'user' ? reviewEnds(row.text) : []) {
      const found: Found = result === undefined ? { kind: 'stopped' } : read(issuesIn(result))
      const hasIssues = found.kind === 'found' && found.findings.length > 0
      // The answer of an agent whose review a /compact took away, with no newer review since.
      const isOld = last === before?.last && before.listed.has(id)

      // An agent ends again after each question of the person, and its answer can quote an issue. Thus, its first issues
      // stay. An end with no issues counts only once for each agent, and it never hides a list: two reviews can run at
      // the same time.
      if (hasIssues ? ends.get(id) !== true && !isOld : !ends.has(id) && last.kind !== 'found') {
        last = found
      }

      ends.set(id, hasIssues || ends.get(id) === true)
    }

    for (const use of row.toolUses.filter(({ tool }) => tool === 'ReportFindings')) {
      last = read(use.input.findings)
    }
  }

  const listed = [...ends].filter(([, hasIssues]) => hasIssues).map(([id]) => id)

  return { last, listed: new Set([...(before?.listed ?? []), ...listed]) }
}

// A longer sentence is no title.
const MAX_TITLE = 140

// The first sentence of a text, or all of it when it has only one. A "." in code or in "e.g." does not end a sentence.
const firstSentence = (text: string) => {
  for (const { index } of text.matchAll(/[.!?](?=\s+[A-Z`"'(\d]|\s*$)/g)) {
    const sentence = text.slice(0, index + 1)
    const isInCode = sentence.split('`').length % 2 === 0

    if (!isInCode && !/\b(?:e\.g|i\.e|etc|vs)\.$/.test(sentence)) {
      return sentence
    }
  }

  return text
}

const FIX = /\s(?:\*\*)?Fix:(?:\*\*)?\s+(?=\S)/g

// The parts of a summary as the card shows them. The summary of a review in the terminal starts with the problem, in a
// short sentence, and ends with "Fix:" and the change. With no title from the review, that sentence is the title.
export const partsOf = ({ title, summary }: Finding): { title?: string; problem: string; fix?: string } => {
  const whole = summary.trim()
  const at = [...whole.matchAll(FIX)].at(-1)
  const problem = at === undefined ? whole : whole.slice(0, at.index).trim()
  const change = at === undefined ? '' : whole.slice(at.index + at[0].length)
  const fix = change === '' ? {} : { fix: change.replace(/^[a-z](?=[a-z]*\s)/, first => first.toUpperCase()) }

  if (title !== undefined) {
    return { title, problem, ...fix }
  }

  const sentence = firstSentence(problem)

  return sentence.length > MAX_TITLE || sentence.includes('\n')
    ? { problem, ...fix }
    : { title: toTitle(sentence).replace(/([^.])\.$/, '$1'), problem: problem.slice(sentence.length).trim(), ...fix }
}
