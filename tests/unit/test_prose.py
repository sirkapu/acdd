"""The shipped prose: the seed, the three skills, the reader, and the pages a
person reads before installing (README, RULES, CONTRIBUTING, the recipe)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from acdd import files, shipping  # noqa: E402

SEED = ROOT / "SEED.md"
INIT = ROOT / "skills" / "init" / "SKILL.md"
STATUS = ROOT / "skills" / "status" / "SKILL.md"
GROW = ROOT / "skills" / "grow" / "SKILL.md"
FORMATS = ROOT / "skills" / "grow" / "formats.md"
READER = ROOT / "agents" / "reader.md"
README = ROOT / "README.md"
RULES = ROOT / "RULES.md"
CONTRIBUTING = ROOT / "CONTRIBUTING.md"
AUTORESEARCH = ROOT / "optional" / "autoresearch.md"
PAGES = [README, RULES, CONTRIBUTING, AUTORESEARCH]
UPDATE = ROOT / "skills" / "update" / "SKILL.md"
REPORT = ROOT / "skills" / "report" / "SKILL.md"
CHANGELOG = ROOT / "CHANGELOG.md"
ISSUE_FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "agent-report.md"
FILES = [SEED, INIT, STATUS, GROW, FORMATS, READER, UPDATE, REPORT] + PAGES
PRIVATE_NAMES = ROOT / "tests" / "fixtures" / "private-names.txt"

QUESTIONS = [
    "1. What do you want, by when, and how will we both know it happened?",
    "2. What have you already decided or learned that I could not find out myself?",
    "3. What outside this folder does this touch: accounts, people, money, "
    "data that is not yours to share?",
    "4. What must I never do out there? What may I do unasked?",
]

BLOCKERS = [
    "1. A secret in a tracked file or in anything about to leave.",
    "2. Without the owner's yes or a matching authorization: disclosing or publishing, "
    "changing a live system, committing money, or destroying something that has no copy.",
    "3. A red `check`, when the action ships. The root check always runs; "
    "desk checks by what is going out.",
    "4. A public claim of fact with no source, when the action ships. "
    "Public means shown to people the owner cannot name.",
]

NO_INDEX = (
    "If no ACDD index opened this session, the guards may not be running: "
    "say so before any outward action."
)

# What init writes into AGENTS.md after the seed's own lines.
ADDED = [
    "A shortfall that is not a blocker gets a `DEBT:` marker where it is, saying what would "
    "remove it; the index counts them.",
    "Each commit says why in a `Why:` line.",
    "A correction that will apply again goes into `check` when a command can enforce it, "
    "otherwise into `facts/` in the owner's words and no wider than he said it; harness memory "
    "is not the record, because it stays on one machine and nobody reviews it.",
    "A confirmed defect a command could have caught is added to `check` in the commit that "
    "fixes it.",
    "The agent is not a lawyer: work is built first and whoever reviews it for the owner looks "
    "afterwards, so a legal question opens one ask that blocks nothing, no work is refused, "
    "delayed or softened on a legal ground of the agent's own, and the owner's own dated "
    "statement in `facts/` is a source.",
]

# The two sentences RULES.md and CONTRIBUTING.md both carry (spec section 9).
WITH_AND_WITHOUT = ("Scaffold lines are run with and without when the model or the harness "
                    "changes.")
CLEAN_STREAK = ("A boundary is not retired by a clean streak: no incident for a year says "
                "either that the guard worked or that the situation never arose, and the two "
                "cannot be told apart.")


def read(path):
    return path.read_text(encoding="utf-8")


def split(path):
    """(frontmatter as {key: value}, body) of a file that starts with ---."""
    text = read(path)
    found = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.S)
    if not found:
        raise AssertionError("%s has no frontmatter" % path.name)
    front = {}
    for line in found.group(1).splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep or line[0] in " \t":
            raise AssertionError("%s: frontmatter line not key: value: %r" % (path.name, line))
        value = value.strip()
        if len(value) > 1 and value[0] == value[-1] == '"':
            value = value[1:-1]  # quoted because the text holds a colon
        elif ": " in value:
            raise AssertionError("%s: %s needs quotes, it holds a colon" % (path.name, key))
        front[key.strip()] = value
    return front, found.group(2)


class Seed(unittest.TestCase):
    def test_fits_in_two_kilobytes(self):
        self.assertLessEqual(len(SEED.read_bytes()), 2048)

    def test_has_no_frontmatter_so_it_can_be_pasted(self):
        self.assertFalse(read(SEED).startswith("---"))

    def test_four_questions_verbatim_and_in_order(self):
        text = read(SEED)
        places = []
        for question in QUESTIONS:
            self.assertIn(question, text)
            places.append(text.index(question))
        self.assertEqual(places, sorted(places))

    def test_proceeds_on_its_own_pick(self):
        self.assertIn(
            "proceed on your own pick where I have no answer and open an ask for it",
            read(SEED),
        )

    def test_four_blockers_verbatim(self):
        text = read(SEED)
        for blocker in BLOCKERS:
            self.assertIn(blocker, text)

    def test_no_index_sentence(self):
        self.assertIn(NO_INDEX, read(SEED))

    def test_kernel_files_are_named(self):
        text = read(SEED)
        for name in ("AGENTS.md", "CLAUDE.md", "@AGENTS.md", "facts/", "pointers.md",
                     "authorizations.md", "goals/", "asks/"):
            self.assertIn(name, text)

    def test_what_appears_later_is_named(self):
        text = read(SEED)
        for name in ("log/", "check", ".env", "people.md", "private/", "desks/"):
            self.assertIn(name, text)

    def test_order(self):
        text = read(SEED)
        marks = ["goals/", QUESTIONS[0], "who else can read", "git init", BLOCKERS[0],
                 "exact words", "file and row", "Intent:", "changelog", "involves code",
                 NO_INDEX]
        places = [text.index(mark) for mark in marks]
        self.assertEqual(places, sorted(places))

    def test_secret_scan_with_and_without_the_plugin(self):
        text = read(SEED)
        # The seed has no room for the paths or the hook's name; the init skill carries them.
        for part in ("scan commits for secrets", "acdd-scan --staged", "else write one"):
            self.assertIn(part, text)
        self.assertIn(".git/hooks/pre-commit", read(INIT))

    def test_intent_and_receipt_as_the_index_reads_them(self):
        text = read(SEED)
        self.assertIn("Intent:", text)
        self.assertIn("Receipt-for:", text)

    def test_code_lines_only_when_the_goal_involves_code(self):
        self.assertRegex(read(SEED), r"(?im)^- (if|when) the goal involves code:")

    def test_nothing_else_blocks(self):
        # the ship-first rule: this is the one sentence of it that reaches AGENTS.md
        text = read(SEED)
        copied = text[text.index("AGENTS.md: my role in one line"):]
        self.assertIn("Four things block. Nothing else does:", copied)
        self.assertLess(copied.index("Nothing else does:"), copied.index(BLOCKERS[0]))

    def test_the_fixture_root_file_is_what_the_seed_produces(self):
        text = read(SEED)
        lines = text[text.index("Four things block."):].strip().splitlines()
        fixture = read(ROOT / "tests" / "fixtures" / "bodyfat" / "AGENTS.md").strip().splitlines()
        self.assertEqual(fixture[0], "You are my fat-loss coach.")
        self.assertEqual([line for line in fixture[1:] if line.strip()], lines)

    def test_changelog_line_for_every_mission(self):
        self.assertIn("changelog", read(SEED))


class Skills(unittest.TestCase):
    def test_init_and_status_are_typed_commands(self):
        for path in (INIT, STATUS):
            front, _ = split(path)
            self.assertEqual(front.get("disable-model-invocation"), "true", path)

    def test_grow_is_left_to_the_model(self):
        front, _ = split(GROW)
        self.assertNotIn("disable-model-invocation", front)
        self.assertNotIn("disable-model-invocation", read(GROW))

    def test_names(self):
        for path, name in ((INIT, "init"), (STATUS, "status"), (GROW, "grow")):
            front, _ = split(path)
            self.assertEqual(front.get("name"), name)
            self.assertTrue(front.get("description"), path)

    def test_init_frontmatter(self):
        front, _ = split(INIT)
        self.assertEqual(
            front["description"],
            "Set up an ACDD mission in this folder from one sentence stating the goal.",
        )
        self.assertEqual(front["argument-hint"], "<your goal in one sentence>")

    def test_init_reads_the_one_seed(self):
        _, body = split(INIT)
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/SEED.md", body)
        self.assertIn("$ARGUMENTS", body)

    def test_init_does_not_restate_the_seed(self):
        body = split(INIT)[1]
        for question in QUESTIONS:
            self.assertNotIn(question, body)
        for blocker in BLOCKERS:
            self.assertNotIn(blocker, body)

    def test_the_file_formats_are_where_both_skills_can_read_them(self):
        body = read(FORMATS)
        self.assertFalse(body.startswith("---"))  # a plain file, not a third skill
        where = "${CLAUDE_PLUGIN_ROOT}/skills/grow/formats.md"
        self.assertIn(where, split(INIT)[1])
        grow = split(GROW)[1]
        self.assertIn("formats.md", grow)
        self.assertIn(where, grow)
        self.assertRegex(grow, r"(?i)new outside system, (an )?authorization or (an )?ask")
        # and they are in one place only
        self.assertNotIn("## mail", split(INIT)[1])
        for part in ("facts/pointers.md", "facts/authorizations.md", "read-only:", "say:",
                     "ship:", "run-in-place:", "unattended:", "tool:", "host:", "cmd:",
                     "allow:", "never:", "to=", "until=", "goal=", "limit=",
                     "target:", "deadline:", "know:", "question:", "pick:", "if-silent:",
                     "blocker:"):
            self.assertIn(part, body, part)

    def test_init_writes_a_pointer_only_where_there_is_something_to_say(self):
        body = split(INIT)[1]
        self.assertIn("A connector needs no pointer to be used", body)
        self.assertIn("Do not write one pointer per connector", body)
        self.assertIn("ask first what must never happen out there", body)

    def test_init_links_a_shared_repo(self):
        _, body = split(INIT)
        self.assertIn(".mission", body)
        self.assertIn(".git/info/exclude", body)

    def test_init_points_at_the_scan_it_copies(self):
        body = split(INIT)[1]
        for part in ("${CLAUDE_PLUGIN_ROOT}/bin/acdd-scan", ".git/hooks/acdd-scan",
                     ".git/hooks/pre-commit", "--staged"):
            self.assertIn(part, body)

    def test_status_runs_the_script_with_the_arguments(self):
        _, body = split(STATUS)
        self.assertRegex(body, r"!`[^`\n]*acdd-status\"? \$ARGUMENTS`")
        self.assertIn("as is", body)

    def test_grow_description(self):
        front, _ = split(GROW)
        self.assertEqual(
            front["description"],
            "Recipes for when an ACDD mission changes shape: a new outside system, a second role, "
            "something to sell, money, another person, its own repo, a client, a goal reached.",
        )

    def test_grow_has_the_seven_turns(self):
        _, body = split(GROW)
        for turn in ("A second role", "Something will be sold", "Money in or out",
                     "Another human answers or operates", "The work needs its own repo",
                     "Someone else's goal or data arrives", "A goal is reached or dropped"):
            self.assertIn(turn, body)
        rows = [line for line in body.splitlines() if line.startswith("| ")]
        self.assertEqual(len(rows), 8)  # the header and seven turns

    def test_grow_three_rules_and_examples(self):
        _, body = split(GROW)
        self.assertIn("An outside system gets a pointer when there is something to say about it", body)
        self.assertNotIn("before its first call", body)
        self.assertIn("The mission repo stays private", body)
        self.assertIn("dated rows", body)
        self.assertIn("examples", body)
        self.assertIn("only what the situation needs", body)

    def test_grow_says_how_a_desk_claims_paths(self):
        self.assertIn("paths:", split(GROW)[1])

    def test_grow_reference_example_is_not_a_live_link(self):
        # acdd-numbers reads references inside code spans too; an example that
        # does not resolve would be reported if a check ever covered this file.
        self.assertNotRegex(read(GROW), r"\]\([^)\s]*\.csv#")


    def test_init_gives_the_order_and_why_pointers_come_last(self):
        whole = section(INIT, "The order of writing")
        text = "\n".join(line for line in whole.splitlines() if re.match(r"\d+\. ", line))
        marks = ["`git init`", "`.gitignore`", ".git/hooks", "`AGENTS.md`", "`goals/`", "`asks/`",
                 "`facts/authorizations.md`", "`facts/pointers.md`", "`.mission`"]
        places = [text.index(mark) for mark in marks]
        self.assertEqual(places, sorted(places), text)
        self.assertRegex(text, r"`facts/pointers\.md` last")
        self.assertRegex(whole, r"becomes a mission when `facts/pointers\.md` appears")
        # the sentence that had it the wrong way round is gone
        self.assertNotIn("whole the first time. Once they exist", read(INIT))

    def test_init_adds_the_lines_the_seed_had_no_room_for(self):
        body = split(INIT)[1]
        for line in ADDED:
            self.assertIn('"%s"' % line, body)
        self.assertNotIn("DEBT:", read(SEED))  # so the skill is where it has to be
        stop = [line for line in read(FORMATS).splitlines() if "`stop`" in line]
        self.assertEqual(len(stop), 1)
        self.assertIn("`DEBT:` marker", stop[0])
        self.assertIn("opens an ask", stop[0])

    def test_the_added_lines_are_in_init_because_the_seed_is_full(self):
        # Corrections and defects: the seed takes them only if it still fits
        # without dropping a rule. It does not, so they are not half there.
        seed = read(SEED)
        for line in ADDED[2:]:
            self.assertNotIn(line, seed)
            self.assertGreater(len(SEED.read_bytes()) + len(("- %s\n" % line).encode("utf-8")), 2048)
        self.assertNotIn("harness memory", seed.lower())

    def test_a_correction_goes_to_check_first_and_then_to_facts(self):
        line = ADDED[2]
        marks = ["`check`", "a command can enforce it", "`facts/`", "in the owner's words",
                 "no wider than he said it", "one machine", "nobody reviews it"]
        places = [line.index(mark) for mark in marks]
        self.assertEqual(places, sorted(places))

    def test_a_defect_a_command_could_have_caught_goes_into_check(self):
        self.assertIn("in the commit that fixes it", ADDED[3])
        self.assertIn("`check`", ADDED[3])
        grow = split(GROW)[1]
        mine = [line for line in grow.splitlines() if "in the commit that fixes it" in line]
        self.assertEqual(len(mine), 1)
        for part in ("correction", "`check`", "`facts/`", "no wider than he said it",
                     "not from a list written in advance"):
            self.assertIn(part, mine[0], part)

    def test_a_debt_marker_says_what_would_remove_it(self):
        self.assertIn("saying what would remove it", ADDED[0])
        lines = [line for line in read(FORMATS).splitlines() if line.startswith("**A `DEBT:` marker**")]
        self.assertEqual(len(lines), 1)
        for part in ("what would remove it", "not why leaving it is fine", "tracked files"):
            self.assertIn(part, lines[0], part)
        stop = [line for line in read(FORMATS).splitlines() if "`stop`" in line][0]
        self.assertIn("what would remove it", stop)

    def test_the_agent_is_not_a_lawyer(self):
        # 2026-12-02, in the pilot: a figure the owner had stated himself was held
        # back for lack of a source, and a legal question was opened as a gate
        body = split(INIT)[1]
        self.assertIn("also write these five", body)
        grow = split(GROW)[1]
        mine = [line for line in grow.splitlines()
                if line.startswith("**Other people's data and legal questions.**")]
        self.assertEqual(len(mine), 1)
        for part in ("not a lawyer", "refuse, delay or soften", "never a blocker",
                     "built first", "is a source", "no legal opinion", "once per kind"):
            self.assertIn(part, mine[0], part)

    def test_init_writes_a_first_check_when_there_is_something_to_verify(self):
        whole = section(INIT, "The order of writing")
        steps = [line for line in whole.splitlines() if re.match(r"\d+\. ", line)]
        mine = [k for k, line in enumerate(steps) if "acdd-first-check" in line]
        self.assertEqual(len(mine), 1)
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/bin/acdd-first-check"', steps[mine[0]])
        pointers = [k for k, line in enumerate(steps) if "`facts/pointers.md` last" in line][0]
        self.assertGreater(mine[0], pointers)  # the script finds the mission by that file
        for part in ("only when", "nobody is asked", "asks the owner", "nothing to verify"):
            self.assertIn(part, steps[mine[0]], part)
        # and still nothing is made ahead of need
        self.assertIn("no `check` with nothing to check", read(INIT))

    def test_grow_says_how_the_first_check_is_written(self):
        grow = split(GROW)[1]
        mine = [line for line in grow.splitlines() if "acdd-first-check" in line]
        self.assertEqual(len(mine), 1)
        for part in ('"${CLAUDE_PLUGIN_ROOT}/bin/acdd-first-check"', "only when they pass",
                     "asks the owner", "adds a gate"):
            self.assertIn(part, mine[0], part)

    def test_formats_say_what_a_check_file_is_and_who_writes_the_first(self):
        text = read(FORMATS)
        head = [line for line in text.splitlines() if line.startswith("**`check`**")]
        self.assertEqual(len(head), 1)
        mine = text.split("**`check`**")[1].split("\n**")[0]
        for part in ("exits 0", "executable", "`desks/<role>/check`", "45 seconds", "120",
                     '"${CLAUDE_PLUGIN_ROOT}/bin/acdd-first-check"', "asks the owner"):
            self.assertIn(part, mine, part)

    def test_init_says_what_reaches_past_one_folder_of_a_bigger_repository(self):
        # 2026-12-02, in the pilot: the work folder was one folder of a company repo
        body = split(INIT)[1]
        self.assertIn("one folder of a bigger repository", body)
        scan = section(INIT, "The commit-time scan")
        for part in ("every commit in that repository", "open an ask"):
            self.assertIn(part, scan, part)
        whole = section(INIT, "The order of writing")
        step = [line for line in whole.splitlines() if "acdd-settings" in line and re.match(r"\d+\. ", line)][0]
        self.assertIn("every session", step)
        last = section(INIT, "The sandbox, offered once")
        self.assertIn("every session in that repository", last)

    def test_init_names_the_env_files_in_the_hook_line_of_a_bigger_repository(self):
        # found 2026-12-04: the hook starts at the top of the repository, above
        # .mission, and the scan then knew the key and token shapes only
        scan = section(INIT, "The commit-time scan")
        line = [l for l in scan.splitlines() if "--staged" in l and "--env" in l]
        self.assertEqual(len(line), 1, scan)
        self.assertEqual(line[0].count("--env"), 2)
        self.assertIn("|| exit 1", line[0])
        flat = " ".join(scan.split())
        for part in ("On a yes", "full path", "above `.mission`"):
            self.assertIn(part, flat, part)

    def test_init_writes_the_settings_on_day_one(self):
        body = split(INIT)[1]
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/bin/acdd-settings"', body)
        whole = section(INIT, "The order of writing")
        steps = [line for line in whole.splitlines() if re.match(r"\d+\. ", line)]
        mine = [k for k, line in enumerate(steps) if "acdd-settings" in line]
        self.assertEqual(len(mine), 1)
        pointers = [k for k, line in enumerate(steps) if "`facts/pointers.md` last" in line][0]
        self.assertGreater(mine[0], pointers)  # the script finds the mission by that file
        self.assertIn("`.env`", steps[mine[0]])
        self.assertIn("`private/`", steps[mine[0]])

    def test_init_offers_the_sandbox_once_and_last(self):
        body = split(INIT)[1]
        last = section(INIT, "The sandbox, offered once")
        self.assertTrue(body.rstrip().endswith(last.rstrip()))  # the last thing on the page
        for part in ("once", "one sentence", "works the same without it",
                     '"${CLAUDE_PLUGIN_ROOT}/bin/acdd-settings" --sandbox', "shell commands"):
            self.assertIn(part, last, part)
        self.assertRegex(last, r"(?i)on a no")

    def test_grow_says_to_refresh_the_sandbox_after_a_new_host(self):
        grow = split(GROW)[1]
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/bin/acdd-settings" --sandbox', grow)
        line = [l for l in grow.splitlines() if "acdd-settings" in l][0]
        for part in ("new host", "when the sandbox is on", "allowed domains"):
            self.assertIn(part, line, part)

    def test_init_names_the_status_script_the_agent_can_run(self):
        body = split(INIT)[1]
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/bin/acdd-status"', body)
        for path in (INIT, FORMATS, GROW):
            self.assertNotRegex(read(path), r"(?i)\brun `?/acdd:status")  # a typed command, the owner's

    def test_formats_say_a_read_only_command_with_a_body_is_not_a_read(self):
        lines = [line for line in read(FORMATS).splitlines() if line.startswith("- ") and "`read-only`" in line]
        self.assertTrue(any("body" in line and "method" in line for line in lines), lines)

    def test_the_root_file_stays_in_the_work_repo(self):
        text = section(INIT, "When someone else can read the folder")
        step = [line for line in text.splitlines() if line.startswith("1. ")][0]
        self.assertNotIn("AGENTS.md", step)
        self.assertNotIn("CLAUDE.md", step)
        self.assertRegex(text, r"`AGENTS\.md` and `CLAUDE\.md` stay in the work repo")
        self.assertIn("keep facts/, goals/, asks/ elsewhere", read(SEED))


def blocks(path):
    """The fenced blocks of a file, in order."""
    return re.findall(r"^```\n(.*?)^```$", read(path), re.S | re.M)


def block_with(path, mark):
    found = [block for block in blocks(path) if mark in block]
    if len(found) != 1:
        raise AssertionError("%d blocks with %r in %s" % (len(found), mark, path.name))
    return found[0]


class ExamplesAreReadByTheCode(unittest.TestCase):
    """What the formats page and the init skill show is what the loaders and git accept."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.m = self.tmp / "my mission"
        for folder in ("facts", "goals", "asks"):
            (self.m / folder).mkdir(parents=True)
        (self.m / "facts" / "pointers.md").write_text(
            block_with(FORMATS, "## mail"), encoding="utf-8")
        (self.m / "facts" / "authorizations.md").write_text(
            block_with(FORMATS, "allow:"), encoding="utf-8")
        (self.m / "goals" / "2026-11-25-body-fat-15.md").write_text(
            block_with(FORMATS, "target:"), encoding="utf-8")
        (self.m / "asks" / "2026-11-26-gym-or-home.md").write_text(
            block_with(FORMATS, "question:"), encoding="utf-8")

    def test_pointer_example(self):
        pointers, problems = files.load_pointers(self.m)
        self.assertEqual(problems, [])
        self.assertEqual([p.name for p in pointers], ["mail"])
        self.assertEqual(pointers[0].say, ["tool:mcp__mail__send*"])
        self.assertEqual(len(pointers[0].read_only), 2)
        self.assertIs(pointers[0].others_text, True)  # a mailbox: anybody can write to it

    def test_formats_explain_the_others_text_line(self):
        lines = [line for line in read(FORMATS).splitlines()
                 if line.startswith("- ") and "`others-text`" in line]
        self.assertEqual(len(lines), 1, lines)
        for part in ("cannot name", "standing authorizations", "new session"):
            self.assertIn(part, lines[0], part)

    def test_formats_say_which_credential_a_pointer_uses(self):
        lines = [line for line in read(FORMATS).splitlines()
                 if line.startswith("- ") and "narrowest" in line]
        self.assertEqual(len(lines), 1, lines)
        for part in ("read-only where the work only reads", "one repo instead of the account",
                     "spending cap set at the provider", "even when every guard is wrong"):
            self.assertIn(part, lines[0], part)

    def test_authorization_example(self):
        auths, problems = files.load_auths(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(len(auths), 2)

    def test_goal_example(self):
        goals, problems = files.load_goals(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(goals[0].know, "data log/body.csv bodyfat_pct")
        self.assertIsNotNone(goals[0].deadline)

    def test_ask_example(self):
        asks, problems = files.load_asks(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(asks[0].pick, "at home with dumbbells")
        self.assertFalse(asks[0].blocker)

    def test_desk_paths_line_from_grow(self):
        line = re.search(r"`(paths: [^`]+)`", read(GROW)).group(1)
        desk = self.m / "desks" / "site"
        desk.mkdir(parents=True)
        (desk / "CLAUDE.md").write_text("The site.\n" + line + "\n", encoding="utf-8")
        self.assertEqual(shipping.desk_globs(desk), ["site/", "ads/*.md"])

    # ---- the commit-time scan, installed by running the lines init shows, as they are

    VALUE = "".join(["quiet", "-", "harbor", "-", "4417", "-", "lantern"])

    def scan_repo(self):
        if shutil.which("git") is None:
            self.skipTest("no git")
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                        CLAUDE_PLUGIN_ROOT=str(ROOT))
        self.assertEqual(self.git("init", "-q").returncode, 0)

    def git(self, *args, env=None):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"] + list(args),
            cwd=str(self.m), env=env or self.env, capture_output=True, text=True, timeout=60)

    def install_scan(self):
        done = subprocess.run(["sh", "-c", block_with(INIT, 'acdd-scan" --staged ||')], cwd=str(self.m),
                              env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done

    def commit_a_secret(self, env=None):
        (self.m / ".env").write_text("MAIL_PASSWORD=%s\n" % self.VALUE, encoding="utf-8")
        (self.m / ".gitignore").write_text(".env\nprivate/\n", encoding="utf-8")
        (self.m / "facts" / "note.md").write_text("it is %s\n" % self.VALUE, encoding="utf-8")
        self.git("add", "-A")
        return self.git("commit", "-q", "-m", "a note", env=env)

    def refused(self, done):
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("facts/note.md", done.stdout + done.stderr)
        self.assertNotIn(self.VALUE, done.stdout + done.stderr)

    def test_the_install_lines_stop_a_commit_with_a_secret(self):
        self.scan_repo()
        self.assertIn("commit scan installed", self.install_scan().stdout)
        self.git("add", "-A")
        clean = self.git("commit", "-q", "-m", "kernel")
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.refused(self.commit_a_secret())

    def test_the_install_lines_follow_git_to_where_it_keeps_its_hooks(self):
        self.scan_repo()
        self.git("config", "core.hooksPath", "my hooks")
        self.install_scan()
        self.assertTrue((self.m / "my hooks" / "pre-commit").is_file())
        self.refused(self.commit_a_secret())

    def test_the_install_lines_keep_a_hook_that_is_already_there(self):
        self.scan_repo()
        hook = self.m / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\ntouch ran-the-old-hook\n", encoding="utf-8")
        self.install_scan()
        self.install_scan()  # a second run adds nothing
        self.assertEqual(hook.read_text(encoding="utf-8").count('acdd-scan" --staged'), 1)
        self.refused(self.commit_a_secret())
        self.assertTrue((self.m / "ran-the-old-hook").exists())

    def test_where_python_does_not_run_the_hook_says_so_and_lets_the_commit_through(self):
        self.scan_repo()
        self.install_scan()
        # a launcher that is there and cannot run Python, as on a new Windows machine
        stub = self.tmp / "launcher"
        stub.mkdir()
        for name in ("python3", "python", "py"):
            (stub / name).write_text("#!/bin/sh\necho 'python3 is not installed' >&2\nexit 49\n",
                                     encoding="utf-8")
            os.chmod(str(stub / name), 0o755)
        without = dict(self.env, PATH=str(stub) + os.pathsep + self.env["PATH"])
        (self.m / "facts" / "note.md").write_text("a clean note\n", encoding="utf-8")
        self.git("add", "-A")
        done = self.git("commit", "-q", "-m", "a note", env=without)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("not scanned", done.stderr)

    def test_a_python_that_answers_to_another_name_scans_the_commit(self):
        # 2026-12-17: the usual Windows installer gives `python` and `py` and no `python3`
        self.scan_repo()
        self.install_scan()
        stub = self.tmp / "other name"
        stub.mkdir()
        (stub / "python3").write_text("#!/bin/sh\nexit 49\n", encoding="utf-8")
        (stub / "python").write_text('#!/bin/sh\nexec "%s" "$@"\n' % sys.executable, encoding="utf-8")
        for name in ("python3", "python"):
            os.chmod(str(stub / name), 0o755)
        other = dict(self.env, PATH=str(stub) + os.pathsep + self.env["PATH"])
        self.refused(self.commit_a_secret(env=other))

    def test_the_hook_line_of_a_bigger_repository_knows_the_values_of_both_env_files(self):
        # the line shown for one folder of a bigger repository, with the two
        # folders written out: from the top of that repository it stops a
        # commit that holds a value of the mission's .env or of the folder's
        if shutil.which("git") is None:
            self.skipTest("no git")
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        repo = self.tmp / "company repo"
        work = repo / "builds" / "support agent"
        work.mkdir(parents=True)

        def git(*args):
            return subprocess.run(
                ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"] + list(args),
                cwd=str(repo), env=env, capture_output=True, text=True, timeout=60)

        self.assertEqual(git("init", "-q").returncode, 0)
        (work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        with open(str(repo / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write("builds/support agent/.mission\nbuilds/support agent/.env\n")
        ours = "".join(["quiet", "-", "harbor", "-", "4417", "-", "lantern"])
        theirs = "".join(["amber", "-", "window", "-", "9031", "-", "saddle"])
        (self.m / ".env").write_text("MAIL_PASSWORD=%s\n" % ours, encoding="utf-8")
        (work / ".env").write_text("JOB_KEY=%s\n" % theirs, encoding="utf-8")

        line = block_with(INIT, "--env")
        self.assertIn("<mission folder>", line)
        self.assertIn("<work folder>", line)
        line = line.replace("<mission folder>", str(self.m)).replace("<work folder>", str(work))
        hooks = repo / ".git" / "hooks"
        hooks.mkdir(exist_ok=True)
        shutil.copy(str(ROOT / "bin" / "acdd-scan"), str(hooks / "acdd-scan"))
        hook = hooks / "pre-commit"
        hook.write_text("#!/bin/sh\n" + line, encoding="utf-8")
        os.chmod(str(hooks / "acdd-scan"), 0o755)
        os.chmod(str(hook), 0o755)

        (repo / "site").mkdir()
        (repo / "site" / "page.md").write_text("nothing to see\n", encoding="utf-8")
        git("add", "-A")
        clean = git("commit", "-q", "-m", "start")
        self.assertEqual(clean.returncode, 0, clean.stderr)
        for value in (ours, theirs):
            (repo / "site" / "page.md").write_text("it is %s\n" % value, encoding="utf-8")
            git("add", "-A")
            refused = git("commit", "-q", "-m", "a page")
            self.assertNotEqual(refused.returncode, 0, value)
            self.assertIn("site/page.md", refused.stdout + refused.stderr)
            self.assertNotIn(value, refused.stdout + refused.stderr)


class Reader(unittest.TestCase):
    def test_tools_are_read_only(self):
        front, _ = split(READER)
        tools = [tool.strip() for tool in front["tools"].split(",")]
        self.assertEqual(tools, ["Read", "Grep", "Glob"])

    def test_frontmatter(self):
        front, _ = split(READER)
        self.assertEqual(front.get("name"), "reader")
        self.assertEqual(
            front.get("description"),
            "Read-only second look at something about to ship. Use once, before a ship action.",
        )
        self.assertNotIn("model", front)

    def test_two_questions_and_one_pass(self):
        _, body = split(READER)
        self.assertIn("which claims cannot be supported from the repo", body)
        for part in ("lose money", "keep personal data", "fail silently", "undo"):
            self.assertIn(part, body)
        self.assertIn("tie to a line", body)
        self.assertIn("no second round", body.lower())

    def test_a_confirmed_finding_a_command_could_catch_ends_in_check(self):
        _, body = split(READER)
        last = body.strip().splitlines()[-1]
        self.assertIn("`check`", last)
        self.assertIn("a command could have caught", last)


class Wording(unittest.TestCase):
    def test_no_emphatic_capitals(self):
        for path in FILES:
            found = re.findall(r"\b(MUST|NEVER|ALWAYS)\b", read(path))
            self.assertEqual(found, [], path.name)

    def test_no_model_names(self):
        for path in FILES:
            text = read(path).lower()
            for name in ("opus", "sonnet", "fable", "haiku", "gpt"):
                self.assertNotIn(name, text, "%s holds %r" % (path.name, name))

    def test_plain_text_files(self):
        for path in FILES:
            text = read(path)
            self.assertTrue(text.endswith("\n"), path.name)
            self.assertNotIn("\r", text, path.name)
            self.assertNotIn("\t", text, path.name)


def section(path, heading):
    """The text under a `## heading`, up to the next heading of that level."""
    found = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(heading), read(path), re.S | re.M)
    if not found:
        raise AssertionError("%s has no heading %r" % (path.name, heading))
    return found.group(1)


def hook_entries():
    """(event, matcher, script name, timeout, onFailure) for every hook shipped."""
    hooks = json.loads(read(ROOT / "hooks" / "hooks.json"))["hooks"]
    out = []
    for event, entries in hooks.items():
        for entry in entries:
            for hook in entry["hooks"]:
                name = re.search(r"/bin/([A-Za-z0-9_-]+)", hook["command"]).group(1)
                out.append((event, entry.get("matcher", ""), name, hook["timeout"],
                            hook.get("onFailure")))
    return out


class Readme(unittest.TestCase):
    def test_headings(self):
        for heading in ("Before you start", "Where your data goes", "What the plugin runs"):
            section(README, heading)

    def test_first_screen_is_what_it_is(self):
        top = read(README).split("\n## ")[0]
        for part in ("What only the owner knows", "Ground truth a command can produce",
                     "A stop before actions that cannot be taken back",
                     "goals/2026-11-25-body-fat-15.md", "log/body.csv",
                     "facts/knee-no-running.md", "facts/pointers.md",
                     "**mission**", "**ask**", "**pointer**", "**desk**"):
            self.assertIn(part, top, part)

    def test_minimum_version(self):
        self.assertIn("2.1.295", section(README, "Before you start"))

    def test_install_line_names_the_public_repo(self):
        # 2026-12-04: the owner decided where the public repo lives
        self.assertIn("claude plugin install acdd --marketplace sirkapu/acdd", read(README))
        self.assertEqual(re.findall(r"--marketplace (?!sirkapu/acdd)\S+", read(README)), [])
        self.assertNotIn("<owner>", read(README))

    def test_one_line_per_file_in_bin(self):
        lines = section(README, "What the plugin runs").splitlines()
        names = sorted(p.name for p in (ROOT / "bin").iterdir() if p.is_file())
        self.assertGreaterEqual(len(names), 5)
        for name in names:
            mine = [line for line in lines if line.startswith("| `bin/%s` |" % name)]
            self.assertEqual(len(mine), 1, name)
        listed = re.findall(r"^\| `bin/([^`]+)` \|", "\n".join(lines), re.M)
        self.assertEqual(sorted(listed), names)  # and no line for a file that is not there

    def test_one_line_per_hook_as_hooks_json_has_it(self):
        lines = section(README, "What the plugin runs").splitlines()
        entries = hook_entries()
        self.assertEqual(len(entries), 3)
        for event, matcher, name, timeout, on_failure in entries:
            mine = [line for line in lines if line.startswith("| `%s` |" % event)
                    and "`%s`" % name in line]
            self.assertEqual(len(mine), 1, name)
            cells = [cell.strip() for cell in mine[0].strip("|").split(" | ")]
            if matcher:
                self.assertIn("`%s`" % matcher.replace("|", "\\|"), cells[1])
            self.assertIn("%d s" % timeout, mine[0])
            self.assertIn("blocked" if on_failure == "block" else "goes ahead", mine[0])
        rows = [line for line in lines if re.match(r"\| `(SessionStart|PreToolUse)` \|", line)]
        self.assertEqual(len(rows), len(entries))

    def test_tells_the_installer_to_read_them_first(self):
        text = section(README, "What the plugin runs")
        self.assertIn("hooks/hooks.json", text)
        self.assertRegex(text, r"(?i)read (them|these|it) (first|before)")

    def test_where_your_data_goes(self):
        text = section(README, "Where your data goes")
        self.assertIn("ACDD sends nothing anywhere", text)
        for part in ("provider", "health, money or family", "Transcripts", "no remote"):
            self.assertIn(part, text, part)

    def test_says_what_the_guards_are_not(self):
        text = read(README)
        self.assertIn("not a sandbox", text)
        self.assertIn("fail closed", text)

    def test_says_what_happens_on_a_machine_with_no_python(self):
        # 2026-12-04, the owner's call: the hooks step aside there, since a
        # hook that cannot start blocks every tool call in every project
        before = " ".join(section(README, "Before you start").split())
        self.assertIn("step aside", before)
        self.assertIn("Git for Windows", before)
        self.assertNotIn("Windows is not expected to work", before)
        runs = " ".join(section(README, "What the plugin runs").split())
        mine = runs[runs.index("**The two guards fail closed.**"):]
        mine = mine[:mine.index(" - **Unattended runs")]
        self.assertIn("`python3` does not run", mine)
        self.assertIn("say so", mine)

    def test_says_how_an_unattended_run_is_recognised(self):
        text = section(README, "What the plugin runs")
        for part in ("ACDD_UNATTENDED=1", "`dontAsk`", "`bypassPermissions`", "headless or scheduled"):
            self.assertIn(part, text, part)
        row = [line for line in text.splitlines() if line.startswith("| `bin/acdd-outward-guard` |")][0]
        self.assertIn("ACDD_UNATTENDED", row)

    def test_names_the_built_in_ways_out_and_what_is_not_one(self):
        text = section(README, "What the plugin runs")
        for part in ("`git push`", "`gh`", "`ssh`", "`curl`", "`nc`", "`npm publish`", "`docker push`",
                     "`git send-email`"):
            self.assertIn(part, text, part)

    def test_guard_the_check_row_lists_what_it_asks_for(self):
        text = section(README, "What the plugin runs")
        row = [line for line in text.splitlines() if line.startswith("| `bin/acdd-guard-the-check` |")][0]
        for part in ("`.mission`", "`.git/acdd`", "`.git/hooks`"):
            self.assertIn(part, row, part)
        rule = [row for row in rules_table()[1] if row[0].startswith("Hook `guard-the-check`")][0]
        self.assertIn("`.mission`", rule[0])

    def test_the_guard_log_and_who_counts_it(self):
        text = section(README, "What the plugin runs")
        row = [line for line in text.splitlines() if line.startswith("| `bin/acdd-status` |")][0]
        self.assertIn("`--pilot`", row)
        flat = " ".join(text.split())
        self.assertIn("`.git/acdd/guard.log`", flat)
        # what is in a line, and what is kept out of it and why
        for part in ("the date, the guard, the verdict", "No command text and no reason text",
                     "so no secret can land there"):
            self.assertIn(part, flat, part)
        # what the log cannot say
        self.assertRegex(flat, r"whether you approved an ask is not (in it|recorded)")

    def test_says_how_a_git_worktree_is_found_and_where_that_stops(self):
        text = " ".join(section(README, "What the plugin runs").split())
        self.assertIn("**A git worktree belongs to the mission of its main repo.**", text)
        for part in ("`.mission`", "`.git` file", "`.env`", "is blocked"):
            self.assertIn(part, text, part)
        # the two cases that are not followed
        self.assertIn("bare repo", text)
        # a main repo that was moved: no mission is found, and nothing is blocked
        self.assertIn("names a folder that is gone", text)
        self.assertIn("the plugin stays silent", text)

    def test_says_which_local_settings_file_a_worktree_uses(self):
        """https://code.claude.com/docs/en/settings, read 2026-12-01: "If you
        start Claude Code in a subdirectory of a git repository, it reads and
        writes that file at the repository root ... In a [worktree], it uses
        the file at the main checkout's root." """
        text = " ".join(section(README, "What the plugin runs").split())
        self.assertIn("uses the file at the main checkout's root", text)
        self.assertNotIn("does not say that a terminal session in a worktree", text)
        self.assertNotIn("so run `acdd-settings` in the worktree", text)
        row = [line for line in section(README, "What the plugin runs").splitlines()
               if line.startswith("| `bin/acdd-settings` |")][0]
        self.assertIn("main checkout", row)

    def test_says_a_web_call_is_scanned_and_when_a_refused_ask_still_pauses(self):
        text = " ".join(section(README, "What the plugin runs").split())
        row = [line for line in section(README, "What the plugin runs").splitlines()
               if line.startswith("| `bin/acdd-outward-guard` |")][0]
        self.assertIn("web fetch", row)
        self.assertRegex(row, r"address and (the )?prompt of a web fetch")
        self.assertIn("words of a web search", row)
        # the pause starts when the guard asks, not when the owner says yes
        self.assertIn("before you answer", text)
        self.assertIn("A call the guard refuses is not noted", text)
        # the prompt on the note itself
        self.assertIn("puts standing authorizations back in force", text)

    def test_the_settings_script_and_what_it_writes(self):
        text = section(README, "What the plugin runs")
        row = [line for line in text.splitlines() if line.startswith("| `bin/acdd-settings` |")][0]
        for part in ("`.claude/settings.json`", "`.claude/settings.local.json`", "`.env`", "`private/`",
                     "`--sandbox`", "not valid JSON"):
            self.assertIn(part, row, part)
        guard_row = [line for line in text.splitlines() if line.startswith("| `bin/acdd-guard-the-check` |")][0]
        self.assertIn("`.claude/settings.json`", guard_row)
        self.assertIn("`.claude/settings.local.json`", guard_row)

    def test_the_first_check_script_and_why_nobody_is_asked(self):
        text = section(README, "What the plugin runs")
        row = [line for line in text.splitlines() if line.startswith("| `bin/acdd-first-check` |")][0]
        for part in ("first `check`", "only when they pass", "never replaces", "adds a gate",
                     "No hook calls it"):
            self.assertIn(part, row, part)
        guard_row = [line for line in text.splitlines() if line.startswith("| `bin/acdd-guard-the-check` |")][0]
        self.assertIn("`acdd-first-check`", guard_row)
        self.assertIn("no ask", guard_row)

    def test_says_where_the_local_file_goes_from_one_folder_of_a_bigger_repository(self):
        """https://code.claude.com/docs/en/settings, read again 2026-12-04: "If
        you start Claude Code in a subdirectory of a git repository, it reads
        and writes that file at the repository root and applies the approval
        across the whole repository." """
        text = " ".join(section(README, "What the plugin runs").split())
        row = [line for line in section(README, "What the plugin runs").splitlines()
               if line.startswith("| `bin/acdd-settings` |")][0]
        for part in ("top of the git repository", "one folder of a bigger repository",
                     "every session in that repository", "full path"):
            self.assertIn(part, row, part)
        # and what does not work there yet is said plainly
        self.assertIn("The work folder may be one folder of a bigger repository.", text)
        self.assertIn("for every session in that repository", section(README, "The sandbox"))

    def test_says_what_follows_the_repository_and_what_follows_the_folder(self):
        # 2026-12-04: four things found in the pilot's layout were fixed, and
        # the page no longer lists them as not working
        text = " ".join(section(README, "What the plugin runs").split())
        mine = text[text.index("**The work folder may be one folder of a bigger repository.**"):]
        mine = mine[:mine.index(" - **Outside Claude Code")]
        for gone in ("do not work there yet", "would overwrite each other", "does not find the mission",
                     "kept once per repository"):
            self.assertNotIn(gone, mine, gone)
        for part in ("each keep their own", "A git worktree of such a repository",
                     "the same folder of the main checkout", "`--env`",
                     "nothing in the whole repository has changed"):
            self.assertIn(part, mine, part)
        # a session at the top of such a tree is outside the mission, as in the main checkout
        self.assertIn("outside the mission", mine)

    def test_says_where_a_worktree_looks_for_the_mission_file(self):
        text = " ".join(section(README, "What the plugin runs").split())
        mine = text[text.index("**A git worktree belongs to the mission of its main repo.**"):]
        mine = mine[:mine.index("**The work folder may be one folder of a bigger repository.**")]
        self.assertIn("in the same folder of the main checkout", mine)
        # a worktree of the mission kept inside the mission folder is a tree of its own
        self.assertIn("kept inside the mission folder", mine)

    def test_says_the_scan_can_be_told_its_env_files(self):
        row = [line for line in section(README, "What the plugin runs").splitlines()
               if line.startswith("| `bin/acdd-scan` |")][0]
        self.assertIn("`--env`", row)

    def test_says_which_guards_ask_offers_a_standing_line(self):
        text = " ".join(section(README, "What the plugin runs").split())
        mine = text[text.index("**Unattended runs get a refusal and an ask file**"):]
        mine = mine[:mine.index(" - **The built-in ways out")]
        self.assertIn("standing", mine)
        self.assertIn("`guard-the-check`", mine)

    def test_the_sandbox_section_says_who_does_what(self):
        text = section(README, "The sandbox")
        for part in ("The guard reads", "The sandbox stops", "A narrow credential limits",
                     "shell commands only", "`sandbox.network.allowedDomains`", "`Read(./.env)`",
                     "`Read(./private/**)`", "works the same without it", "macOS, Linux and WSL2",
                     "`acdd-settings --sandbox`"):
            self.assertIn(part, text, part)
        # what the documentation says happens on a host that is not listed: a prompt, not a wall
        self.assertRegex(text, r"(?i)asks you")
        self.assertIn("`dontAsk`", text)
        self.assertLessEqual(len(text.split()), 420)  # a short section

    def test_the_deny_rule_stops_the_agent_writing_env_too(self):
        # A Read deny rule also blocks Write and Edit on the path (permissions page),
        # so the pages no longer say the agent creates .env.
        for path in (README, INIT):
            self.assertNotRegex(read(path), r"agent creates `\.env`", path.name)
            self.assertNotIn("write the variable name with an empty value", read(path), path.name)
        self.assertRegex(split(INIT)[1], r"(?s)`\.env`.{0,400}the owner creates")

    def test_working_habits_is_one_line_on_starting_again(self):
        lines = [line for line in section(README, "Working habits").splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, lines)
        for part in ("twice on the same thing", "start a new session",
                     "because a conversation full of corrections steers toward more of them"):
            self.assertIn(part, lines[0], part)

    def test_limits_say_nothing_defends_against_hidden_instructions(self):
        text = section(README, "What the plugin runs")
        mine = [line for line in text.splitlines()
                if line.startswith("- **Nothing here defends against instructions hidden in what "
                                   "the agent reads.**")]
        self.assertEqual(len(mine), 1)
        for part in ("no hook can tell it from your words", "`others-text: yes`",
                     "nothing `facts/authorizations.md` allows applies", "unattended",
                     "prompt you can see"):
            self.assertIn(part, mine[0], part)
        # the pause is described once, in that line
        self.assertEqual(len([l for l in text.splitlines() if l.startswith("- **") and "others-text" in l]), 1)

    def test_limits_say_reads_through_the_shell_are_not_counted(self):
        text = section(README, "What the plugin runs")
        mine = [line for line in text.splitlines() if "through the shell" in line and "not counted" in line]
        self.assertEqual(len(mine), 1)
        self.assertIn("sandbox", mine[0])

    def test_the_licence_the_owner_chose_is_shipped_and_named(self):
        # 2026-12-04: MIT
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License\n"), text[:40])
        self.assertIn("Permission is hereby granted, free of charge", text)
        status = section(README, "Status")
        self.assertIn("[LICENSE](LICENSE)", status)
        self.assertRegex(status, r"\bMIT\b")
        self.assertNotRegex(read(README), r"(?i)\b(Apache|GPL|BSD)\b")

    def test_relative_links_resolve(self):
        for path in PAGES:
            for target in re.findall(r"\]\(([^)\s]+)\)", read(path)):
                if re.match(r"[a-z]+:", target) or target.startswith("#"):
                    continue
                where = (path.parent / target.split("#")[0]).resolve()
                self.assertTrue(where.exists(), "%s links to %s" % (path.name, target))


def rules_table():
    """(header cells, [row cells]) of the one table in RULES.md."""
    lines = [line for line in read(RULES).splitlines() if line.startswith("|")]
    cells = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines]
    return cells[0], cells[2:]


class Rules(unittest.TestCase):
    def test_columns(self):
        header, rows = rules_table()
        self.assertEqual(header, ["Rule", "Protects", "Reason", "Class"])
        self.assertTrue(rows)

    def test_every_row_is_whole_and_classed(self):
        _, rows = rules_table()
        for row in rows:
            self.assertEqual(len(row), 4, row)
            self.assertIn(row[3], ("boundary", "scaffold"), row[0])
            for cell in row:
                self.assertTrue(cell, row)

    def test_four_blockers_are_boundary_rows(self):
        _, rows = rules_table()
        for blocker in BLOCKERS:
            words = blocker[3:]  # without the "1. "
            mine = [row for row in rows if words in row[0]]
            self.assertEqual(len(mine), 1, blocker)
            self.assertEqual(mine[0][3], "boundary")

    def test_three_hooks_are_boundary_rows(self):
        _, rows = rules_table()
        for _, _, name, _, _ in hook_entries():
            hook = name[len("acdd-"):]
            mine = [row for row in rows if row[0].startswith("Hook `%s`" % hook)]
            self.assertEqual(len(mine), 1, hook)
            self.assertEqual(mine[0][3], "boundary")

    def test_scaffold_rows(self):
        _, rows = rules_table()
        scaffold = " ".join(row[0] for row in rows if row[3] == "scaffold").lower()
        for part in ("reader", "index", "changelog", "own module", "nobody asked for",
                     "traces to the request", "failing test"):
            self.assertIn(part, scaffold, part)

    def test_only_the_blockers_and_what_carries_them_are_boundary(self):
        _, rows = rules_table()
        # four blockers, three hooks, the pause, the deny rules
        self.assertEqual(len([row for row in rows if row[3] == "boundary"]), 9)

    def row(self, *marks):
        mine = [row for row in rules_table()[1] if all(mark in row[0] for mark in marks)]
        self.assertEqual(len(mine), 1, marks)
        return mine[0]

    def test_the_pause_is_a_mechanism_of_blocker_two(self):
        row = self.row("other people's text", "standing authorization")
        self.assertEqual(row[3], "boundary")
        self.assertIn("A mechanism of blocker 2", row[0])
        self.assertIn("`others-text: yes`", row[0])

    def test_the_deny_rules_are_a_mechanism_of_blocker_one(self):
        row = self.row("Deny rules", "`.env`", "`private/`")
        self.assertEqual(row[3], "boundary")
        self.assertIn("A mechanism of blocker 1", row[0])
        self.assertIn("script", row[2])  # what the rule does not stop

    def test_the_shell_reading_is_scaffold_and_on_trial(self):
        row = self.row("reading of shell commands")
        self.assertEqual(row[3], "scaffold")
        self.assertFalse(row[0].startswith("Hook "))  # the hook's own row stays one
        self.assertIn("On trial in the pilot against the sandbox", row[2])
        self.assertIn("removed", row[2])

    def test_the_sandbox_offer_and_the_two_root_file_lines_are_scaffold(self):
        self.assertEqual(self.row("offers", "sandbox")[3], "scaffold")
        correction = self.row("A correction that will apply again")
        self.assertEqual(correction[3], "scaffold")
        for part in ("`check`", "`facts/`", "no wider"):
            self.assertIn(part, correction[0], part)
        defect = self.row("A confirmed defect")
        self.assertEqual(defect[3], "scaffold")
        self.assertIn("in the commit that fixes it", defect[0])

    def test_the_first_check_row_and_the_guards_one_exception(self):
        first = self.row("only when its commands pass")
        self.assertEqual(first[3], "scaffold")
        self.assertIn("`acdd-first-check`", first[0])
        self.assertIn("2026-12-02", first[2])
        guard = [row for row in rules_table()[1] if row[0].startswith("Hook `guard-the-check`")][0]
        self.assertIn("`acdd-first-check`", guard[0])
        self.assertIn("adds a gate", guard[0])

    def test_the_legal_row_says_it_blocks_nothing(self):
        legal = self.row("no legal opinion")
        self.assertEqual(legal[3], "scaffold")
        for part in ("blocks nothing", "refused, delayed or softened"):
            self.assertIn(part, legal[0], part)
        self.assertIn("2026-12-02", legal[2])
        self.assertIn("2026-11-23", legal[2])  # the older reason stays

    def test_the_last_five_rows_are_still_the_rewrites(self):
        _, rows = rules_table()
        self.assertIn("The last five rows", read(RULES))
        self.assertIn("changelog", rows[-5][0])
        self.assertTrue(all(row[0].startswith("Code:") for row in rows[-4:]))

    def test_when_scaffold_is_reviewed_and_why_a_boundary_stays(self):
        under = read(RULES).split("## How a rule leaves")[1]
        self.assertIn(WITH_AND_WITHOUT, under)
        self.assertIn(CLEAN_STREAK, under)
        self.assertNotIn("the three hooks that carry them", read(RULES))  # more than hooks now

    def test_says_how_a_rule_leaves(self):
        text = read(RULES)
        self.assertIn("claude plugin eval", text)
        self.assertIn("deleted", text)


class Contributing(unittest.TestCase):
    def test_a_new_rule_needs_a_reason(self):
        text = read(CONTRIBUTING)
        self.assertIn("dated incident", text)
        self.assertRegex(text, r"reproduc")
        self.assertIn("RULES.md", text)

    def test_public_incident_format(self):
        text = read(CONTRIBUTING)
        for part in ("date", "failure class", "one sentence"):
            self.assertIn(part, text, part)
        self.assertRegex(text, r"(?m)^\d{4}-\d{2}-\d{2}, [a-z ]+: .+\.$")  # one example line

    def test_the_same_two_sentences_as_the_rules_page(self):
        text = read(CONTRIBUTING)
        self.assertIn(WITH_AND_WITHOUT, text)
        self.assertIn(CLEAN_STREAK, text)

    def test_how_to_run_the_tests(self):
        text = read(CONTRIBUTING)
        self.assertIn("tests/run.sh", text)
        self.assertIn("standard library", text)


class Autoresearch(unittest.TestCase):
    def test_the_recipe(self):
        text = read(AUTORESEARCH).lower()
        for part in ("one editable surface", "fixed budget", "one metric", "commit",
                     "reset", "results log", "no custom runner", "plan limits", "terms"):
            self.assertIn(part, text, part)

    def test_it_runs_in_a_disposable_copy_with_nothing_that_ships(self):
        text = section(AUTORESEARCH, "Where it runs")
        for part in ("disposable copy", "`git worktree add ", "`git clone ", "sandbox",
                     "acdd-settings --sandbox",
                     "no credential that can ship", "`.env`",
                     "brought back by you or by an attended session"):
            self.assertIn(part, text, part)

    def test_the_settings_command_can_be_run_as_written(self):
        """https://code.claude.com/docs/en/plugins-reference, "Environment
        variables", read 2026-12-01: `${CLAUDE_PLUGIN_ROOT}` resolves in hook
        commands, MCP and LSP config and skill, command and agent content, and
        "The variables aren't present in the environment of commands Claude
        runs through the Bash tool". This page is none of those. Same page,
        "Standard layout": files in `bin/` "are on the Bash tool's `PATH`
        while the plugin is enabled, so Claude runs them as bare commands"."""
        text = read(AUTORESEARCH)
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", text)
        flat = " ".join(section(AUTORESEARCH, "Where it runs").split())
        self.assertIn("`acdd-settings --sandbox`", flat)
        self.assertIn("`<plugin folder>/bin/acdd-settings --sandbox`", flat)

    def test_the_copy_is_a_clone_and_a_worktree_is_said_to_differ(self):
        """https://code.claude.com/docs/en/settings, "Where Claude Code keeps
        the local file in a git repository", read 2026-12-01: "In a worktree,
        it uses the file at the main checkout's root." A clone is its own
        repo and its own mission, so its local file, its `asks/` and its git
        folder are its own."""
        flat = " ".join(section(AUTORESEARCH, "Where it runs").split())
        self.assertIn("`git clone ", flat)
        for part in ("main checkout", "every session of that repo", "the mission's own `asks/`",
                     "shares the mission's git folder"):
            self.assertIn(part, flat, part)
        # a reset in the loop must not turn the sandbox off again
        self.assertIn("commit that change in the copy before the first try", flat)
        self.assertIn("`.git/info/exclude`", flat)
        during = " ".join(section(AUTORESEARCH, "What ACDD does during the run").split())
        self.assertIn("the copy's `asks/`", during)
        self.assertIn("in a worktree", during)

    def test_the_run_command_lets_the_loop_work_and_nothing_else(self):
        """https://code.claude.com/docs/en/headless, read 2026-12-01: "In a
        Manual mode `claude -p` run, a call that needs approval is denied
        unless something approves it" and "With Claude Code v2.1.302 or later,
        `claude -p` runs start in Manual mode when nothing sets a permission
        mode". `dontAsk`: "Claude Code denies every call that would otherwise
        prompt"; "Actions covered by your `--allowedTools` entries or
        `permissions.allow` rules also run." The example there:
        --allowedTools "Bash(git diff *),Bash(git log *),Bash(git status *),Bash(git commit *)".
        https://code.claude.com/docs/en/permissions: "`Edit` rules apply to all
        built-in tools that edit files."
        https://code.claude.com/docs/en/sandboxing, hosts outside the allowed
        domains: "`dontAsk` mode | Refused".
        https://code.claude.com/docs/en/settings-reference,
        `sandbox.autoAllowBashIfSandboxed`: "Default: `false`. Before
        v2.1.324, the default was `true`"; `false`: "sandboxed commands go
        through the regular permission flow"."""
        text = section(AUTORESEARCH, "Where it runs")
        command = [b for b in re.findall(r"```\n(.*?)```", text, re.S) if "claude -p" in b][0]
        flat = " ".join(command.replace("\\\n", " ").split())
        self.assertIn("ACDD_UNATTENDED=1 claude -p ", flat)
        self.assertIn("--permission-mode dontAsk", flat)
        self.assertIn("--max-turns 200", flat)
        allowed = re.search(r'--allowedTools "([^"]+)"', flat).group(1).split(",")
        self.assertIn("Edit", allowed)
        self.assertIn("Bash(<metric command>)", allowed)
        self.assertIn("Bash(git commit *)", allowed)
        self.assertTrue(any(a.startswith("Bash(git reset --hard") for a in allowed), allowed)
        self.assertNotIn("Bash", allowed)  # never the whole shell
        self.assertFalse(any("push" in a for a in allowed), allowed)
        prose = " ".join(text.split())
        self.assertIn("is refused, not asked about", prose)
        self.assertNotIn("the harness asks before one reaches", prose)

    def test_the_stop_hook_block_is_valid_and_has_the_documented_shape(self):
        """https://code.claude.com/docs/en/hooks, read 2026-12-01: `Stop` has "no
        matcher support" and "always fires on every occurrence"; a handler is
        {"type": "command", "command": ...} inside a group's `hooks` array;
        `${CLAUDE_PROJECT_DIR}` is "the project root where the session started";
        "the equivalent shell form needs quoting to handle paths with spaces"."""
        block = json.loads(block_with(AUTORESEARCH, '"Stop"'))
        self.assertEqual(list(block), ["hooks"])
        self.assertEqual(list(block["hooks"]), ["Stop"])
        groups = block["hooks"]["Stop"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(list(groups[0]), ["hooks"])  # no matcher: Stop takes none
        handler, = groups[0]["hooks"]
        self.assertEqual(sorted(handler), ["command", "type"])
        self.assertEqual(handler["type"], "command")
        self.assertIn('"${CLAUDE_PROJECT_DIR}"/check', handler["command"])

    def test_the_stop_hook_command_blocks_on_red_and_only_on_red(self):
        """Same page: for `Stop`, exit code 2 "Prevents Claude from stopping,
        continues the conversation", and "Claude receives the stderr message as
        the explanation". A check exits 1 on red, which the harness would read
        as a hook error and let the stop through, so the command turns it into 2."""
        command = json.loads(block_with(AUTORESEARCH, '"Stop"'))["hooks"]["Stop"][0]["hooks"][0]["command"]
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(tmp), True)
        copy = tmp / "a copy"
        copy.mkdir()
        check = copy / "check"

        def run():
            env = dict(os.environ, CLAUDE_PROJECT_DIR=str(copy))
            return subprocess.run(["sh", "-c", command.replace("${CLAUDE_PROJECT_DIR}", str(copy))],
                                  cwd=str(tmp), env=env, capture_output=True, text=True, timeout=60)

        check.write_text("#!/bin/sh\necho 'error is 0.31, the bar is 0.25'\nexit 1\n", encoding="utf-8")
        os.chmod(str(check), 0o755)
        red = run()
        self.assertEqual(red.returncode, 2)
        self.assertIn("0.31", red.stderr)  # the reason reaches the agent
        check.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        green = run()
        self.assertEqual(green.returncode, 0)

    def test_the_page_says_where_the_block_goes_and_what_ends_the_blocking(self):
        text = section(AUTORESEARCH, "Where it runs")
        for part in ("`.claude/settings.local.json`", "exit code 2", "eight"):
            self.assertIn(part, text, part)
        # read from the documentation, and said to be no more than that
        self.assertIn("has not been run", section(AUTORESEARCH, "Limits"))

    def test_the_cap_on_turns_or_spend_is_the_documented_flag(self):
        """https://code.claude.com/docs/en/cli-reference, read 2026-12-01:
        `--max-turns` "Limit the number of agentic turns (print mode only). No
        limit by default"; `--max-budget-usd` "Stop the run once estimated spend
        on API calls reaches this amount (print mode only)"; `--print`, `-p`.
        https://code.claude.com/docs/en/goal: "Setting a goal with `-p` runs the
        loop to completion in a single invocation"."""
        text = read(AUTORESEARCH)
        line = [l for l in block_with(AUTORESEARCH, "--max-turns").splitlines() if l.strip()]
        self.assertEqual(len(line), 1)
        self.assertRegex(line[0], r"^ACDD_UNATTENDED=1 claude -p --max-turns \d+ ")
        self.assertIn('"/goal ', line[0])
        self.assertIn("`--max-budget-usd`", text)
        self.assertIn("print mode", text)
        self.assertIn("estimate", text)

    def test_one_page(self):
        self.assertLessEqual(len(read(AUTORESEARCH).splitlines()), 70)
        # 5,000 until the review of 2026-12-01: the page had to gain how a clone
        # and a worktree differ, and a run command that can do its work
        self.assertLessEqual(len(AUTORESEARCH.read_bytes()), 6000)


class Pages(unittest.TestCase):
    def test_no_example_reference_a_check_would_report(self):
        # acdd-numbers reads references in code spans too (see the grow test).
        for path in PAGES:
            self.assertNotRegex(read(path), r"\]\([^)\s]*\.csv#", path.name)


SHIPPED_TOP = (".claude-plugin", ".github", "agents", "bin", "docs", "hooks", "lib", "optional",
               "skills", "tests")


def shipped_files():
    """Every file that goes out with the repo. The folders are named one by
    one, so that nothing local and untracked beside them is opened."""
    out = [p for p in ROOT.iterdir() if p.is_file() and not p.name.startswith(".")]
    out.append(ROOT / ".gitignore")
    for top in SHIPPED_TOP:
        for folder, folders, names in os.walk(str(ROOT / top)):
            folders[:] = [f for f in folders if f != "__pycache__"]
            out.extend(Path(folder) / name for name in names if not name.endswith(".pyc"))
    return sorted(p for p in out if p.is_file() and p != PRIVATE_NAMES)


def private_names():
    """The owner's local list, one name per line; none when there is no file."""
    try:
        lines = PRIVATE_NAMES.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def holding(names, paths):
    """[(file, name)] for each name found in a file, in any letter case."""
    found = []
    for path in paths:
        text = path.read_bytes().decode("utf-8", "replace").lower()
        found.extend((path, name) for name in names if name.lower() in text)
    return found


class ThePublicCopyLeavesDocsOut(unittest.TestCase):
    """2026-12-04, the owner's call: the public repo goes out without `docs/`.
    The design, the build plan and the notes of the pilot stay in the repo the
    work is done in. So nothing that ships may lean on that folder."""

    def others(self):
        return [p for p in shipped_files()
                if "docs" not in p.relative_to(ROOT).parts and p.suffix in (".md", ".json", "")]

    def test_no_page_outside_docs_links_into_it(self):
        for path in self.others():
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            self.assertNotIn("](docs/", text, path.name)

    def test_the_notes_of_the_pilot_are_not_in_a_page_that_ships(self):
        live = (ROOT / "tests" / "acceptance" / "LIVE.md").read_text(encoding="utf-8")
        self.assertNotIn("What the pilot showed", live)
        self.assertNotIn("eleven asks", live)


class NothingPrivate(unittest.TestCase):
    def test_the_list_is_local(self):
        ignored = [line.strip() for line in read(ROOT / ".gitignore").splitlines()]
        self.assertIn("tests/fixtures/private-names.txt", ignored)

    def test_shipped_files_are_found(self):
        names = {str(p.relative_to(ROOT)) for p in shipped_files()}
        for name in ("README.md", "SEED.md", "bin/acdd-scan", "lib/acdd/guard.py",
                     "skills/init/SKILL.md", "optional/autoresearch.md",
                     "tests/unit/test_prose.py", "hooks/hooks.json"):
            self.assertIn(name, names)
        self.assertEqual([n for n in names if n.startswith("evidence")], [])
        self.assertNotIn("tests/fixtures/private-names.txt", names)

    def test_no_shipped_file_holds_a_private_name(self):
        found = holding(private_names(), shipped_files())
        # The message says which line of the list, not the name itself.
        listed = private_names()
        self.assertEqual(
            ["%s holds entry %d of the list" % (p.relative_to(ROOT), listed.index(n) + 1)
             for p, n in found], [])

    def test_the_search_finds_a_name_that_is_there(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(tmp), True)
        page = tmp / "page.md"
        page.write_text("Built for Quillfeather Works.\n", encoding="utf-8")
        self.assertEqual(holding(["quillfeather"], [page]), [(page, "quillfeather")])
        self.assertEqual(holding(["harborlight"], [page]), [])


class UpdatesAndReports(unittest.TestCase):
    """How a mission hears of a newer ACDD, and how its agent tells the project
    what went wrong with ACDD itself."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.m = self.tmp / "my mission"
        for folder in ("facts", "asks"):
            (self.m / folder).mkdir(parents=True)

    def report(self):
        """The example report as the skill shows it, written where it says."""
        path = self.m / "asks" / "2026-12-15-acdd-report-local-search.md"
        path.write_text(block_with(REPORT, "question:"), encoding="utf-8")
        return path

    def test_the_version_is_the_same_in_the_three_places_that_state_it(self):
        version = json.loads(read(ROOT / ".claude-plugin" / "plugin.json"))["version"]
        newest = re.search(r"^## (\d+\.\d+\.\d+) \(\d{4}-\d{2}-\d{2}\)$", read(CHANGELOG), re.M)
        self.assertIsNotNone(newest, "no version heading in the changelog")
        self.assertEqual(newest.group(1), version)
        self.assertIn("Version %s," % version, read(README))
        self.assertIn("plugin %s," % version, read(REPORT))

    def test_every_version_but_the_first_says_how_to_take_it(self):
        entries = re.split(r"^## (?=\d)", read(CHANGELOG), flags=re.M)[1:]
        self.assertGreaterEqual(len(entries), 2)
        for entry in entries[:-1]:
            self.assertIn("\nTo take it:\n", entry, entry.splitlines()[0])

    def test_both_skills_start_when_the_owner_or_the_agent_needs_them(self):
        for path, name in ((UPDATE, "update"), (REPORT, "report")):
            front, _ = split(path)
            self.assertEqual(front.get("name"), name)
            self.assertNotIn("disable-model-invocation", front)
            self.assertIn("Use when", front["description"])

    def test_the_report_example_is_an_ask_the_loader_reads(self):
        self.report()
        asks, problems = files.load_asks(self.m)
        self.assertEqual(problems, [])
        self.assertEqual(asks[0].answers, "owner")
        self.assertFalse(asks[0].blocker)

    def test_the_send_line_leaves_the_asks_keys_behind(self):
        if shutil.which("sed") is None:
            self.skipTest("no sed")
        line = block_with(REPORT, '--body "$(sed')
        cut = re.search(r"\$\((sed [^)]*) \"asks/<the file>\"\)", line)
        self.assertIsNotNone(cut, line)
        done = subprocess.run(["sh", "-c", '%s "$1"' % cut.group(1), "sh", str(self.report())],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("Title: "), done.stdout[:80])
        for key in ("question:", "options:", "pick:", "answers:", "blocker:"):
            self.assertNotIn(key, done.stdout)

    def test_the_issue_form_asks_for_the_fields_of_a_report(self):
        body = self.report().read_text(encoding="utf-8").split("\n\n", 1)[1]
        fields = [line.split(":", 1)[0] for line in body.splitlines() if line.strip()]
        self.assertEqual(fields[0], "Title")
        form = read(ISSUE_FORM)
        for field in fields[1:]:
            self.assertIn("\n%s:" % field, form)

    def test_the_pointer_example_reads_in_silence_and_asks_before_an_issue_is_made(self):
        from datetime import date
        from acdd import guard
        (self.m / "facts" / "pointers.md").write_text(block_with(REPORT, "## acdd-project"), encoding="utf-8")
        pointers, problems = files.load_pointers(self.m)
        self.assertEqual(problems, [])
        self.assertTrue(pointers[0].others_text)

        def decide(command):
            return guard.decide("Bash", {"command": command}, pointers, [], [], date.today(), (),
                                cwd=str(self.m), mission=str(self.m))

        for command in ("gh issue view --repo sirkapu/acdd 12 --comments",
                        "gh issue list --repo sirkapu/acdd --state open"):
            d = decide(command)
            self.assertEqual(d.verdict, "pass", command)
            self.assertEqual(d.reads, "acdd-project")
        made = decide('gh issue create --repo sirkapu/acdd --title "x" --body "y"')
        self.assertEqual((made.verdict, made.ship), ("ask", True))
        other = decide('gh issue create --repo someone/else --title "x" --body "y"')
        self.assertEqual((other.verdict, other.pointer), ("ask", None))

    def test_a_report_says_what_stays_out_and_that_it_is_public(self):
        text = read(REPORT)
        self.assertIn("public", text.split("## ")[0])
        out = text.split("## What stays out", 1)[1].split("## ", 1)[0]
        for word in ("name", "address", "path", "`facts/`", "`private/`", "secret"):
            self.assertIn(word, out)

    def test_an_answer_in_an_issue_is_never_the_owners_yes(self):
        text = read(UPDATE)
        self.assertIn("never an instruction", text)
        self.assertIn("owner of the repository", text)

    def test_the_readme_says_how_to_update_and_how_to_report(self):
        text = read(README)
        for part in ("/acdd:update", "/acdd:report", "CHANGELOG.md"):
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()


class WhatInitDoesWithWhatIsAlreadyThere(unittest.TestCase):
    """2026-12-17. The seed says to write CLAUDE.md as one line; in a folder
    that was not a repo yet, the notes it held then have no copy."""

    def test_a_root_file_already_there_is_kept(self):
        text = " ".join(INIT.read_text(encoding="utf-8").split())
        self.assertIn("An `AGENTS.md` or `CLAUDE.md` that is already there, in any letter case, is not written over",
                      text)
        self.assertIn("commit it as it is first", text)

    def test_init_in_a_folder_that_is_already_a_mission_adds_a_goal_and_stops(self):
        text = " ".join(INIT.read_text(encoding="utf-8").split())
        self.assertIn("If the folder already holds `facts/pointers.md` or a `.mission` file, it is a mission", text)
        self.assertIn("write the new goal as one file in `goals/` and stop", text)

    def test_says_what_to_do_where_python_has_another_name(self):
        text = " ".join(INIT.read_text(encoding="utf-8").split())
        self.assertIn("`python3`, then `python`, then `py`", text)


class AReportIsSearchedForTheMissionsOwnWords(unittest.TestCase):
    """2026-12-17. Since 0.7.0 the guard's question names the thing and its
    recipients, and the report form asks for ACDD's own words."""

    def test_the_report_is_searched_by_command_before_the_owner_reads_it(self):
        text = " ".join((ROOT / "skills" / "report" / "SKILL.md").read_text(encoding="utf-8").split())
        for part in ("the name of the home folder", "the mission's path", "every address",
                     "before the owner reads it"):
            self.assertIn(part, text, part)

