import type { Elements, EngineInterface, RenderElement } from 'claude-code'

import { partsOf } from './findings'
import type { Finding } from './findings'
import { FIX, foldedLine, HOW_IT_FAILS, severityOf, where } from './texts'

// An issue as a card in the transcript, above its dialog: the dialog draws plain text only.
export type Card = {
  finding: Finding
  // Its place in the review, from 1, and the number of issues.
  i: number
  n: number
  // What came of the dialog, once it closed. The card is one line then.
  end?: string
}

// The lines of a wider card are hard to read.
const MAX_COLUMNS = 100

const COLOR = { important: 'error', pre_existing: 'warning', nit: 'inactive' } as const

// The cards by the id of their row. A reload of the module drops them, and their rows are empty then.
const cards = new Map<string, Card>()

// How many rows this load of the module asked for.
let count = 0

// Places a card at the end of the transcript. Resolves to the id of its row, or undefined when nothing draws the row.
export async function showCard($: EngineInterface, finding: Finding, i: number, n: number): Promise<string | undefined> {
  // With an id that a row has, the card would draw in the place of that row, far above the dialog. A reload starts the
  // count again, so the id has the time too.
  const id = `issue-${await $.clock.now()}-${(count += 1)}`

  cards.set(id, { finding, i, n })

  try {
    const row = await $.ui.place({ id })

    if (row.isPlaced) {
      return id
    }
  } catch {
    // A hook above the mod refused the row.
  }

  cards.delete(id)

  return undefined
}

export function foldCard($: EngineInterface, id: string | undefined, end: string): void {
  const card = id === undefined ? undefined : cards.get(id)

  if (card !== undefined) {
    card.end = end
    $.ui.invalidate('ui.render')
  }
}

// Every plugin hears the rows of all: a row of another one has no card here.
export const cardOf = (id: string) => cards.get(id)

// The engine refuses a drawing with a control character that is not a tab or a newline, as in a color code that a review
// quotes. Then the row is empty, and the dialog under it asks about an issue that nobody sees.
const printable = (text: string) => text.replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f]/g, '')

// columns is the width of the surface, when it says so.
export const drawCard = (
  { Box, Text, Markdown }: Pick<Elements['terminal'], 'Box' | 'Text' | 'Markdown'>,
  { finding, i, n, end }: Card,
  columns?: number,
): RenderElement => {
  if (end !== undefined) {
    return (
      <Text dimColor wrap="truncate-end">
        {printable(foldedLine(finding, i, n, end))}
      </Text>
    )
  }

  const { severity, failureScenario } = finding
  const { title, problem, fix } = partsOf(finding)
  const width = columns === undefined ? '100%' : Math.min(columns, MAX_COLUMNS)
  const section = (heading: string, text: string | undefined) =>
    text !== undefined && (
      <Box flexDirection="column">
        <Text weight="bold">{heading}</Text>
        <Markdown text={printable(text)} />
      </Box>
    )

  return (
    <Box flexDirection="column" gap={1} width={width} borderStyle="round" borderColor="promptBorder" paddingX={1}>
      <Box flexDirection="column">
        {(severity !== undefined || title !== undefined) && (
          <Text weight="bold">
            {severity !== undefined && <Text color={COLOR[severity]}>{`● ${severityOf(finding)}`}</Text>}
            {severity !== undefined && title !== undefined && '  '}
            {title !== undefined && printable(title)}
          </Text>
        )}
        <Text dimColor>{printable(`${severity === undefined ? '' : '  '}${where(finding)}`)}</Text>
      </Box>
      {problem !== '' && <Markdown text={printable(problem)} />}
      {section(HOW_IT_FAILS, failureScenario)}
      {section(FIX, fix)}
    </Box>
  )
}
