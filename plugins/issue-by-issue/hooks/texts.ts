// Every text that the mod shows or sends.

export const NO_REVIEW = 'No /code-review result in this session. Run /code-review first, then /issue-by-issue.'

export const NO_ISSUES = 'The last /code-review found no issues.'

export const UNREADABLE =
  '/issue-by-issue cannot read the last /code-review result. This version of Claude Code may report reviews in a new form.'

export const NOT_INTERACTIVE = '/issue-by-issue needs an interactive session: it asks you about each issue in a dialog.'

export const cannotRead = (deny: string) => `/issue-by-issue cannot read this session: ${deny}`

const issues = (n: number) => `${n} ${n === 1 ? 'issue' : 'issues'}`

export const started = (n: number) => `${issues(n)} from the last review`
