---
name: writing-ste
description: Use when you write, change, or examine a text that must obey ASD-STE100 Simplified Technical English (STE). Use it when the user writes "STE", "ASD-STE100", "Simplified Technical English", or "keep ASD-STE100". Use it for the "STE check" of a file or a text. Use it to find if a word is an approved STE word. Use it to add a word to the STE word list, or to make the STE dictionary file. Use it also when the instructions of a project tell you to use STE or this skill.
allowed-tools:
  - Bash(python3 -I "${CLAUDE_SKILL_DIR}/scripts/ste_check.py" *)
---

# STE Texts

## Status of the Dictionary

!`python3 -I "${CLAUDE_SKILL_DIR}/scripts/ste_check.py" --status --data "${CLAUDE_PLUGIN_DATA}"`

Examine this status before you do the procedure:

- If the status starts with `OK`, do the procedure.
- If the status has a `NOTE` about the dictionary file, do the procedure. Then show the `NOTE` to the user.
- If the status is `[shell command execution disabled by policy]`, get the status with this command: `python3 -I "${CLAUDE_SKILL_DIR}/scripts/ste_check.py" --status --data "${CLAUDE_PLUGIN_DATA}"`
- If the status starts with `ERROR`, do these steps:
  1. If the user gave you the path of the ASD-STE100 PDF file, make the dictionary file. Use the command in the section "Data". Then get the status again.
  2. If the status starts with `ERROR` again, show the full status text to the user. Do not write or change an STE text. Stop.

## About STE

ASD-STE100 Simplified Technical English (STE) has rules and a dictionary of approved words. STE makes a text easy to read for a person who knows only some English. Each word has one meaning and one part of speech. Each sentence is short and gives one instruction or one fact.

The checker `scripts/ste_check.py` finds the errors that a script can find, for example words that are not approved and long sentences. It cannot find if a word has its approved meaning, or if a sentence tells the reader the correct information. Thus, a text with 0 errors can be incorrect STE. The checker is an aid. You must also examine the meaning of each word and the structure of each sentence.

## Which Text Must Obey STE

- The rules are for the text that the user or the project wants in STE. Your other messages to the user do not have to obey STE, unless the user or the project tells you that they must.
- Put each text that you must not change between backticks. Examples: commands, file names, code, and messages of a program. Put the words of a different person and the labels of a UI between `"` characters. The checker does not examine these texts. It also does not examine a code example that starts with a line of three backticks. It examines all the other text of a Markdown file: the titles, the paragraphs, the lists, and the tables.
- Do not put a word between backticks or `"` characters only to remove an error. Then the reader gets a word that is not STE, and the checker cannot find it.
- When you change a text into STE, keep all the information of the text. STE changes the words and the sentences. It does not remove facts, steps, values, or warnings. After the change, compare the text with the initial text.
- You can remove words that give no information, if STE has no approved words for them. An example is "don't panic".

## Procedure

1. Find the text that must obey STE. If you change a text, read all of it first.
2. If you are not sure that a word is approved, find its status. The command gives the approved meanings, the notes, and the alternatives of each word. One command can have many words: `python3 -I "${CLAUDE_SKILL_DIR}/scripts/ste_check.py" --data "${CLAUDE_PLUGIN_DATA}" --lookup WORD WORD`
3. Write the text in Markdown. Obey the rules in the section "Rules".
4. Do the STE check: `python3 -I "${CLAUDE_SKILL_DIR}/scripts/ste_check.py" --data "${CLAUDE_PLUGIN_DATA}" FILE`
5. Correct each `ERROR`. Refer to the section "How to Correct an Error". Do steps 4 and 5 again until the checker shows 0 errors. If the output has many `REVIEW` items, add `--errors` before `FILE` for these checks. Then the output shows only the errors.
6. Examine each `REVIEW` item. Refer to the section "How to Examine a `REVIEW` Item". If the last check had `--errors`, do the check one time without it first.
7. Do the checks in the section "Checks that the Checker Cannot Do".
8. If you changed the text in step 6 or step 7, do the STE check again. Make sure that it shows 0 errors. Examine the `REVIEW` items that are new.
9. Give the text to the user. If the text is in a file, the path of the file is sufficient. Then tell the user these items:
   - The words that you added to the word list of the user, with the type and the category of each word.
   - Each `REVIEW` item or sentence for which you are not sure that the text is correct.
   - The information that you removed or added.
   - If you changed a text, the titles of sections that you changed. A link to a section with a new title does not operate.

The output of the checker has one line for each file. Below it are the errors and the `REVIEW` items of that file. The number at the start of each item is the line in the file:

```text
docs/install.md: 1 error, 14 items to review
  12: ERROR Rule 1.1: "frobnicate" is not in the dictionary or the word lists.
STE check: 1 error, 14 items to review.
```

If a text has errors, the exit code of the checker is 1.

To do the STE check of a text that is not in a file, replace `FILE` with `-`. Then the checker reads the text from the input of the command. Use this for a commit message, a PR text, or a message in the chat:

```bash
python3 -I "${CLAUDE_SKILL_DIR}/scripts/ste_check.py" --data "${CLAUDE_PLUGIN_DATA}" - <<'EOF'
Add the status command to the checker.
EOF
```

## A Text that You Must Not Change

If the user wants only the errors of a text, do not change the text. Do not change the word list of the user. Do these steps:

1. Do the STE check of the text.
2. Examine each `REVIEW` item. Do the checks in the section "Checks that the Checker Cannot Do".
3. Give the user a list of the errors. For each error, give the line, the rule, and the text to write. Also tell the user the items for which you are not sure that the text is correct.
4. To make sure that your corrections are correct STE, send the full corrected text to the checker with `-`. Do not write a file.

## How to Correct an Error

| Error | Correction |
|---|---|
| A word is not approved, and the checker gives alternatives | Use an alternative that has the same meaning in your sentence. If no alternative has that meaning, write a different sentence (rule 9.1). |
| A word is not in the dictionary or the word lists | Do the three steps below this table. |
| The "-ing" form of a verb | Write the sentence with a different verb form. For example, write "After you install the app", not "After installing the app". |
| A sentence has too many words | Make two sentences, or make a vertical list. Do not remove information. |
| A paragraph has too many sentences | Make one paragraph for each subject. |

For a word that is not in the dictionary or the word lists, do these steps in sequence:

1. Find an approved word that has the same meaning. Use `--lookup` for the words that you think are possible. Most words of general English have an approved alternative.
2. Find if the word can be a technical noun or a technical verb:
   - A technical noun is the name of an item. A category of rule 1.5 must have such items.
   - A technical verb is a verb for which no approved verb gives the same instruction. A category of rule 1.12 must have such verbs.
3. If the word is a technical noun or a technical verb, add it to the word list of the user. Refer to the section "Word Lists". If it is not, write the sentence with different words.

A word that the dictionary gives as not approved can be a technical noun or a technical verb. This is correct only if the word is the name of an item or of an operation, and the alternatives do not give that meaning. An example is "load" in the general word list: the alternatives do not tell a computer to read a program into its memory. For such a word, the checker shows a `REVIEW` item in each text.

Do not add a word to a word list only to remove an error. All the projects of the user use the word list. After you add a word, the checker accepts that word in all the texts, and the error stays in them. Do not make a multi-word noun only to make the checker accept one of its words. For example, do not add "shared computer" because "shared" is an error.

## How to Examine a `REVIEW` Item

A `REVIEW` item is a word or a sentence that can be correct or incorrect. The checker cannot find which. Most `REVIEW` items are correct text. Thus, the result that you must get is 0 errors, not 0 `REVIEW` items. If the text is correct, do not change it: the `REVIEW` item stays in the output of the subsequent checks.

| Rule in the item | Instruction |
|---|---|
| 1.2 | The word has only one approved part of speech. Make sure that each line in the item uses the word as that part of speech. For example, "test" is only a noun: write "Do a test of the script", not "Test the script". |
| 1.3 | The word has only one approved meaning, or the dictionary has a note about it. Make sure that the word has this meaning in each line. If not, use the word that the item gives. |
| 1.5, 1.12 | The word is in a word list, and the dictionary also gives the word. Use it only with the meaning that it has in the word list. Use a technical noun only as a noun, and a technical verb only as a verb. |
| 5.2 | The sentence can have two instructions. Make one sentence for each instruction. One sentence is correct only if the person does the two steps at the same time. |

## Word Lists

The checker reads two word lists. Each word list gives technical nouns (TN) and technical verbs (TV) for all the projects.

- The general word list is `${CLAUDE_SKILL_DIR}/data/ste-word-list.md`. This list is a part of the plugin. Do not change it.
- The word list of the user is `${CLAUDE_PLUGIN_DATA}/ste-word-list.md`. Add the new words to this list.

The general word list has more than 400 words. Do not read all of it. To find if a word is in a word list, use `--lookup`. The output gives the type, the category, and the meaning of the word.

If the user tells you to add a word, do the steps in the section "How to Correct an Error" for that word first. If the word is not a technical noun or a technical verb, do not add it. Tell the user the cause. Give the approved word to the user.

To add words, use this command. Each row is one parameter between `"` characters. One command can have many rows:

```bash
python3 -I "${CLAUDE_SKILL_DIR}/scripts/ste_check.py" --data "${CLAUDE_PLUGIN_DATA}" --add "WORD | TYPE | CATEGORY | FORMS | INFORMATION" "WORD | TYPE | CATEGORY"
```

- `TYPE` is `TN` or `TV`.
- `CATEGORY` is the category of rule 1.5 or rule 1.12. The file `references/categories.md` gives the categories. Read it before you add a word.
- `FORMS` is optional. Write only the forms that the checker cannot make. The checker adds "s" or "es" to a technical noun. It adds "s", "es", "d", or "ed" to a technical verb.
- `INFORMATION` is optional. Write a short meaning in STE if the word can have more than one meaning. Do not put backticks in a row: the shell does the text between backticks as a command.

The checker makes the word list if it is not there. If one row is not correct, the checker shows the error and does not change the list. A `NOTE` in the output tells you how to use a word that the dictionary also gives. The command does not change a row that is in the list. To change or to remove a row, change the file.

Obey these rules for each new word:

- Use the name that most persons use for the item (rule 1.8). Do not use a name that only some persons know (rule 1.10).
- If two names are possible, use the short name that is easy to read (rule 1.9).
- Use one technical noun for one item (rule 1.11). Before you add a word, use `--lookup` for the other names that the item can have. If a word list has one of these names, use that name.

## Rules

| Rule | Instruction |
|---|---|
| 1.1 to 1.4 | Use only approved words. Use each approved word only with its approved meaning and part of speech. |
| 1.5, 1.12 | You can use the technical nouns and the technical verbs in the word lists. |
| 1.7, 1.13 | Use a technical noun only as a noun. Use a technical verb only as a verb. |
| 1.11 | Use the same technical noun for the same item. |
| 1.14 | Use US English. |
| 2.1 | A multi-word noun can have a maximum of three words. |
| 3.1 to 3.4 | Use only the verb forms that the dictionary gives. Write "changes", "changed", or "will change". Do not write "has changed" or "is changing". |
| 3.5 | Do not use the "-ing" form of a verb. |
| 3.6 | Use the active voice. Write "The script changes the file", not "The file is changed by the script". |
| 4.2 | Write all the words of a sentence. For example, write "do not", not "don't". |
| 4.3 | If a sentence has many items, use a vertical list. |
| 4.5 | When possible, put "a", "an", "the", "this", or "these" before a noun. |
| 5.1 | An instruction can have a maximum of 20 words. |
| 5.2, 5.3 | Write one instruction in each sentence. Start the instruction with the verb. |
| 5.4 | Put a condition before the instruction. Put "," after the condition. |
| 5.5 | A note gives only information. Do not put an instruction in a note. |
| 6.3 | A sentence that gives information can have a maximum of 25 words. |
| 6.5, 6.6 | A paragraph can have only one subject and a maximum of six sentences. |
| 7.1 to 7.3 | Use "WARNING" for a risk of injury to persons. Use "CAUTION" for a risk of damage to equipment or data. Put it before the instruction that it is for. Start it with a short instruction. Then give the risk. |
| 8.1 | Do not use ";". |
| 9.3 | Do not make a verb from two words, for example "find out". Use one approved verb. |
| GR-6 | Do not use "e.g.", "i.e.", or "etc.". |

## Checks that the Checker Cannot Do

Read each sentence of the text again. Examine it for these errors. The checker shows some of them as `REVIEW` items, but it cannot find most of them.

| Error | Not STE | STE |
|---|---|---|
| A word with a part of speech that is not approved (rule 1.2) | "Test the script." | "Do a test of the script." |
| A word with a meaning that is not approved (rule 1.3) | "The test continues for about 5 minutes." | "The test continues for approximately 5 minutes." |
| A technical noun as a verb, or a technical verb as a noun (rules 1.7 and 1.13) | "Email the file to the user." | "Send the file to the user in an email." |
| A verb form after "has", "have", or "had" (rules 3.2 and 3.4) | "The script has changed the file." | "The script changed the file." |
| A sentence that does not use the active voice (rule 3.6) | "The file is changed by the script." | "The script changes the file." |
| A verb of two words (rule 9.3) | "Find out the cause of the error." | "Find the cause of the error." |
| Two instructions in one sentence (rule 5.2) | "Open the file and remove the line." | "Open the file. Remove the line." |
| An instruction in a note (rule 5.5) | "NOTE: Close the file before you start the script." | "NOTE: The script cannot change a file that is open." |
| A multi-word noun of more than three words (rule 2.1) | "the user word list file" | "the file of the word list of the user" |
| A noun without "a", "an", or "the" (rule 4.5) | "Remove line from file." | "Remove the line from the file." |
| A condition after the instruction (rule 5.4) | "Stop the script if the server shows an error." | "If the server shows an error, stop the script." |
| Different technical nouns for the same item (rule 1.11) | "folder" in one sentence and "directory" in a different sentence | "folder" in all the sentences |
| A paragraph about more than one subject (rule 6.5) | | |

## Data

- `${CLAUDE_PLUGIN_DATA}/ste100-dictionary.json` contains the words of the ASD-STE100 dictionary. ASD has the copyright. Do not publish this file or parts of it.
- To make the dictionary file, use this command: `python3 -I "${CLAUDE_SKILL_DIR}/scripts/build_dictionary.py" PDF "${CLAUDE_PLUGIN_DATA}/ste100-dictionary.json"`. Replace `PDF` with the path of the ASD-STE100 PDF file.
- When ASD publishes a new issue, make the dictionary file again with the same command. Also do this when the status has a `NOTE` about the dictionary file.
- To do a test of the scripts, use this command: `python3 -m unittest discover -s "${CLAUDE_SKILL_DIR}/scripts"`
