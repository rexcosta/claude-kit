// A /code-review in the terminal runs as a background agent. At its end, a message comes into the conversation, with
// the last words of the agent: a JSON list of the issues, or one line for each issue when the review was a low one.

export type ReviewEnd = {
  // The agent. It ends again each time the person sends it a message after the review.
  id: string
  // Its last words. Absent when it failed or a person stopped it.
  result?: string
}

const ENTITIES: Record<string, string> = { '&lt;': '<', '&gt;': '>', '&amp;': '&' }

// What is in a tag of the message. Claude Code writes <, > and & as entities there.
const inTag = (message: string, name: string) =>
  new RegExp(`<${name}>([\\s\\S]*?)</${name}>`).exec(message)?.[1]?.replace(/&(?:lt|gt|amp);/g, one => ENTITIES[one] ?? one)

// The ends of reviews in the text of a row, which can have the messages of more than one agent.
export const reviewEnds = (text: string): ReviewEnd[] =>
  [...text.matchAll(/<task-notification>[\s\S]*?<\/task-notification>/g)].flatMap(([message]) => {
    const id = inTag(message, 'task-id')

    if (id === undefined || !/^Agent "\/code-review[ "]/.test(inTag(message, 'summary') ?? '')) {
      return []
    }

    return [inTag(message, 'status') === 'completed' ? { id, result: inTag(message, 'result') ?? '' } : { id }]
  })

const isIssue = (one: { file?: unknown; summary?: unknown } | null) =>
  typeof one?.file === 'string' && typeof one.summary === 'string'

// The JSON list of the issues in a text. Words, or an object, can stand around it.
const listIn = (text: string): unknown[] | undefined => {
  const starts = [...text.matchAll(/\[(?=\s*\{)/g)].map(({ index }) => index)
  const ends = [...text.matchAll(/\}\s*\]/g)].map(({ index, 0: found }) => index + found.length).reverse()

  for (const start of starts) {
    for (const end of ends.filter(one => one > start)) {
      try {
        const list = JSON.parse(text.slice(start, end))

        if (Array.isArray(list) && list.every(isIssue)) {
          return list
        }
      } catch {
        // The list ends before this "]", or it is code that a text quotes: try the next one.
      }
    }
  }

  return undefined
}

// The line of an issue: "path/to/file.ext:123 — important — the text". It can be an item of a list, with Markdown marks.
const RATED =
  /^\s*(?:[-*•]\s+|\d+[.)]\s+)?(?<place>\S.*?)\s+[—–-]+\s+[*_`[(]*(?<severity>important|pre[_-]existing|nit)[*_`\])]*\s+[—–-]+\s+(?<text>\S.*)$/i

// A line that only starts with a file and a line number: the review used other marks, or left out the severity.
const UNRATED =
  /^\s*(?:[-*•]\s+|\d+[.)]\s+)?(?<place>\**(?:`[^`]+:\d+(?:[-–:]\d+)*`|[^\s`]+?:\d+(?:[-–:]\d+)*)\**)(?:\s*[:—–-]+\s*|\s+|(?=[([]))(?<text>\S.*)$/

// The severity at the start of the text of such a line. Another word there, as "critical", stays in the text.
const SEVERITY = /^[*_`[(]*(?<severity>important|pre[_-]existing|nit)(?!-\w)[*_`\s]*[)\]:—–-]+[*_`\s]*(?<text>\S.*)$/i

type Issue = { file: string; line?: number; severity?: string; summary: string }

const issueOf = (line: string): Issue | undefined => {
  const parts = (RATED.exec(line.trimEnd()) ?? UNRATED.exec(line.trimEnd()))?.groups

  if (parts?.place === undefined || parts.text === undefined) {
    return undefined
  }

  const { place } = parts
  const { severity, text = '' } = parts.severity === undefined ? (SEVERITY.exec(parts.text)?.groups ?? parts) : parts

  const [, file = '', at] = /^(.*?)(?::(\d+)(?:[-–:]\d+)*)?$/.exec(place.replace(/[*`]/g, '')) ?? []
  // One "`" before the place and none after it: the whole line is in backticks.
  const isLineInCode = place.split('`').length === 2

  return {
    file,
    ...(at === undefined ? {} : { line: Number(at) }),
    ...(severity === undefined ? {} : { severity: severity.toLowerCase().replace('-', '_') }),
    summary: isLineInCode ? text.replace(/`$/, '') : text,
  }
}

// The issues of a low review. The lines directly below the line of an issue are a part of it. With no line in the form
// that a review must use, the text is no list: words can name a file and a line too.
const linesIn = (text: string): Issue[] => {
  const lines = text.split('\n')
  const issues: Issue[] = []
  let last: Issue | undefined

  for (const line of lines.some(one => RATED.test(one)) ? lines : []) {
    const issue = issueOf(line)

    if (issue !== undefined) {
      issues.push(issue)
      last = issue
    } else if (line.trim() === '') {
      last = undefined
    } else if (last !== undefined) {
      last.summary += `\n${line.trim()}`
    }
  }

  return issues
}

// What a review says when it found nothing.
const NOTHING = /^(?:[*_`]*\(none\)[*_`.]*|(?:\{\s*"\w+"\s*:\s*)?\[\s*\]\s*\}?)$/

// Whether a review starts or ends with that. In the middle of a text, "[]" can be code.
const isNothing = (text: string) => {
  const said = text.split('\n').map(line => line.trim()).filter(line => line !== '' && !line.startsWith('```'))

  return [said.at(0), said.at(-1)].some(line => line !== undefined && NOTHING.test(line))
}

// The issues in the last words of a review, with the names that ReportFindings uses. Undefined when there is no list.
export const issuesIn = (result: string): unknown[] | undefined => {
  const issues = listIn(result) ?? linesIn(result)

  return issues.length > 0 || isNothing(result) ? issues : undefined
}
