import { LENSES } from './lenses'
import type { Lens } from './lenses'

// "Pre-Mortem", "pre mortem" and "premortem" are the same name.
export const squash = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, '')

// Whether `typed` is `name` but for at most so many typos: a letter too many, one missing, a wrong one, or
// two swapped. With `isStart`, the start of the name is enough.
const isNear = (typed: string, name: string, typos: number, isStart: boolean): boolean =>
  typed === (isStart ? '' : name) ||
  (typed !== '' && typed[0] === name[0] && isNear(typed.slice(1), name.slice(1), typos, isStart)) ||
  (typos > 0 &&
    (isNear(typed.slice(1), name, typos - 1, isStart) ||
      isNear(typed, name.slice(1), typos - 1, isStart) ||
      isNear(typed.slice(1), name.slice(1), typos - 1, isStart) ||
      (typed[0] === name[1] && typed[1] === name[0] && isNear(typed.slice(2), name.slice(2), typos - 1, isStart))))

// The lens with the nearest name; none when no name is near, or when two are as near.
const findNearest = (typed: string, lenses: readonly Lens[], isStart = false) => {
  // One typo for every 5 letters typed: a short word must be right.
  for (let typos = 0; typos <= Math.min(3, typed.length / 5); typos++) {
    const near = lenses.filter(lens => isNear(typed, squash(lens.name), typos, isStart))

    if (near.length > 0) {
      return near.length === 1 ? near[0] : undefined
    }
  }

  return undefined
}

// Only these are read from two words: "edit for" is not "editor" with a typo.
const TWO_PART_LENSES = LENSES.filter(lens => lens.name.includes('-'))

// The lens that the arguments of /lens start with, and the topic after it.
export const match = (args: string): { lens: Lens; topic: string } | undefined => {
  const text = args.trim().replace(/^the\s+/i, '')
  const [one = ''] = /^\S+/.exec(text) ?? []
  const [two = ''] = /^\S+\s+\S+/.exec(text) ?? []
  const word = squash(one)
  const words = squash(two)
  const take = (typed: string, lens: Lens | undefined) => lens && { lens, topic: text.slice(typed.length).trim() }

  return (
    // Ahead of the short versions: "80 20" is not "80" with the topic "20".
    take(two, TWO_PART_LENSES.find(lens => squash(lens.name) === words)) ??
    take(one, LENSES.find((lens, i) => word === lens.short || word === String(i + 1))) ??
    take(one, findNearest(word, LENSES)) ??
    take(two, findNearest(words, TWO_PART_LENSES)) ??
    // "expert" or "interview". Fewer than 3 letters are more likely a wrong short version.
    take(one, word.length < 3 ? undefined : findNearest(word, LENSES, true))
  )
}
