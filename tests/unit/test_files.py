import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from acdd import files  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "bodyfat"

MAIL = """## mail
what: the owner's mailbox
reach: tool:mcp__mail__*
say: tool:mcp__mail__send*
"""


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # a space in the path, on purpose: every mission path may have one
        self.m = Path(tmp.name).resolve() / "my mission"
        (self.m / "facts").mkdir(parents=True)

    def put(self, rel, text):
        p = self.m / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")
        return p

    def assertOneProblem(self, problems, start, *words):
        self.assertEqual(len(problems), 1, problems)
        self.assertTrue(problems[0].startswith(start), problems[0])
        for w in words:
            self.assertIn(w, problems[0])


class Fixture(unittest.TestCase):
    def test_pointers(self):
        items, problems = files.load_pointers(FIXTURE)
        self.assertEqual(problems, [])
        self.assertEqual(items, [files.Pointer(
            name="mail",
            what="the owner's mailbox, through the mail connector",
            reach=["tool:mcp__mail__*", "host:smtp.example.com"],
            read_only=["tool:mcp__mail__search*", "tool:mcp__mail__get*"],
            say=["tool:mcp__mail__send*"],
            ship=[],
            secret="connector sign-in",
            proof="",
            run_in_place=[],
            unattended=[],
        )])

    def test_authorizations(self):
        items, problems = files.load_auths(FIXTURE)
        self.assertEqual(problems, [])
        self.assertEqual(items, [files.Auth(
            kind="allow",
            pointer="mail",
            pattern="tool:mcp__mail__send*",
            to="*@trainer.example",
            limit=None,
            until=date(2027, 5, 25),
            goal="2026-11-25-body-fat-15",
            sentence='"Weekly check-in mails to my trainer are fine." (2026-11-25)',
        )])

    def test_goals(self):
        items, problems = files.load_goals(FIXTURE)
        self.assertEqual(problems, [])
        self.assertEqual(items, [files.Goal(
            slug="2026-11-25-body-fat-15",
            target="body fat at 15%",
            deadline=date(2027, 5, 25),
            know="data log/body.csv bodyfat_pct",
            stop=None,
            result=None,
            closed=None,
        )])

    def test_asks(self):
        items, problems = files.load_asks(FIXTURE)
        self.assertEqual(problems, [])
        self.assertEqual(items, [files.Ask(
            slug="2026-11-26-gym-or-home",
            question="Train at a gym or at home?",
            pick="at home with dumbbells",
            answers="owner",
            goal="2026-11-25-body-fat-15",
            date=date(2026, 11, 26),
            blocker=False,
        )])

    def test_a_string_path_works_too(self):
        items, problems = files.load_pointers(str(FIXTURE))
        self.assertEqual((len(items), problems), (1, []))


class Pointers(Base):
    def test_key_line_before_any_heading(self):
        self.put("facts/pointers.md", "what: lost line\n\n" + MAIL)
        items, problems = files.load_pointers(self.m)
        self.assertEqual(problems, ["facts/pointers.md:1: no '## name' heading before this line"])
        self.assertEqual([p.name for p in items], ["mail"])
        self.assertEqual(items[0].say, ["tool:mcp__mail__send*"])

    def test_duplicate_heading(self):
        self.put("facts/pointers.md", MAIL + "\n## shop\nwhat: the shop\n\n## mail\nwhat: again\nsay: tool:x\n")
        items, problems = files.load_pointers(self.m)
        self.assertOneProblem(problems, "facts/pointers.md:9: ", "## mail")
        self.assertEqual([p.name for p in items], ["mail", "shop"])
        self.assertEqual(items[0].what, "the owner's mailbox")
        self.assertEqual(items[0].say, ["tool:mcp__mail__send*"])

    def test_unknown_pattern_kind(self):
        self.put("facts/pointers.md", "## web\nwhat: a site\nreach: url:x, host:example.com\n")
        items, problems = files.load_pointers(self.m)
        self.assertOneProblem(problems, "facts/pointers.md:3: ", "url:x")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].reach, ["host:example.com"])

    def test_pattern_with_no_kind(self):
        self.put("facts/pointers.md", "## web\nreach: example.com\n")
        items, problems = files.load_pointers(self.m)
        self.assertOneProblem(problems, "facts/pointers.md:2: ", "example.com")
        self.assertEqual(items[0].reach, [])

    def test_pattern_with_a_kind_and_nothing_after_it(self):
        self.put("facts/pointers.md", "## web\nreach: host:\n")
        items, problems = files.load_pointers(self.m)
        self.assertOneProblem(problems, "facts/pointers.md:2: ", "host:")
        self.assertEqual(items[0].reach, [])

    def test_empty_file(self):
        self.put("facts/pointers.md", "")
        self.assertEqual(files.load_pointers(self.m), ([], []))

    def test_missing_file(self):
        self.assertEqual(files.load_pointers(self.m), ([], []))
        self.assertEqual(files.load_pointers(self.m / "nowhere"), ([], []))

    def test_name_and_what_are_enough(self):
        self.put("facts/pointers.md", "## scale\nwhat: the bathroom scale's app\n")
        items, problems = files.load_pointers(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(items, [files.Pointer(name="scale", what="the bathroom scale's app")])
        self.assertEqual(items[0].reach, [])
        self.assertEqual(items[0].proof, "")

    def test_unknown_keys_are_kept_and_ignored(self):
        self.put("facts/pointers.md", "## scale\nwhat: an app\nowner-note: ask before syncing\n")
        items, problems = files.load_pointers(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(items[0].what, "an app")
        self.assertEqual(items[0].extra, {"owner-note": "ask before syncing"})

    def test_cmd_patterns_keep_their_spaces_and_values_keep_their_colons(self):
        self.put("facts/pointers.md", (
            "## releases\n"
            "reach: cmd:gh release , cmd:git push\n"
            "ship: cmd:gh release create\n"
            "proof: curl -s https://example.com:8443/health\n"
            "run-in-place: .github/workflows/*.yml, jobs/nightly report.sh\n"
            "unattended: .github/workflows/release.yml\n"
        ))
        items, problems = files.load_pointers(self.m)
        self.assertEqual(problems, [])
        p = items[0]
        self.assertEqual(p.reach, ["cmd:gh release", "cmd:git push"])
        self.assertEqual(p.ship, ["cmd:gh release create"])
        self.assertEqual(p.proof, "curl -s https://example.com:8443/health")
        self.assertEqual(p.run_in_place, [".github/workflows/*.yml", "jobs/nightly report.sh"])
        self.assertEqual(p.unattended, [".github/workflows/release.yml"])

    def test_title_line_blank_lines_and_windows_line_ends(self):
        self.put("facts/pointers.md", b"\xef\xbb\xbf# Pointers\r\n\r\n## mail\r\nwhat: the mailbox\r\n")
        items, problems = files.load_pointers(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(items, [files.Pointer(name="mail", what="the mailbox")])

    def test_a_line_that_is_not_key_value(self):
        self.put("facts/pointers.md", MAIL + "this one I wrote by hand\n")
        items, problems = files.load_pointers(self.m)
        self.assertOneProblem(problems, "facts/pointers.md:5: ")
        self.assertEqual([p.name for p in items], ["mail"])

    def test_a_pattern_on_its_own_line_is_not_taken_for_a_key(self):
        self.put("facts/pointers.md", "## mail\nreach: tool:mcp__mail__get*,\ntool:mcp__mail__send*\n")
        items, problems = files.load_pointers(self.m)
        self.assertOneProblem(problems, "facts/pointers.md:3: ")
        self.assertEqual(items[0].reach, ["tool:mcp__mail__get*"])

    def test_a_key_given_twice(self):
        self.put("facts/pointers.md", "## mail\nsay: tool:a\nsay: tool:b\n")
        items, problems = files.load_pointers(self.m)
        self.assertOneProblem(problems, "facts/pointers.md:3: ", "say")
        self.assertEqual(items[0].say, ["tool:a"])

    def test_heading_with_no_name_and_deeper_headings(self):
        self.put("facts/pointers.md", "##\nwhat: nameless\n\n" + MAIL + "### notes\n")
        items, problems = files.load_pointers(self.m)
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(problems[0].startswith("facts/pointers.md:1: "))
        self.assertTrue(problems[1].startswith("facts/pointers.md:8: "))
        self.assertEqual([p.name for p in items], ["mail"])

    def test_bytes_that_are_not_text(self):
        self.put("facts/pointers.md", b"## mail\n\xff\xfe\x00\n")
        items, problems = files.load_pointers(self.m)
        self.assertEqual(items, [])
        self.assertOneProblem(problems, "facts/pointers.md: ")

    def test_a_folder_where_the_file_should_be(self):
        (self.m / "facts" / "pointers.md").mkdir()
        items, problems = files.load_pointers(self.m)
        self.assertEqual(items, [])
        self.assertOneProblem(problems, "facts/pointers.md: ")


class OthersText(Base):
    """A pointer line saying the system returns text written by people the
    owner cannot name: an inbox, a public issue tracker, a review page."""

    def load(self, line):
        self.put("facts/pointers.md", MAIL + line)
        items, problems = files.load_pointers(self.m)
        return items[0], problems

    def test_yes_is_read(self):
        for line in ("others-text: yes\n", "others-text: Yes\n", "others_text: YES\n"):
            p, problems = self.load(line)
            self.assertEqual(problems, [], line)
            self.assertIs(p.others_text, True, line)
            self.assertEqual(p.extra, {}, line)

    def test_no_and_nothing_and_a_missing_line_are_no(self):
        for line in ("others-text: no\n", "others-text:\n", ""):
            p, problems = self.load(line)
            self.assertEqual(problems, [], line)
            self.assertIs(p.others_text, False, line)

    def test_any_other_value_is_a_problem_line(self):
        p, problems = self.load("others-text: sometimes\n")
        self.assertIs(p.others_text, False)
        self.assertOneProblem(problems, "facts/pointers.md:5: ", "others-text", "sometimes", "yes", "no")


class Auths(Base):
    def setUp(self):
        super().setUp()
        self.put("facts/pointers.md", MAIL + "\n## releases\nreach: cmd:gh release\n")

    def test_the_plan_example(self):
        self.put("facts/authorizations.md", (
            '> "Scheduling replies to recruiters who already wrote to me are fine." (2026-11-25)\n'
            "allow: mail tool:mcp__mail__send* to=*@recruiter.example goal=2026-11-25-new-job until=2027-02-25\n"
            "never: mail tool:mcp__mail__send* to=*@current-employer.example\n"
        ))
        items, problems = files.load_auths(self.m)
        self.assertEqual(problems, [])
        sentence = '"Scheduling replies to recruiters who already wrote to me are fine." (2026-11-25)'
        self.assertEqual(items, [
            files.Auth("allow", "mail", "tool:mcp__mail__send*", "*@recruiter.example", None,
                       date(2027, 2, 25), "2026-11-25-new-job", sentence),
            files.Auth("never", "mail", "tool:mcp__mail__send*", "*@current-employer.example", None,
                       None, None, sentence),
        ])

    def test_empty_and_missing(self):
        self.assertEqual(files.load_auths(self.m), ([], []))
        self.put("facts/authorizations.md", "")
        self.assertEqual(files.load_auths(self.m), ([], []))

    def test_a_sentence_alone_is_guidance(self):
        self.put("facts/authorizations.md", '> "Be brief with suppliers." (2026-11-25)\n')
        self.assertEqual(files.load_auths(self.m), ([], []))

    def test_entries_are_separated_by_blank_lines(self):
        self.put("facts/authorizations.md", (
            "# Authorizations\n\n"
            '> "First." (2026-11-25)\n'
            "allow: mail tool:mcp__mail__send* to=a@one.example\n"
            "\n"
            '> "Second, on\n'
            '> two lines." (2026-11-26)\n'
            "never: mail tool:mcp__mail__send* to=*@two.example\n"
        ))
        items, problems = files.load_auths(self.m)
        self.assertEqual(problems, [])
        self.assertEqual([a.sentence for a in items],
                         ['"First." (2026-11-25)', '"Second, on two lines." (2026-11-26)'])

    def test_limit_is_stored(self):
        self.put("facts/authorizations.md",
                 '> "Up to fifty a month on ads." (2026-11-25)\nallow: mail tool:mcp__mail__send* limit=50\n')
        items, problems = files.load_auths(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(items[0].limit, 50)
        self.assertIsNone(items[0].to)

    def test_a_cmd_pattern_keeps_its_spaces(self):
        self.put("facts/authorizations.md",
                 '> "Releases are yours." (2026-11-25)\nallow: releases cmd:gh release create until=2027-01-01\n')
        items, problems = files.load_auths(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(items[0].pattern, "cmd:gh release create")
        self.assertEqual(items[0].until, date(2027, 1, 1))

    def test_an_allow_that_cannot_be_read_is_dropped(self):
        bad = [
            "allow: mail tool:mcp__mail__send* until=next-month",
            "allow: mail tool:mcp__mail__send* limit=some",
            "allow: mail tool:mcp__mail__send* to=",
            "allow: mail tool:mcp__mail__send* to=a@b.example whenever",
            "allow: mail tool:mcp__mail__send* to=a@b.example to=c@d.example",
            "allow: mail url:x",
            "allow: mail",
            "allow:",
            "allow: mail tool:mcp__mail__send* extra words",
        ]
        for line in bad:
            with self.subTest(line=line):
                self.put("facts/authorizations.md", '> "Fine." (2026-11-25)\n' + line + "\n")
                items, problems = files.load_auths(self.m)
                self.assertEqual(items, [])
                self.assertOneProblem(problems, "facts/authorizations.md:2: ")

    def test_a_never_with_a_bad_option_still_applies_and_is_broader(self):
        self.put("facts/authorizations.md",
                 '> "Not them." (2026-11-25)\nnever: mail tool:mcp__mail__send* until=someday\n')
        items, problems = files.load_auths(self.m)
        self.assertOneProblem(problems, "facts/authorizations.md:2: ", "someday")
        self.assertEqual(items, [files.Auth("never", "mail", "tool:mcp__mail__send*", None, None, None, None,
                                            '"Not them." (2026-11-25)')])

    def test_an_allow_with_no_sentence_from_the_owner_is_dropped(self):
        self.put("facts/authorizations.md", "allow: mail tool:mcp__mail__send*\n")
        items, problems = files.load_auths(self.m)
        self.assertEqual(items, [])
        self.assertOneProblem(problems, "facts/authorizations.md:1: ")

    def test_a_sentence_does_not_carry_across_a_blank_line(self):
        self.put("facts/authorizations.md", '> "Fine." (2026-11-25)\n\nallow: mail tool:mcp__mail__send*\n')
        items, problems = files.load_auths(self.m)
        self.assertEqual(items, [])
        self.assertOneProblem(problems, "facts/authorizations.md:3: ")

    def test_a_never_with_no_sentence_still_applies(self):
        self.put("facts/authorizations.md", "never: mail tool:mcp__mail__send*\n")
        items, problems = files.load_auths(self.m)
        self.assertEqual([a.kind for a in items], ["never"])
        self.assertEqual(items[0].sentence, "")
        self.assertOneProblem(problems, "facts/authorizations.md:1: ")

    def test_a_pointer_that_does_not_exist(self):
        self.put("facts/authorizations.md", '> "Not them." (2026-11-25)\nnever: mial tool:mcp__mail__send*\n')
        items, problems = files.load_auths(self.m)
        self.assertEqual(len(items), 1)
        self.assertOneProblem(problems, "facts/authorizations.md:2: ", "mial")

    def test_a_line_that_is_none_of_the_three(self):
        self.put("facts/authorizations.md",
                 '> "Fine." (2026-11-25)\npermit: mail tool:mcp__mail__send*\n')
        items, problems = files.load_auths(self.m)
        self.assertEqual(items, [])
        self.assertOneProblem(problems, "facts/authorizations.md:2: ")

    def test_bytes_that_are_not_text(self):
        self.put("facts/authorizations.md", b"\xff\xfe\x00")
        items, problems = files.load_auths(self.m)
        self.assertEqual(items, [])
        self.assertOneProblem(problems, "facts/authorizations.md: ")


class Goals(Base):
    def test_no_folder_and_empty_folder(self):
        self.assertEqual(files.load_goals(self.m), ([], []))
        (self.m / "goals").mkdir()
        self.assertEqual(files.load_goals(self.m), ([], []))

    def test_a_closed_goal_with_a_stop(self):
        self.put("goals/2026-11-25-body-fat-15.md", (
            "target: body fat at 15%\n"
            "deadline: 2027-05-25\n"
            "know: data log/body.csv bodyfat_pct\n"
            "stop: three weeks with no change on one plan\n"
            "result: 15.6% on 2027-05-20\n"
            "closed: 2027-05-21\n"
        ))
        items, problems = files.load_goals(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(items, [files.Goal(
            "2026-11-25-body-fat-15", "body fat at 15%", date(2027, 5, 25), "data log/body.csv bodyfat_pct",
            "three weeks with no change on one plan", "15.6% on 2027-05-20", date(2027, 5, 21))])

    def test_the_three_ways_to_know(self):
        for know in ("data log/body.csv bodyfat_pct", "cmd ./check --strict", "owner"):
            with self.subTest(know=know):
                self.put("goals/2026-11-25-g.md", "target: t\ndeadline: 2027-05-25\nknow: %s\n" % know)
                items, problems = files.load_goals(self.m)
                self.assertEqual(problems, [])
                self.assertEqual(items[0].know, know)

    def test_sorted_by_name_and_only_markdown_files(self):
        body = "target: t\ndeadline: 2027-05-25\nknow: owner\n"
        self.put("goals/2026-12-01-b.md", body)
        self.put("goals/2026-11-25-a.md", body)
        self.put("goals/notes.txt", "not a goal")
        self.put("goals/.hidden.md", "not a goal")
        (self.m / "goals" / "folder.md").mkdir()
        items, problems = files.load_goals(self.m)
        self.assertEqual(problems, [])
        self.assertEqual([g.slug for g in items], ["2026-11-25-a", "2026-12-01-b"])

    def test_the_owners_words_around_the_keys_are_left_alone(self):
        self.put("goals/2026-11-25-g.md", (
            "# Body fat\n\ntarget: body fat at 15%\ndeadline: 2027-05-25\nknow: owner\n\n"
            '"I want to see my abs by summer." (2026-11-25)\n'
            "target: a later line does not replace the first\n"
        ))
        items, problems = files.load_goals(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(items[0].target, "body fat at 15%")

    def test_bad_lines_are_named_and_the_goal_is_still_returned(self):
        self.put("goals/2026-11-25-g.md", "target: t\ndeadline: by summer\nknow: when it feels right\nclosed: yes\n")
        items, problems = files.load_goals(self.m)
        self.assertEqual(len(items), 1)
        g = items[0]
        self.assertEqual((g.target, g.deadline, g.closed), ("t", None, None))
        self.assertEqual(len(problems), 3, problems)
        self.assertTrue(problems[0].startswith("goals/2026-11-25-g.md:2: "), problems[0])
        self.assertTrue(problems[1].startswith("goals/2026-11-25-g.md:3: "), problems[1])
        self.assertTrue(problems[2].startswith("goals/2026-11-25-g.md:4: "), problems[2])

    def test_missing_lines_are_named(self):
        self.put("goals/2026-11-25-g.md", "deadline: 2027-05-25\n")
        items, problems = files.load_goals(self.m)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].target, "")
        self.assertEqual(len(problems), 2, problems)
        self.assertIn("target", problems[0])
        self.assertIn("know", problems[1])
        for p in problems:
            self.assertTrue(p.startswith("goals/2026-11-25-g.md: "), p)

    def test_a_date_that_does_not_exist(self):
        self.put("goals/2026-11-25-g.md", "target: t\ndeadline: 2027-02-30\nknow: owner\n")
        items, problems = files.load_goals(self.m)
        self.assertIsNone(items[0].deadline)
        self.assertOneProblem(problems, "goals/2026-11-25-g.md:2: ", "2027-02-30")

    def test_bytes_that_are_not_text_skip_that_file_only(self):
        self.put("goals/2026-11-25-a.md", b"\xff\xfe\x00")
        self.put("goals/2026-11-26-b.md", "target: t\ndeadline: 2027-05-25\nknow: owner\n")
        items, problems = files.load_goals(self.m)
        self.assertEqual([g.slug for g in items], ["2026-11-26-b"])
        self.assertOneProblem(problems, "goals/2026-11-25-a.md: ")

    def test_goals_being_a_file_is_a_problem_not_a_crash(self):
        self.put("goals", "oops")
        items, problems = files.load_goals(self.m)
        self.assertEqual(items, [])
        self.assertOneProblem(problems, "goals/: ")


class Asks(Base):
    def test_no_folder(self):
        self.assertEqual(files.load_asks(self.m), ([], []))

    def test_defaults(self):
        self.put("asks/2026-11-26-price.md", "question: What price?\n")
        items, problems = files.load_asks(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(items, [files.Ask(
            slug="2026-11-26-price", question="What price?", pick="", answers="owner", goal=None,
            date=date(2026, 11, 26), blocker=False)])

    def test_blocker_yes_and_someone_else_answers(self):
        self.put("asks/2026-11-26-price.md",
                 "question: What price?\npick: 49\nanswers: Ana\ndate: 2026-11-27\nBlocker: Yes\n")
        items, problems = files.load_asks(self.m)
        self.assertEqual(problems, [])
        a = items[0]
        self.assertEqual((a.pick, a.answers, a.date, a.blocker), ("49", "Ana", date(2026, 11, 27), True))

    def test_no_date_anywhere(self):
        self.put("asks/price.md", "question: What price?\n")
        items, problems = files.load_asks(self.m)
        self.assertEqual(problems, [])
        self.assertIsNone(items[0].date)

    def test_bad_lines_are_named_and_the_ask_is_still_returned(self):
        self.put("asks/2026-11-26-price.md", "pick: 49\ndate: tomorrow\nblocker: maybe\n")
        items, problems = files.load_asks(self.m)
        self.assertEqual(len(items), 1)
        a = items[0]
        self.assertEqual((a.question, a.date, a.blocker), ("", date(2026, 11, 26), False))
        self.assertEqual(len(problems), 3, problems)
        self.assertTrue(problems[0].startswith("asks/2026-11-26-price.md: "), problems[0])
        self.assertIn("question", problems[0])
        self.assertTrue(problems[1].startswith("asks/2026-11-26-price.md:2: "), problems[1])
        self.assertTrue(problems[2].startswith("asks/2026-11-26-price.md:3: "), problems[2])

    def test_sorted_by_name(self):
        self.put("asks/2026-11-27-b.md", "question: b?\n")
        self.put("asks/2026-11-26-a.md", "question: a?\n")
        items, _ = files.load_asks(self.m)
        self.assertEqual([a.slug for a in items], ["2026-11-26-a", "2026-11-27-b"])


if __name__ == "__main__":
    unittest.main()


class FilesThatAreNotRecords(Base):
    """2026-12-17: a context file placed in a folder of records (a CLAUDE.md at
    every layer, an index.md) was read as a broken goal or ask."""

    def test_a_layer_file_in_goals_or_asks_is_not_a_record(self):
        self.put("goals/2026-11-25-a.md", "target: a\ndeadline: 2027-01-01\nknow: owner\n")
        self.put("asks/2026-11-26-a.md", "question: a?\n")
        for name in ("CLAUDE.md", "claude.md", "AGENTS.md", "CONTEXT.md", "README.md", "index.md", "log.md"):
            for folder in ("goals", "asks"):
                self.put("%s/%s" % (folder, name), "# what this folder holds\n")
            goals, goal_problems = files.load_goals(self.m)
            asks, ask_problems = files.load_asks(self.m)
            self.assertEqual(([g.slug for g in goals], goal_problems), (["2026-11-25-a"], []), name)
            self.assertEqual(([a.slug for a in asks], ask_problems), (["2026-11-26-a"], []), name)
            for folder in ("goals", "asks"):
                (self.m / folder / name).unlink()


class AHeaderAboveTheLines(Base):
    """A block between two `---` lines at the top. Its keys count only where
    the lines below it do not have them, so a `date:` written for another
    reader cannot replace the ask's own."""

    def test_the_lines_below_win_over_the_header(self):
        self.put("asks/2026-11-26-a.md",
                 "---\ntype: ask\ndate: 2026-12-17T10:00:00Z\n---\nquestion: a?\ndate: 2026-11-27\n")
        asks, problems = files.load_asks(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(asks[0].date, date(2026, 11, 27))

    def test_a_goal_written_whole_in_the_header_is_read(self):
        self.put("goals/2026-11-25-a.md",
                 '---\ntype: goal\ntarget: "body fat at 15%"\ndeadline: \'2027-05-25\'\nknow: owner\n---\n\n# Notes\n')
        goals, problems = files.load_goals(self.m)
        self.assertEqual(problems, [])
        self.assertEqual((goals[0].target, goals[0].deadline), ("body fat at 15%", date(2027, 5, 25)))

    def test_a_result_in_the_header_does_not_close_a_goal_whose_lines_say_otherwise(self):
        self.put("goals/2026-11-25-a.md",
                 "---\ntitle: a\n---\ntarget: a\ndeadline: 2027-01-01\nknow: owner\n")
        goals, problems = files.load_goals(self.m)
        self.assertEqual((problems, goals[0].closed, goals[0].result), ([], None, None))

    def test_a_header_that_never_closes_is_only_lines(self):
        self.put("asks/2026-11-26-a.md", "---\nquestion: a?\n")
        asks, problems = files.load_asks(self.m)
        self.assertEqual((asks[0].question, problems), ("a?", []))

    def test_the_two_lists_stay_strict(self):
        # a `never:` hidden in a header would silently not apply, so a header there is named as a problem
        self.put("facts/pointers.md", "---\ntype: pointers\n---\n## mail\nwhat: the mailbox\n")
        self.assertTrue(files.load_pointers(self.m)[1])

