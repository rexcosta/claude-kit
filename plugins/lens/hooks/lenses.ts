export type Lens = {
  name: string
  short: string
  title: string
  // Ends the sentence "Use it when ...". At most 46 characters, so that the list fits 80 columns.
  when: string
  // Who wrote the prompt. The README has a link to each source.
  source: string
  // Set when the text here is not the text of the source.
  isChanged?: true
  // The blanks are in [brackets].
  prompt: string
}

// The place in this list is the number of the lens. In order of use: to learn (1 to 3), to decide (4 to 6),
// to plan (7 to 9) and to write (10).
export const LENSES: readonly Lens[] = [
  {
    name: 'simplifier',
    short: 'si',
    title: 'The Simplifier',
    when: 'a concept is hard to grasp or to explain',
    source: 'Awa K. Penn',
    prompt:
      "Explain [concept] 3 ways: to a 12-year-old, to a smart outsider and to an expert. Then give me one analogy I'll still remember next month.",
  },
  {
    name: 'gap-finder',
    short: 'gf',
    title: 'The Gap Finder',
    when: 'you know a topic and want your blind spots',
    source: 'Awa K. Penn',
    prompt:
      "Here's what I know about [topic]: [notes]. Don't explain the topic to me. Tell me what I'm missing, what I've got wrong, and the one question that would teach me the most.",
  },
  {
    name: '80-20',
    short: '80',
    title: 'The 80/20',
    when: 'you want to get good at a skill fast',
    source: 'Awa K. Penn',
    isChanged: true,
    prompt:
      'I want to get good enough at [skill] to [do what] in 30 days, with [time] a day. Which 20% of it gets 80% of the results? Give me a daily plan, a way to measure progress and the mistake most beginners make.',
  },
  {
    name: 'interviewer',
    short: 'iv',
    title: 'The Interviewer',
    when: 'good advice depends on details only you know',
    source: 'Awa K. Penn',
    prompt:
      'Before you help with [task], ask me 10 questions a world-class consultant would ask. Ask them one at a time and wait for each answer. Then give me your recommendation.',
  },
  {
    name: 'expert-panel',
    short: 'ep',
    title: 'The Expert Panel',
    when: 'a question has no single right answer',
    source: 'Awa K. Penn',
    prompt:
      'Answer [question] as 3 experts who disagree: a [role], a [role] and a [role]. Let them debate. Then tell me where they agree and what I should actually do.',
  },
  {
    name: 'decision-matrix',
    short: 'dm',
    title: 'The Decision Matrix',
    when: "you can't choose between a few options",
    source: 'Awa K. Penn',
    isChanged: true,
    prompt:
      "I'm choosing between [options]. My priorities, most important first: [list]. Score each option 1–10 on every priority, weight the priorities in that order, and show the math before you name the winner. Then tell me what would have to change for the runner-up to win.",
  },
  {
    name: 'reverse-engineer',
    short: 're',
    title: 'The Reverse Engineer',
    when: 'you know the goal but not the first step',
    source: 'Awa K. Penn',
    isChanged: true,
    prompt:
      "Here's where I am now: [starting point]. My goal is [goal]. Work backward from it. What has to be true one step before? And the step before that? Keep going until you reach something I can do today.",
  },
  {
    name: 'devils-advocate',
    short: 'da',
    title: "The Devil's Advocate",
    when: 'you have a plan and want its weak spots',
    source: 'Awa K. Penn',
    prompt:
      "Here's my plan: [paste]. Argue against it like a smart competitor who wants me to fail. Give me the 3 weakest assumptions, how each one breaks, and the early warning sign for each.",
  },
  {
    name: 'pre-mortem',
    short: 'pm',
    title: 'The Pre-Mortem',
    when: "you want to spot a project's risks early",
    source: 'Awa K. Penn',
    isChanged: true,
    prompt:
      "It's 6 months from now and [project] failed. Here's what I know today: [what it is, goal, team, deadline]. Write the post-mortem: the 5 most likely causes, ranked by probability, and one cheap fix for each that I can start this week.",
  },
  {
    name: 'editor',
    short: 'ed',
    title: 'The Editor',
    when: 'a draft is too long for its readers',
    source: 'Awa K. Penn',
    prompt:
      'Rewrite this for [audience]: [draft]. Cut 30% and keep my voice. Then list every change you made and why, so I learn from it instead of just copying it.',
  },
]
