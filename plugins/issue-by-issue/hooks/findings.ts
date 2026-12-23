import type { SessionMessage } from 'claude-code'

// One issue of a review, as /code-review reports it with its ReportFindings tool.
export type Finding = {
  file: string
  line?: number
  // The short title that a review can give, on one line and without backticks: it is drawn as plain text.
  title?: string
  summary: string
  failureScenario: string
  severity?: 'important' | 'pre_existing' | 'nit'
  outcome?: 'fixed' | 'skipped' | 'no_change_needed'
}

export type Found = { kind: 'none' } | { kind: 'unreadable' } | { kind: 'found'; findings: Finding[] }

const SEVERITIES = ['important', 'pre_existing', 'nit'] as const
const OUTCOMES = ['fixed', 'skipped', 'no_change_needed'] as const

const oneOf = <T extends string>(values: readonly T[], value: unknown): T | undefined => values.find(v => v === value)

const toTitle = (raw: unknown) => (typeof raw === 'string' ? raw.replaceAll('`', '').replace(/\s+/g, ' ').trim() : '')

// A finding as the review reported it, or undefined when it lacks a part that the card shows. A severity or an outcome
// that this version does not know is left out, not refused, and so is a title that is empty or not a text.
const toFinding = (raw: unknown): Finding | undefined => {
  if (typeof raw !== 'object' || raw === null) {
    return undefined
  }

  const { file, line, short_summary, summary, failure_scenario, severity, outcome } = raw as Record<string, unknown>

  if (typeof file !== 'string' || typeof summary !== 'string' || typeof failure_scenario !== 'string') {
    return undefined
  }

  const title = toTitle(short_summary)
  const knownSeverity = oneOf(SEVERITIES, severity)
  const knownOutcome = oneOf(OUTCOMES, outcome)

  return {
    file,
    summary,
    failureScenario: failure_scenario,
    ...(typeof line === 'number' ? { line } : {}),
    ...(title === '' ? {} : { title }),
    ...(knownSeverity === undefined ? {} : { severity: knownSeverity }),
    ...(knownOutcome === undefined ? {} : { outcome: knownOutcome }),
  }
}

// The issues of the last /code-review in the transcript: the input of its last ReportFindings call. That report
// counts also when it found nothing: an older review does not come back.
export const lastFindings = (rows: readonly SessionMessage[]): Found => {
  const report = rows
    .flatMap(row => row.toolUses)
    .filter(use => use.tool === 'ReportFindings')
    .at(-1)

  if (report === undefined) {
    return { kind: 'none' }
  }

  const { findings } = report.input

  if (!Array.isArray(findings)) {
    return { kind: 'unreadable' }
  }

  const read = findings.map(toFinding)

  return read.every((finding): finding is Finding => finding !== undefined)
    ? { kind: 'found', findings: read }
    : { kind: 'unreadable' }
}
