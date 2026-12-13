import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ste_check import (BUILDER_VERSION, GENERAL_WORDS, Dictionary, ProjectWords, check_text, default_data_folder,
                       main, plural_forms, regular_verb_forms)


def approved(word, pos, forms=(), meaning="", restricted=False,
             other_meanings=(), note="", page="2-1-X1"):
    return {"word": word, "pos": pos, "forms": list(forms), "meaning": meaning,
            "restricted": restricted, "other_meanings": list(other_meanings),
            "note": note, "page": page}


def not_approved(word, pos, alternatives, note="", page="2-1-X1"):
    return {"word": word, "pos": pos, "alternatives": list(alternatives),
            "note": note, "page": page}


DATA = {
    "approved": [
        approved("a", "art"), approved("the", "art"), approved("and", "conj"),
        approved("if", "conj"), approved("in", "prep"), approved("not", "adv"),
        approved("only", "adv"), approved("it", "pron"), approved("this", "pron"),
        approved("then", "adv"),
        approved("you", "pron"), approved("can", "v"),
        approved("glim", "prep", meaning="Near a blue valve", restricted=True,
                 other_meanings=["GLOM (adv)", "GLUM (prep)"]),
        approved("zerb", "prep", meaning="Near a green box", restricted=True, page="2-1-Z9"),
        approved("plim", "n", note="Do not use this \ufffc word for the cap."),
        approved("quib", "n", meaning="A small green box", note="Refer to part 9 for this word."),
        approved("zobe", "v", ["zobes", "zobed"], note="For a red valve, use:", page="2-1-Z7"),
        approved("be", "v", ["is", "was", "are", "were"]),
        approved("close", "v", ["closes", "closed"]),
        approved("blip", "v", ["blips", "blipped"]),
        approved("do", "v", ["does", "did", "done"]),
        approved("open", "v", ["opens", "opened"]), approved("open", "adj"),
        approved("read", "v", ["reads", "read"]),
        approved("remove", "v", ["removes", "removed"]),
        approved("vosk", "v", ["vosks", "vosked"],
                 note="Use this word only for the red valve."),
        approved("activate", "v"),
        approved("come on", "v", ["comes on", "came on"]),
        approved("battery", "n"), approved("box", "n"), approved("cap", "n"),
        approved("file", "n"), approved("light", "n"), approved("valve", "n"),
    ],
    "not_approved": [
        not_approved("flarn", "v", ["ZORP (v)"]),
        not_approved("blip", "adj", ["SNIB (adj)"]),
        not_approved("trel", "adj", ["WUB (adj)"]),
        not_approved("snub", "prep", [], note="Write the sentence in a new form."),
    ],
}
DICTIONARY = Dictionary(DATA)

WORDS = """\
| Word | Type | Category | Forms | Note |
|---|---|---|---|---|
| Slack | TN | 11 | | The company that makes the Slack application |
| token | TN | 19 | | A secret that gives access to an API |
| time off | TN | 9 | | Time away from work |
| commit | TV | 2c | | Save changes in Git |
"""

FILLER = ["the", "cap", "and"]


def filler(n):
    return " ".join(FILLER[i % 3] for i in range(n))


def instruction(n):
    """An instruction of n words."""
    return "Remove " + filler(n - 1) + "."


def description(n):
    """A description of n words."""
    return "It is " + filler(n - 2) + "."


def check(text, words=""):
    return check_text(text, DICTIONARY, ProjectWords.parse(words))


def errors(findings):
    return [f for f in findings if f.level == "ERROR"]


def reviews(findings):
    return [f for f in findings if f.level == "REVIEW"]


SCRIPTS = Path(__file__).resolve().parent


def run(*argv):
    """Do main() with these parameters. Give the exit code and the output."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


class DataFolderTest(unittest.TestCase):
    def test_default_data_folder_is_the_folder_of_the_marketplace_install(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("CLAUDE_PLUGIN_DATA", None)
            self.assertEqual(default_data_folder(), Path.home() / ".claude" / "plugins"
                             / "data" / "writing-ste-claude-kit")

    def test_environment_variable_gives_the_data_folder(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": "/frob/data"}):
            self.assertEqual(default_data_folder(), Path("/frob/data"))


class StatusTest(unittest.TestCase):
    def status_of(self, content, folder="data"):
        """Do --status with a dictionary file that has this content. None: no file."""
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / folder
            data.mkdir()
            if content is not None:
                (data / "ste100-dictionary.json").write_text(content, encoding="utf-8")
            code, out = run("--status", "--data", str(data))
        return code, out, data

    def assertNotCorrect(self, code, out):
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("ERROR: The dictionary file is not correct:"), out)
        self.assertIn("build_dictionary.py", out)

    def test_correct_dictionary_gives_ok_and_the_source(self):
        code, out, data = self.status_of(json.dumps(dict(DATA, source="FROB Issue 1")))
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("OK: "), out)
        self.assertIn("FROB Issue 1", out)
        self.assertIn(str(data), out)

    def test_dictionary_from_this_version_of_the_builder_gives_no_note(self):
        _, out, _ = self.status_of(json.dumps(dict(DATA, builder=BUILDER_VERSION)))
        self.assertTrue(out.startswith("OK: "), out)
        self.assertNotIn("NOTE", out)

    def test_dictionary_from_an_older_builder_gives_ok_and_a_note_with_the_command(self):
        for data in (DATA, dict(DATA, builder=BUILDER_VERSION - 1)):
            with self.subTest(builder=data.get("builder")):
                code, out, folder = self.status_of(json.dumps(data))
                self.assertEqual(code, 0)
                self.assertTrue(out.startswith("OK: "), out)
                self.assertIn("NOTE: ", out)
                self.assertIn('python3 -I "%s" PDF "%s"' % (
                    SCRIPTS / "build_dictionary.py", folder / "ste100-dictionary.json"), out)

    def test_missing_dictionary_gives_the_link_and_the_command(self):
        code, out, data = self.status_of(None)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("ERROR: The ASD-STE100 dictionary is not installed."), out)
        self.assertIn("https://www.asd-ste100.org", out)
        self.assertIn('python3 -I "%s" PDF "%s"' % (SCRIPTS / "build_dictionary.py",
                                                  data / "ste100-dictionary.json"), out)

    def test_dictionary_that_is_not_json_is_not_correct(self):
        self.assertNotCorrect(*self.status_of("{frob")[:2])

    def test_empty_dictionary_file_is_not_correct(self):
        self.assertNotCorrect(*self.status_of("")[:2])

    def test_dictionary_with_a_different_structure_is_not_correct(self):
        for content in ('[]', '{"approved": []}',
                        '{"approved": [{"pos": "n"}], "not_approved": []}'):
            with self.subTest(content=content):
                self.assertNotCorrect(*self.status_of(content)[:2])

    def test_dictionary_without_entries_is_not_correct(self):
        self.assertNotCorrect(*self.status_of('{"approved": [], "not_approved": []}')[:2])

    def test_dictionary_with_an_empty_word_is_not_correct(self):
        content = json.dumps({"approved": [approved("", "v")],
                              "not_approved": [not_approved("flarn", "v", ["ZORP (v)"])]})
        self.assertNotCorrect(*self.status_of(content)[:2])

    @unittest.skipIf(os.geteuid() == 0, "root can read a folder without permissions")
    def test_data_folder_without_read_permission_is_not_correct(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            data.mkdir()
            data.chmod(0)
            try:
                code, out = run("--status", "--data", str(data))
            finally:
                data.chmod(0o700)
        self.assertNotCorrect(code, out)

    def test_build_command_puts_quotation_marks_around_the_paths(self):
        _, out, data = self.status_of(None, folder="my data")
        self.assertIn('"%s"' % (data / "ste100-dictionary.json"), out)

    def test_empty_data_parameter_uses_the_default_data_folder(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": tmp}):
            code, out = run("--status", "--data", "")
        self.assertEqual(code, 0)
        self.assertIn(str(Path(tmp) / "ste100-dictionary.json"), out)

    def test_check_without_the_dictionary_shows_the_error_and_exits_with_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = Path(tmp) / "text.md"
            text.write_text("Remove the cap.\n", encoding="utf-8")
            code, out = run("--data", tmp, str(text))
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("ERROR: The ASD-STE100 dictionary is not installed."), out)


class WordTest(unittest.TestCase):
    def test_not_approved_word_is_an_error_that_gives_the_alternative(self):
        [f] = check("Flarn the valve.")
        self.assertEqual((f.level, f.rule, f.line), ("ERROR", "1.1", 1))
        self.assertIn("ZORP (v)", f.message)

    def test_finding_does_not_give_the_dictionary_page(self):
        [f] = check("Flarn the valve.")
        self.assertNotIn("dictionary page", f.message)

    def test_word_that_is_not_in_the_dictionary_is_an_error(self):
        [f] = check("Frobnicate the valve.")
        self.assertEqual((f.level, f.rule), ("ERROR", "1.1"))
        self.assertIn("frobnicate", f.message)

    def test_listed_verb_forms_and_noun_plurals_are_approved(self):
        self.assertEqual(check("It removed the valves. It opens the boxes."), [])

    def test_regular_forms_of_a_verb_that_lists_no_forms_are_approved(self):
        self.assertEqual(check("It activates the valve. It activated the cap."), [])

    def test_modal_verb_has_no_regular_forms(self):
        [f] = check("It canned the valve.")
        self.assertEqual((f.level, f.rule), ("ERROR", "1.1"))
        self.assertIn('"canned"', f.message)

    def test_approved_form_with_two_words_is_approved(self):
        self.assertEqual(check("If the light comes on, remove the cap."), [])

    def test_approved_form_with_two_words_on_two_lines_is_approved(self):
        self.assertEqual(check("If the light comes\non, remove the cap."), [])

    def test_not_approved_word_with_no_alternative_gives_the_help_text(self):
        [f] = check("Remove the cap snub the valve.")
        self.assertEqual(f.rule, "1.1")
        self.assertIn("new form", f.message)

    def test_ing_form_is_an_error_for_rule_3_5(self):
        [f] = check("It is removing the cap.")
        self.assertEqual((f.level, f.rule), ("ERROR", "3.5"))

    def test_unknown_word_that_ends_in_ing_is_not_called_a_verb_form(self):
        [f] = check("It is the meaning.")
        self.assertEqual(f.rule, "1.1")

    def test_number_words_are_technical_nouns_of_category_9(self):
        self.assertEqual(check("Remove the two caps and the twenty-one boxes."), [])

    def test_same_word_is_reported_once_with_all_its_lines(self):
        [f] = check("Frobnicate the valve.\n\nFrobnicate the cap.")
        self.assertEqual(f.line, 1)
        self.assertIn("1, 3", f.message)

    def test_possessive_form_is_permitted(self):
        self.assertEqual(check("Remove the valve's cap."), [])

    def test_hyphenated_word_is_approved_when_each_part_is_approved(self):
        self.assertEqual(check("Open the read-only file."), [])

    def test_hyphenated_word_reports_the_part_that_is_not_approved(self):
        [f] = check("Open the read-frob file.")
        self.assertIn("frob", f.message)

    def test_word_with_digits_is_an_identifier_that_is_not_checked(self):
        self.assertEqual(check("Open the ASD-STE100 file."), [])

    def test_identifier_with_digits_and_no_hyphen_is_not_checked(self):
        self.assertEqual(check("Open the STE100 file and the SHA256 file.\n\n"
                               "Remove the IPv6 cap and the 2FA valve."), [])

    def test_word_after_a_number_and_a_hyphen_is_checked(self):
        [f] = check("Open the 20-frob file.")
        self.assertIn('"frob"', f.message)

    def test_word_approved_only_as_a_different_part_of_speech_needs_review(self):
        findings = check("Blip the valve.")
        self.assertEqual(errors(findings), [])
        [r] = reviews(findings)
        self.assertEqual(r.rule, "1.2")
        self.assertIn("SNIB (adj)", r.message)

    def test_word_with_a_restricted_meaning_needs_review(self):
        [r] = check("It is glim the valve.")
        self.assertEqual((r.level, r.rule), ("REVIEW", "1.3"))
        self.assertIn("Near a blue valve", r.message)

    def test_restricted_word_without_alternatives_gives_the_dictionary_page(self):
        [r] = check("It is zerb the valve.")
        self.assertIn("For other meanings, refer to dictionary page 2-1-Z9.", r.message)
        self.assertNotIn("use:", r.message)

    def test_object_character_of_the_pdf_file_is_not_in_a_finding(self):
        [r] = check("Remove the plim.")
        self.assertIn("Do not use this word for the cap.", r.message)

    def test_note_that_gives_only_information_is_not_a_review_item(self):
        self.assertEqual(check("Remove the quib."), [])

    def test_note_that_stops_at_a_colon_gives_the_dictionary_page(self):
        [r] = check("If you zobe the cap, do not remove it.")
        self.assertEqual((r.level, r.rule), ("REVIEW", "1.3"))
        self.assertIn("For a red valve, use: refer to dictionary page 2-1-Z7.", r.message)

    def test_word_with_a_help_note_needs_review(self):
        [r] = check("If you vosk the cap, do not remove it.")
        self.assertEqual(r.level, "REVIEW")
        self.assertIn("only for the red valve", r.message)


class ProjectWordsTest(unittest.TestCase):
    def test_technical_nouns_and_verbs_in_the_list_are_permitted(self):
        self.assertEqual(check("Commit the Slack file.", WORDS), [])

    def test_regular_forms_of_a_technical_verb_are_permitted(self):
        self.assertEqual(
            check("It committed the file. It commits the file.", WORDS), [])

    def test_plural_of_a_technical_noun_is_permitted(self):
        self.assertEqual(check("Remove the tokens.", WORDS), [])

    def test_technical_noun_with_more_than_one_word_is_permitted(self):
        self.assertEqual(check("Remove the time off.", WORDS), [])

    def test_technical_noun_with_two_words_on_two_lines_is_permitted(self):
        self.assertEqual(check("Remove the time\noff.", WORDS), [])

    def test_technical_verb_that_the_dictionary_does_not_approve_needs_review(self):
        words = WORDS + "| flarn | TV | 2c | | |\n"
        for text in ("Flarn the valve.", "It flarned the valve."):
            with self.subTest(text=text):
                findings = check(text, words)
                self.assertEqual(errors(findings), [])
                [r] = reviews(findings)
                self.assertEqual(r.rule, "1.12")
                self.assertIn("ZORP (v)", r.message)

    def test_review_of_a_technical_word_gives_its_information(self):
        words = WORDS + "| flarn | TV | 2c | | To move a file to a server |\n"
        [r] = reviews(check("Flarn the valve.", words))
        self.assertIn("(To move a file to a server)", r.message)

    def test_review_of_a_technical_word_without_information_has_no_empty_parentheses(self):
        [r] = reviews(check("Flarn the valve.", WORDS + "| flarn | TV | 2c | | |\n"))
        self.assertNotIn("()", r.message)

    def test_noun_of_the_general_list_that_the_dictionary_gives_as_an_adjective_has_no_finding(self):
        self.assertEqual(check("Remove the trel.", WORDS + "| trel | TN | 19 | | |\n"), [])

    def test_noun_of_the_user_that_the_dictionary_gives_as_an_adjective_needs_review_in_the_text(self):
        words = ProjectWords.parse(WORDS + "| trel | TN | 19 | | |\n", own=True)
        [r] = check_text("Remove the cap.\n\nRemove the trel.", DICTIONARY, words)
        self.assertEqual((r.level, r.rule, r.line), ("REVIEW", "1.5", 3))
        self.assertIn("only as a noun", r.message)
        self.assertIn("WUB (adj)", r.message)

    def test_word_of_the_user_without_a_dictionary_entry_has_no_finding(self):
        words = ProjectWords.parse(WORDS, own=True)
        self.assertEqual(check_text("Commit the Slack token.", DICTIONARY, words), [])

    def test_valid_list_has_no_findings(self):
        self.assertEqual(ProjectWords.parse(WORDS).validate(DICTIONARY), [])

    def test_list_has_no_finding_for_a_noun_that_the_dictionary_gives_as_an_adjective(self):
        words = WORDS + "| trel | TN | 19 | | |\n"
        self.assertEqual(ProjectWords.parse(words, own=True).validate(DICTIONARY), [])

    def test_technical_noun_that_is_an_approved_noun_is_an_error(self):
        words = WORDS + "| valve | TN | 1 | | |\n"
        [f] = ProjectWords.parse(words).validate(DICTIONARY)
        self.assertEqual((f.level, f.line), ("ERROR", 7))

    def test_category_must_exist(self):
        words = WORDS + "| Jira | TN | 23 | | |\n| sync | TV | 5 | | |\n"
        findings = ProjectWords.parse(words).validate(DICTIONARY)
        self.assertEqual([(f.level, f.line) for f in findings],
                         [("ERROR", 7), ("ERROR", 8)])

    def test_type_must_be_tn_or_tv(self):
        words = WORDS + "| Jira | XX | 19 | | |\n"
        [f] = ProjectWords.parse(words).validate(DICTIONARY)
        self.assertEqual(f.level, "ERROR")


class SentenceTest(unittest.TestCase):
    def test_instruction_can_have_20_words(self):
        self.assertEqual(check(instruction(20)), [])

    def test_instruction_with_21_words_is_an_error(self):
        [f] = check(instruction(21))
        self.assertEqual((f.rule, f.line), ("5.1", 1))
        self.assertIn("21", f.message)

    def test_description_can_have_25_words(self):
        self.assertEqual(check(description(25)), [])

    def test_description_with_26_words_is_an_error(self):
        [f] = check(description(26))
        self.assertEqual(f.rule, "6.3")
        self.assertIn("26", f.message)

    def test_instruction_after_a_condition_uses_the_instruction_limit(self):
        [f] = check("If you open the valve, remove " + filler(15) + ".")
        self.assertEqual(f.rule, "5.1")

    def test_text_in_parentheses_counts_as_one_word(self):
        text = instruction(19)[:-1] + " (it is the cap and the valve)."
        self.assertEqual(check(text), [])

    def test_code_quoted_text_and_numbers_count_as_one_word_each(self):
        text = ('Remove `frob a b c d` and "x y z w" and 2,000 '
                + filler(14) + ".")
        self.assertEqual(check(text), [])

    def test_each_item_of_a_vertical_list_is_a_sentence(self):
        text = "Do this:\n\n- " + instruction(15) + "\n- " + instruction(15) + "\n"
        self.assertEqual(check(text), [])

    def test_paragraph_can_have_six_sentences(self):
        self.assertEqual(check(" ".join(["Remove the cap."] * 6)), [])

    def test_paragraph_with_seven_sentences_is_an_error(self):
        [f] = check(" ".join(["Remove the cap."] * 7))
        self.assertEqual(f.rule, "6.6")

    def test_table_cells_are_checked(self):
        [f] = check("| Valve | Cap |\n|---|---|\n| Frobnicate the valve. | Open it. |\n")
        self.assertEqual((f.rule, f.line), ("1.1", 3))


class TwoInstructionsTest(unittest.TestCase):
    def test_instruction_with_and_before_a_second_verb_needs_review(self):
        [r] = check("Remove the cap.\n\nOpen the valve and remove the cap.")
        self.assertEqual((r.level, r.rule, r.line), ("REVIEW", "5.2", 3))
        self.assertIn('"and remove"', r.message)

    def test_instruction_with_then_before_a_second_verb_needs_review(self):
        [r] = check("Open the valve, then close it.")
        self.assertEqual((r.level, r.rule), ("REVIEW", "5.2"))
        self.assertIn('"then close"', r.message)

    def test_second_verb_after_a_condition_needs_review(self):
        [r] = check("If the light is open, remove the cap and close the valve.")
        self.assertEqual((r.level, r.rule), ("REVIEW", "5.2"))

    def test_and_between_two_nouns_has_no_finding(self):
        self.assertEqual(check("Remove the cap and the valve."), [])

    def test_and_in_the_condition_has_no_finding(self):
        self.assertEqual(check("If you open the valve and remove the cap, close the box."), [])

    def test_description_with_two_verbs_has_no_finding(self):
        self.assertEqual(check("You can open the valve and remove the cap."), [])

    def test_and_before_a_modal_verb_has_no_finding(self):
        self.assertEqual(check("Remove the cap and can the valve."), [])

    def test_and_before_the_last_word_has_no_finding(self):
        self.assertEqual(check("Remove the cap and open."), [])

    def test_text_in_parentheses_is_not_a_second_instruction(self):
        self.assertEqual(check("Remove the cap (open and close it)."), [])


class PunctuationTest(unittest.TestCase):
    def test_semicolon_is_an_error(self):
        [f] = check("Open the valve; remove the cap.")
        self.assertEqual(f.rule, "8.1")

    def test_contraction_is_an_error(self):
        [f] = check("It isn't open.")
        self.assertEqual(f.rule, "4.2")

    def test_latin_abbreviation_is_an_error(self):
        [f] = check("Remove the valve, e.g. the cap.")
        self.assertEqual(f.rule, "GR-6")


class MarkdownTest(unittest.TestCase):
    def test_code_blocks_inline_code_and_links_are_not_checked(self):
        text = ("Open `frob.py` and [the valve](https://frob.example/frob).\n\n"
                "```\nfrobnicate everything\n```\n")
        self.assertEqual(check(text), [])

    def test_code_block_that_contains_a_fence_is_not_checked(self):
        cases = {
            "longer fence": "````markdown\n```bash\nfrob\n```\nfrob\n````\n",
            "other character": "~~~\n```\nfrob\n~~~\n",
            "fence with an info string": "```\n```bash\nfrob\n```\n",
        }
        for name, fenced in cases.items():
            with self.subTest(name):
                [f] = check(fenced + "\nFrobnicate the valve.\n")
                self.assertIn('"frobnicate"', f.message)

    def test_quoted_text_is_not_checked(self):
        self.assertEqual(check('Open the "Frob Settings" valve.'), [])

    def test_quoted_text_on_two_lines_is_not_checked(self):
        self.assertEqual(check('Open the "Frob\nSettings" valve.'), [])

    def test_text_in_single_quotation_marks_is_not_checked(self):
        self.assertEqual(check("Open the 'Frob Settings' valve."), [])

    def test_word_after_a_plural_possessive_is_checked(self):
        [f] = check("Remove the valves' caps and the boxes' frob.")
        self.assertIn('"frob"', f.message)

    def test_inline_code_on_two_lines_is_not_checked(self):
        self.assertEqual(check("Open `frob\nfrob` and the valve."), [])

    def test_line_numbers_follow_the_source_after_inline_code_on_two_lines(self):
        [f] = check("Open `frob\nfrob` and\nfrobnicate.")
        self.assertEqual(f.line, 3)

    def test_comment_in_a_line_is_not_checked(self):
        self.assertEqual(check("Open the valve. <!-- frobnicate --> Remove the cap."), [])

    def test_indented_code_block_is_not_checked(self):
        self.assertEqual(check("Open the valve:\n\n    frobnicate --all\n"), [])

    def test_indented_paragraph_of_a_list_item_is_checked(self):
        [f] = check("- Open the valve.\n\n    Frobnicate the cap.\n")
        self.assertEqual((f.rule, f.line), ("1.1", 3))

    def test_table_without_a_first_pipe_has_one_sentence_in_each_cell(self):
        row = description(15)[:-1] + " | " + description(15)[:-1]
        self.assertEqual(check("Valve | Cap\n---|---\n" + row + "\n"), [])

    def test_table_without_a_first_pipe_is_checked(self):
        [f] = check("Valve | Cap\n---|---\nFrobnicate the valve. | Open it.\n")
        self.assertEqual((f.rule, f.line), ("1.1", 3))

    def test_text_after_a_line_of_hyphens_at_the_start_is_checked(self):
        [f] = check("---\n\nFrobnicate the valve.\n\n---\n\nOpen the valve.\n")
        self.assertEqual((f.rule, f.line), ("1.1", 3))

    def test_front_matter_is_not_checked(self):
        self.assertEqual(
            check("---\nname: frob\ndescription: Use when frobbing\n---\n\nOpen the valve.\n"),
            [])

    def test_heading_words_are_checked(self):
        [f] = check("# Frob\n\nOpen the valve.\n")
        self.assertEqual((f.rule, f.line), ("1.1", 1))

    def test_line_numbers_follow_the_source(self):
        [f] = check("Open the valve.\n\nOpen the\nfrob.\n")
        self.assertEqual(f.line, 4)


class MainTest(unittest.TestCase):
    def run_main(self, text, *options):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "dictionary.json").write_text(json.dumps(DATA), encoding="utf-8")
            (tmp / "words.md").write_text(WORDS, encoding="utf-8")
            (tmp / "general.md").write_text("", encoding="utf-8")
            (tmp / "text.md").write_text(text, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["--dictionary", str(tmp / "dictionary.json"),
                             "--words", str(tmp / "words.md"),
                             "--general-words", str(tmp / "general.md")]
                            + (list(options) or [str(tmp / "text.md")]))
        return code, out.getvalue()

    def run_texts(self, texts, *options):
        """Do the checker with one file for each text. Give the exit code and the output."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "dictionary.json").write_text(json.dumps(DATA), encoding="utf-8")
            (tmp / "words.md").write_text(WORDS, encoding="utf-8")
            (tmp / "general.md").write_text("", encoding="utf-8")
            paths = []
            for k, text in enumerate(texts, 1):
                paths.append(tmp / ("text%d.md" % k))
                paths[-1].write_text(text, encoding="utf-8")
            return run("--dictionary", str(tmp / "dictionary.json"), "--words", str(tmp / "words.md"),
                       "--general-words", str(tmp / "general.md"), *options, *map(str, paths))

    def test_lookup_gives_the_status_of_each_word(self):
        code, out = self.run_main("", "--lookup", "flarn", "valve", "Slack", "frob")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertIn("ZORP (v)", lines[0])
        self.assertIn("approved", lines[1])
        self.assertIn("TN", lines[2])
        self.assertIn("not in", lines[3])

    def test_lookup_finds_a_phrase_of_a_word_list_and_of_the_dictionary(self):
        code, out = self.run_main("", "--lookup", "time off", "Comes on")
        self.assertEqual(code, 0)
        time_off, comes_on = out.splitlines()
        self.assertIn("time off (TN, category 9) is in a word list.", time_off)
        self.assertIn("COME ON (v) is approved", comes_on)

    def test_lookup_of_a_hyphenated_word_gives_each_part(self):
        _, out = self.run_main("", "--lookup", "read-only", "read-flarn")
        accepted, rejected = out.splitlines()
        self.assertNotIn("not in the dictionary", accepted)
        self.assertIn("ONLY (adv) is approved", accepted)
        self.assertIn('"read-flarn" is not in the dictionary', rejected)
        self.assertIn("ZORP (v)", rejected)

    def test_lookup_of_a_number_word_tells_that_it_is_a_technical_noun(self):
        _, out = self.run_main("", "--lookup", "two")
        self.assertIn("technical noun", out)
        self.assertNotIn("not in the dictionary", out)

    def test_exit_code_is_0_when_there_are_no_errors(self):
        code, _ = self.run_main("Remove the cap.\n")
        self.assertEqual(code, 0)

    def test_exit_code_is_1_and_the_error_shows_file_and_line(self):
        code, out = self.run_main("Remove the cap.\n\nFrobnicate it.\n")
        self.assertEqual(code, 1)
        lines = out.splitlines()
        self.assertTrue(lines[0].endswith("text.md: 1 error, 0 items to review"), out)
        self.assertTrue(lines[1].startswith("  3: ERROR Rule 1.1: "), out)

    def test_file_name_shows_one_time_above_its_findings(self):
        _, out = self.run_main("Frobnicate it.\n\nFlarn it.\n")
        self.assertEqual(out.count("text.md"), 1, out)

    def test_each_file_has_a_line_with_its_totals(self):
        code, out = self.run_texts(["Frobnicate it.\n", "Remove the cap.\n"])
        self.assertEqual(code, 1)
        self.assertIn("text1.md: 1 error, 0 items to review", out)
        self.assertIn("text2.md: 0 errors, 0 items to review", out)
        self.assertEqual(out.splitlines()[-1], "STE check: 1 error, 0 items to review.")

    def test_errors_option_shows_only_the_errors(self):
        code, out = self.run_texts(["Frobnicate it. Blip the valve.\n"], "--errors")
        self.assertEqual(code, 1)
        self.assertIn("ERROR Rule 1.1", out)
        self.assertNotIn("REVIEW", out)
        self.assertEqual(out.splitlines()[-1], "STE check: 1 error, 1 item to review.")

    def test_without_the_errors_option_the_review_items_show(self):
        _, out = self.run_texts(["Frobnicate it. Blip the valve.\n"])
        self.assertIn("REVIEW Rule 1.2", out)

    def test_lookup_of_a_restricted_word_without_alternatives_gives_the_dictionary_page(self):
        _, out = self.run_main("", "--lookup", "zerb")
        self.assertIn("For other meanings, refer to dictionary page 2-1-Z9.", out)
        self.assertNotIn("use: .", out)

    def test_hyphen_reads_the_text_from_standard_input(self):
        with mock.patch("sys.stdin", io.StringIO("Remove the cap.\n\nFrobnicate it.\n")):
            code, out = self.run_main("", "-")
        self.assertEqual(code, 1)
        self.assertIn("(standard input): 1 error, 0 items to review", out)
        self.assertIn("  3: ERROR Rule 1.1", out)

    def test_lookup_gives_a_note_that_gives_only_information(self):
        _, out = self.run_main("", "--lookup", "quib")
        self.assertIn("A small green box. Refer to part 9 for this word.", out)

    def test_lookup_of_a_note_that_stops_at_a_colon_gives_the_dictionary_page(self):
        _, out = self.run_main("", "--lookup", "zobe")
        self.assertIn("For a red valve, use: refer to dictionary page 2-1-Z7.", out)

    def test_lookup_gives_the_dictionary_page(self):
        _, out = self.run_main("", "--lookup", "flarn")
        self.assertIn("dictionary page 2-1-X1", out)

    def test_file_that_the_checker_cannot_read_gives_exit_code_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.md"
            not_utf8 = Path(tmp) / "not-utf8.md"
            not_utf8.write_bytes(b"\xff Remove the cap.\n")
            for path in (missing, not_utf8):
                with self.subTest(path=path.name):
                    code, out = self.run_main("", str(path))
                    self.assertEqual(code, 2)
                    self.assertIn("cannot read %s" % path, out)



HEADER = "| Word | Type | Category | Forms | Information |\n|---|---|---|---|---|\n"


class WordListsTest(unittest.TestCase):
    def run_lists(self, text, general, user, *options):
        """Do the checker with a general word list and a word list of the user. None: no file."""
        def write(path, content):
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "ste100-dictionary.json").write_text(json.dumps(DATA), encoding="utf-8")
            write(tmp / "general.md", general)
            if user is not None:
                write(tmp / "ste-word-list.md", user)
            (tmp / "text.md").write_text(text, encoding="utf-8")
            return run("--data", str(tmp), "--general-words", str(tmp / "general.md"),
                       *(list(options) or [str(tmp / "text.md")]))

    def test_words_of_the_two_lists_are_permitted(self):
        code, out = self.run_lists("Remove the Slack token.\n", HEADER + "| Slack | TN | 11 | | |\n",
                                   HEADER + "| token | TN | 19 | | |\n")
        self.assertEqual(code, 0, out)

    def test_without_a_word_list_of_the_user_the_checker_uses_the_general_list(self):
        code, out = self.run_lists("Remove the Slack token.\n",
                                   HEADER + "| Slack | TN | 11 | | |\n", None)
        self.assertEqual(code, 1)
        self.assertIn('"token" is not in the dictionary or the word lists.', out)

    def test_word_list_of_the_user_without_a_table_is_permitted(self):
        for user in ("", "# STE Word List of the User\n\nNo words.\n"):
            with self.subTest(user=user):
                code, out = self.run_lists("Remove the Slack cap.\n",
                                           HEADER + "| Slack | TN | 11 | | |\n", user)
                self.assertEqual(code, 0, out)

    def test_only_the_word_list_of_the_user_gives_findings(self):
        row = "| valve | TN | 1 | | |\n"
        code, out = self.run_lists("Remove the cap.\n", HEADER + row, HEADER + row)
        self.assertEqual(code, 1, out)
        self.assertNotIn("general.md", out)
        self.assertIn("ste-word-list.md: 1 error, 0 items to review", out)
        self.assertIn("  3: ERROR Rule 1.5", out)

    def test_word_list_of_the_user_without_findings_does_not_show(self):
        code, out = self.run_lists("Remove the cap.\n", HEADER, HEADER + "| token | TN | 19 | | |\n")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ste-word-list.md", out)

    def test_review_of_a_word_of_the_user_shows_at_the_line_of_the_text(self):
        code, out = self.run_lists("Remove the cap.\n\nRemove the trel.\n", HEADER,
                                   HEADER + "| trel | TN | 19 | | |\n")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ste-word-list.md", out)
        self.assertIn("  3: REVIEW Rule 1.5", out)
        self.assertEqual(out.splitlines()[-1], "STE check: 0 errors, 1 item to review.")

    def test_word_of_the_general_list_gives_no_review_for_a_different_part_of_speech(self):
        code, out = self.run_lists("Remove the trel.\n", HEADER + "| trel | TN | 19 | | |\n", HEADER)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-1], "STE check: 0 errors, 0 items to review.")

    def test_word_list_that_is_not_utf8_gives_exit_code_2(self):
        bad = b"\xff" + HEADER.encode()
        for general, user, name in ((bad, HEADER, "general.md"), (HEADER, bad, "ste-word-list.md")):
            with self.subTest(name=name):
                code, out = self.run_lists("Remove the cap.\n", general, user)
                self.assertEqual(code, 2)
                self.assertIn("cannot read", out)
                self.assertIn(name, out)

    def test_word_in_the_two_lists_is_permitted(self):
        row = "| token | TN | 19 | | |\n"
        code, out = self.run_lists("Remove the token.\n", HEADER + row, HEADER + row)
        self.assertEqual(code, 0, out)

    def test_lookup_finds_a_word_of_the_word_list_of_the_user(self):
        code, out = self.run_lists("", HEADER, HEADER + "| token | TN | 19 | | |\n",
                                   "--lookup", "token")
        self.assertEqual(code, 0)
        self.assertIn("token (TN, category 19) is in a word list.", out)

    def test_lookup_gives_each_row_of_a_word_with_two_meanings(self):
        rows = "| subject | TN | 15 | | |\n| subject | TN | 19 | | |\n"
        code, out = self.run_lists("", HEADER, HEADER + rows, "--lookup", "subject")
        self.assertEqual(code, 0)
        self.assertIn("subject (TN, category 15) is in a word list.", out)
        self.assertIn("subject (TN, category 19) is in a word list.", out)

    def test_lookup_gives_the_information_of_a_word_of_a_list(self):
        _, out = self.run_lists("", HEADER, HEADER + "| token | TN | 19 | | A secret of an API |\n",
                                "--lookup", "token")
        self.assertIn("token (TN, category 19) is in a word list. Information: A secret of an API.",
                      out)

    def test_lookup_gives_the_information_of_each_row_of_a_word(self):
        rows = "| corv | TN | 19 | | A blue tool |\n| corv | TN | 19 | | A red box. |\n"
        _, out = self.run_lists("", HEADER, HEADER + rows, "--lookup", "corv")
        self.assertIn("Information: A blue tool.", out)
        self.assertIn("Information: A red box.", out)
        self.assertNotIn("box..", out)

    def test_lookup_gives_a_row_that_is_in_the_two_lists_one_time(self):
        row = "| token | TN | 19 | | |\n"
        _, out = self.run_lists("", HEADER + row, HEADER + row, "--lookup", "token")
        self.assertEqual(out.count("is in a word list"), 1, out)


class AddTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        (self.data / "ste100-dictionary.json").write_text(json.dumps(DATA), encoding="utf-8")
        (self.data / "general.md").write_text(HEADER + "| Slack | TN | 11 | | |\n",
                                              encoding="utf-8")
        self.list = self.data / "ste-word-list.md"

    def add(self, *rows):
        return run("--data", str(self.data), "--general-words", str(self.data / "general.md"),
                   "--add", *rows)

    def check(self, text):
        (self.data / "text.md").write_text(text, encoding="utf-8")
        return run("--data", str(self.data), "--general-words", str(self.data / "general.md"),
                   str(self.data / "text.md"))

    def rows(self):
        """Return the rows of the list, without the two header lines of each table."""
        lines = self.list.read_text(encoding="utf-8").splitlines()
        return [line for line in lines if line.startswith("|")
                and not line.startswith(("| Word", "|---", "| Type"))]

    def test_add_makes_the_word_list_of_the_user(self):
        code, out = self.add("token | TN | 19 | | A secret of an API")
        self.assertEqual(code, 0, out)
        text = self.list.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# STE Word List of the User\n"), text)
        self.assertIn(HEADER + "| token | TN | 19 | | A secret of an API |\n", text)

    def test_add_shows_the_file_and_the_row(self):
        _, out = self.add("token | TN | 19")
        self.assertIn(str(self.list), out)
        self.assertIn("| token | TN | 19 | | |", out)

    def test_added_word_is_permitted_in_a_text(self):
        self.add("token | TN | 19", "frob | TV | 2c")
        code, out = self.check("Frob the tokens.\n")
        self.assertEqual(code, 0, out)

    def test_add_accepts_a_row_with_pipes_at_the_start_and_the_end(self):
        self.add("| corv | TN | 19 | corvi | The tool |")
        self.assertEqual(self.rows(), ["| corv | TN | 19 | corvi | The tool |"])

    def test_add_keeps_a_sorted_list_in_alphabetical_order(self):
        self.list.write_text(HEADER + "| bazz | TN | 19 | | |\n| Dorp | TN | 19 | | |\n",
                             encoding="utf-8")
        self.add("corv | TN | 19", "Azz | TN | 19", "zub | TN | 19")
        self.assertEqual([row.split("|")[1].strip() for row in self.rows()],
                         ["Azz", "bazz", "corv", "Dorp", "zub"])

    def test_add_puts_the_row_at_the_end_of_a_list_that_is_not_sorted(self):
        self.list.write_text(HEADER + "| dorp | TN | 19 | | |\n| bazz | TN | 19 | | |\n",
                             encoding="utf-8")
        self.add("corv | TN | 19")
        self.assertEqual([row.split("|")[1].strip() for row in self.rows()],
                         ["dorp", "bazz", "corv"])

    def test_add_keeps_the_text_before_and_after_the_table(self):
        self.list.write_text("# Words\n\n" + HEADER + "| bazz | TN | 19 | | |\n\nThe end.\n",
                             encoding="utf-8")
        self.add("corv | TN | 19")
        self.assertEqual(self.list.read_text(encoding="utf-8"),
                         "# Words\n\n" + HEADER + "| bazz | TN | 19 | | |\n"
                         "| corv | TN | 19 | | |\n\nThe end.\n")

    def test_add_to_a_list_without_a_table_adds_the_table(self):
        self.list.write_text("# Words\n\nNo words.\n", encoding="utf-8")
        self.add("corv | TN | 19")
        self.assertEqual(self.list.read_text(encoding="utf-8"),
                         "# Words\n\nNo words.\n\n" + HEADER + "| corv | TN | 19 | | |\n")

    def test_add_uses_the_columns_of_the_list(self):
        self.list.write_text("| Type | Word | Note | Category |\n|---|---|---|---|\n",
                             encoding="utf-8")
        self.add("corv | TN | 19 | corvi | The tool")
        self.assertEqual(self.rows(), ["| TN | corv | The tool | 19 |"])

    def test_add_with_a_wrong_category_changes_nothing(self):
        code, out = self.add("token | TN | 19", "corv | TN | 23")
        self.assertEqual(code, 1)
        self.assertIn("ERROR Rule 1.5", out)
        self.assertFalse(self.list.exists())

    def test_add_of_an_approved_word_is_an_error(self):
        code, out = self.add("valve | TN | 6")
        self.assertEqual(code, 1)
        self.assertIn("approved noun", out)
        self.assertFalse(self.list.exists())

    def test_add_without_a_category_is_an_error(self):
        code, out = self.add("corv | TN")
        self.assertEqual(code, 1)
        self.assertIn("WORD | TYPE | CATEGORY", out)
        self.assertFalse(self.list.exists())

    def test_add_of_a_word_that_is_in_a_list_changes_nothing(self):
        code, out = self.add("slack | TN | 11")
        self.assertEqual(code, 0, out)
        self.assertIn('"slack" (TN) is in a word list', out)
        self.assertFalse(self.list.exists())

    def test_add_of_the_same_word_two_times_adds_one_row(self):
        self.add("corv | TN | 19", "Corv | TN | 19")
        self.assertEqual(len(self.rows()), 1)

    def test_add_of_a_noun_and_a_verb_with_the_same_word_adds_two_rows(self):
        self.add("corv | TN | 19", "corv | TV | 2c")
        self.assertEqual(len(self.rows()), 2)

    def test_add_gives_a_note_for_a_different_part_of_speech_in_the_dictionary(self):
        code, out = self.add("trel | TN | 19")
        self.assertEqual(code, 0, out)
        self.assertIn('NOTE: "trel"', out)
        self.assertIn("(adj)", out)
        self.assertIn("only as a noun", out)
        self.assertEqual(len(self.rows()), 1)

    def test_add_gives_a_note_for_a_word_that_the_dictionary_does_not_approve(self):
        code, out = self.add("flarn | TV | 2c")
        self.assertEqual(code, 0, out)
        self.assertIn('NOTE: "flarn"', out)
        self.assertIn("ZORP (v)", out)
        self.assertEqual(len(self.rows()), 1)

    def test_add_to_a_file_that_the_checker_cannot_read_gives_exit_code_2(self):
        self.list.write_bytes(b"\xff" + HEADER.encode())
        code, out = self.add("corv | TN | 19")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", out)


class GeneralWordListTest(unittest.TestCase):
    def test_words_are_in_alphabetical_order(self):
        words = ProjectWords.parse(GENERAL_WORDS.read_text(encoding="utf-8"))
        names = [e["word"].casefold() for e in words.entries]
        self.assertEqual(names, sorted(names))

    def test_forms_column_gives_only_the_forms_that_the_checker_cannot_make(self):
        words = ProjectWords.parse(GENERAL_WORDS.read_text(encoding="utf-8"))
        made = {"TN": plural_forms, "TV": regular_verb_forms}
        redundant = [(e["line"], e["word"], form) for e in words.entries for form in e["forms"]
                     if e["type"] in made and form in made[e["type"]](e["word"].lower())]
        self.assertEqual(redundant, [])


if __name__ == "__main__":
    unittest.main()
