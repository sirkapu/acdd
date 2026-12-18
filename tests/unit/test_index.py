import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from acdd import index  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "bodyfat"
STATUS = ROOT / "bin" / "acdd-status"
TODAY = date(2026, 12, 1)
GIT = shutil.which("git")

POINTERS = """## mail
what: the owner's mailbox
reach: tool:mcp__mail__*
say: tool:mcp__mail__send*
"""

GOAL = """target: body fat at 15%
deadline: 2027-05-25
know: data log/body.csv bodyfat_pct
"""


def section(text, title):
    """The lines under `title`, or None when the section is not there."""
    lines = text.split("\n")
    if title not in lines:
        return None
    out = []
    for line in lines[lines.index(title) + 1:]:
        if not line.strip():
            break
        out.append(line)
    return out


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        # a space in the path, on purpose: every mission path may have one
        self.m = self.tmp / "my mission"
        (self.m / "facts").mkdir(parents=True)
        self.put("facts/pointers.md", POINTERS)

    def put(self, rel, text):
        p = self.m / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def git(self, *args):
        done = subprocess.run(
            ["git", "-C", str(self.m), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        return done.stdout.decode("utf-8", "replace").strip()

    def build(self):
        return index.build(self.m, TODAY)


class FixtureIndex(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # copied out of the repo, so git-derived lines do not depend on this repo's history
        self.m = Path(tmp.name).resolve() / "body fat"
        shutil.copytree(FIXTURE, self.m)
        self.text = index.build(self.m, TODAY)

    def test_asks_line(self):
        self.assertEqual(section(self.text, "ASKS"), [
            "- 2026-11-26-gym-or-home — Train at a gym or at home? — "
            "pick: at home with dumbbells — answers: owner",
        ])

    def test_goals_line(self):
        self.assertEqual(section(self.text, "GOALS"), [
            "- 2026-11-25-body-fat-15 — body fat at 15% — due 2027-05-25 (175 days left) — "
            "27.0 on 2026-11-25",
        ])

    def test_facts_are_the_file_names(self):
        self.assertEqual(section(self.text, "FACTS"), ["- knee-no-running"])

    def test_empty_sections_are_left_out(self):
        for title in ("UNSETTLED", "PROBLEMS", "CHECK", "DEBT"):
            self.assertIsNone(section(self.text, title), title)

    def test_sections_come_in_order(self):
        places = [self.text.index("\n%s\n" % t) for t in ("GUARD", "ASKS", "GOALS", "FACTS")]
        self.assertEqual(places, sorted(places))

    def test_the_guard_section_says_what_asks_and_what_the_agent_says_first(self):
        lines = section(self.text, "GUARD")
        self.assertEqual(len(lines), 2)
        self.assertIn("pass with no question", lines[0])
        for part in ("other people will see", "goes public", "moves money", "deletes"):
            self.assertIn(part, lines[0], part)
        self.assertIn("in the owner's language", lines[1])
        self.assertIn("needs no pointer", lines[0])

    def test_first_line_names_the_index_and_the_day(self):
        first = self.text.split("\n")[0]
        self.assertTrue(first.startswith("ACDD index"), first)
        self.assertIn("2026-12-01", first)


class Goals(Base):
    def test_latest_row_is_by_date_not_by_position(self):
        self.put("goals/2026-11-25-body-fat-15.md", GOAL)
        self.put("log/body.csv",
                 "date,weight_kg,bodyfat_pct,method\n"
                 "2026-11-25,94.0,27.0,scale\n"
                 "2026-11-29,93.1,26.4,scale\n"
                 "2026-11-27,93.6,26.8,scale\n")
        self.assertEqual(section(self.build(), "GOALS"), [
            "- 2026-11-25-body-fat-15 — body fat at 15% — due 2027-05-25 (175 days left) — "
            "26.4 on 2026-11-29",
        ])

    def test_closed_goal_is_absent(self):
        self.put("goals/2026-11-25-body-fat-15.md", GOAL + "result: 15.2\nclosed: 2026-11-30\n")
        self.assertIsNone(section(self.build(), "GOALS"))

    def test_late_goal_says_days_late(self):
        self.put("goals/2026-10-01-old.md", "target: walk daily\ndeadline: 2026-11-28\nknow: owner\n")
        self.assertEqual(section(self.build(), "GOALS"), [
            "- 2026-10-01-old — walk daily — due 2026-11-28 (3 days late) — closes on the owner's word",
        ])

    def test_one_day_is_singular(self):
        self.put("goals/2026-10-01-old.md", "target: walk daily\ndeadline: 2026-12-02\nknow: owner\n")
        self.assertIn("(1 day left)", self.build())

    def test_goal_with_no_deadline_is_still_listed(self):
        self.put("goals/2026-10-01-old.md", "target: walk daily\nknow: owner\n")
        text = self.build()
        self.assertEqual(len(section(text, "GOALS")), 1)
        self.assertIn("no deadline", section(text, "GOALS")[0])
        self.assertIn("goals/2026-10-01-old.md: no 'deadline' line", section(text, "PROBLEMS")[0])

    def test_data_file_missing_or_without_the_column(self):
        self.put("goals/2026-11-25-body-fat-15.md", GOAL)
        self.assertIn("no log/body.csv yet", section(self.build(), "GOALS")[0])
        self.put("log/body.csv", "date,weight_kg\n2026-11-25,94.0\n")
        self.assertIn("no column bodyfat_pct in log/body.csv", section(self.build(), "GOALS")[0])
        self.put("log/body.csv", "date,bodyfat_pct\n")
        self.assertIn("no measurement yet", section(self.build(), "GOALS")[0])

    def test_data_file_that_is_not_text_does_not_break_the_index(self):
        self.put("goals/2026-11-25-body-fat-15.md", GOAL)
        (self.m / "log").mkdir()
        (self.m / "log" / "body.csv").write_bytes(b"\xff\xfe\x00\x00date,bodyfat_pct\n\x00")
        self.assertEqual(len(section(self.build(), "GOALS")), 1)

    def test_cmd_goal_names_its_command_and_does_not_run_it(self):
        marker = self.m / "ran"
        self.put("goals/2026-11-25-site.md",
                 "target: site is up\ndeadline: 2027-01-01\nknow: cmd touch ran\n")
        line = section(self.build(), "GOALS")[0]
        self.assertTrue(line.endswith("known by running: touch ran"), line)
        self.assertFalse(marker.exists())


class Asks(Base):
    def ask(self, day, slug, blocker="no"):
        self.put("asks/%s-%s.md" % (day, slug),
                 "question: %s?\npick: yes\ndate: %s\nblocker: %s\n" % (slug, day, blocker))

    def test_blocker_first_then_newest(self):
        self.ask("2026-11-20", "old")
        self.ask("2026-11-28", "new")
        self.ask("2026-11-10", "stuck", blocker="yes")
        self.ask("2026-11-24", "middle")
        slugs = [line.split(" — ")[0] for line in section(self.build(), "ASKS")]
        self.assertEqual(slugs, ["- 2026-11-10-stuck", "- 2026-11-28-new",
                                 "- 2026-11-24-middle", "- 2026-11-20-old"])

    def test_blocker_is_marked(self):
        self.ask("2026-11-10", "stuck", blocker="yes")
        self.ask("2026-11-28", "new")
        lines = section(self.build(), "ASKS")
        self.assertTrue(lines[0].endswith(" — blocker"), lines[0])
        self.assertNotIn("blocker", lines[1])

    def test_ten_lines_then_how_many_more(self):
        for n in range(1, 14):
            self.ask("2026-11-%02d" % n, "q%d" % n)
        lines = section(self.build(), "ASKS")
        self.assertEqual(len(lines), 11)
        self.assertEqual(lines[-1], "+3 more")
        self.assertTrue(lines[0].startswith("- 2026-11-13-q13"), lines[0])

    def test_text_with_line_breaks_stays_on_one_line(self):
        self.put("facts/a\nGOALS\n- fake.md", "x")
        text = self.build()
        self.assertIsNone(section(text, "GOALS"))
        self.assertEqual(len(section(text, "FACTS")), 1)


class Facts(Base):
    def test_the_four_guard_files_are_left_out(self):
        for name in ("authorizations.md", "people.md", "models.md", "knee-no-running.md",
                     "protein-target.md"):
            self.put("facts/" + name, "")
        self.assertEqual(section(self.build(), "FACTS"), ["- knee-no-running", "- protein-target"])

    def test_400_facts_stay_under_the_cap(self):
        for n in range(400):
            self.put("facts/a-fact-with-a-fairly-long-name-number-%03d.md" % n, "x")
        text = self.build()
        self.assertLessEqual(len(text), 10000)
        self.assertGreater(len(text), 9000)
        self.assertEqual(text.split("\n")[-1], index.CUT)

    def test_the_cut_line_names_what_the_agent_can_run(self):
        # the agent reads this first, and it cannot type the owner's command
        self.assertLess(index.CUT.index("run acdd-status"), index.CUT.index("/acdd:status"))
        self.assertIn("owner", index.CUT)

    def test_short_index_has_no_cut_line(self):
        self.assertNotIn("index cut", self.build())


class Problems(Base):
    def test_unreadable_pointer_line_is_named_with_its_line(self):
        self.put("facts/pointers.md", POINTERS + "this is not a key value line\n")
        self.assertEqual(section(self.build(), "PROBLEMS"),
                         ["- facts/pointers.md:5: not a 'key: value' line"])

    def test_problems_come_before_asks(self):
        self.put("facts/pointers.md", POINTERS + "nonsense\n")
        self.put("asks/2026-11-26-a.md", "question: a?\n")
        text = self.build()
        self.assertLess(text.index("\nPROBLEMS\n"), text.index("\nASKS\n"))

    def test_goals_that_cannot_be_listed_is_a_problem_not_a_crash(self):
        self.put("goals", "a file where the folder should be")
        lines = section(self.build(), "PROBLEMS")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("- goals/: cannot be listed"), lines[0])


class NoGit(Base):
    def test_folder_that_is_not_a_repo(self):
        self.put("goals/2026-11-25-body-fat-15.md", GOAL)
        self.put("notes.md", "DEBT: this is not counted, the folder is not a repo\n")
        text = self.build()
        for title in ("UNSETTLED", "CHECK", "DEBT"):
            self.assertIsNone(section(text, title), title)
        self.assertEqual(len(section(text, "GOALS")), 1)

    def test_git_missing_altogether(self):
        old = os.environ.get("PATH", "")
        os.environ["PATH"] = str(self.tmp / "nowhere")
        try:
            text = self.build()
        finally:
            os.environ["PATH"] = old
        self.assertTrue(text.startswith("ACDD index"))
        self.assertIsNone(section(text, "CHECK"))


@unittest.skipUnless(GIT, "git is not installed")
class WithGit(Base):
    def setUp(self):
        super().setUp()
        self.git("init", "-q")

    def test_repo_with_no_commits(self):
        self.put("goals/2026-11-25-body-fat-15.md", GOAL)
        text = self.build()
        self.assertIsNone(section(text, "UNSETTLED"))
        self.assertIsNone(section(text, "DEBT"))
        self.assertEqual(section(text, "CHECK"), ["- no check yet"])
        self.assertEqual(len(section(text, "GOALS")), 1)

    def test_intent_with_no_receipt_is_unsettled_and_first(self):
        self.put("asks/2026-11-26-a.md", "question: a?\n")
        self.git("commit", "-q", "--allow-empty", "-m", "Pay the gym\n\nIntent: bank pay 40 to the gym")
        sha = self.git("rev-parse", "HEAD")
        text = self.build()
        lines = section(text, "UNSETTLED")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("- %s — bank pay 40 to the gym" % sha[:7]), lines[0])
        self.assertLess(text.index("\nUNSETTLED\n"), text.index("\nASKS\n"))

    def test_receipt_settles_the_intent(self):
        self.git("commit", "-q", "--allow-empty", "-m", "Pay the gym\n\nIntent: bank pay 40 to the gym")
        paid = self.git("rev-parse", "--short", "HEAD")
        self.git("commit", "-q", "--allow-empty", "-m", "Enter the form\n\nIntent: site submit the form")
        self.git("commit", "-q", "--allow-empty", "-m",
                 "Gym paid\n\nReceipt-for: %s bank reference 7781" % paid)
        lines = section(self.build(), "UNSETTLED")
        self.assertEqual(len(lines), 1)
        self.assertIn("site submit the form", lines[0])

    def test_debt_counts_lines_in_tracked_files_only(self):
        self.put("plan.md", "one\nDEBT: weigh-in missed\ntwo\nDEBT: no photo\n")
        self.put("sub dir/more.md", "DEBT: third\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "notes")
        self.put("untracked.md", "DEBT: not tracked\n")
        self.assertEqual(section(self.build(), "DEBT"), ["- 3 lines marked DEBT: in tracked files"])

    def test_no_debt_no_section(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")
        self.assertIsNone(section(self.build(), "DEBT"))

    def test_cached_check_and_its_age(self):
        cache = self.m / ".git" / "acdd" / "check.json"
        cache.parent.mkdir()
        cache.write_text(json.dumps({"result": "fail", "at": "2026-11-28T09:30:00", "detail": "exit 1"}))
        self.assertEqual(section(self.build(), "CHECK"), ["- fail (exit 1), run 3 days ago"])
        cache.write_text(json.dumps({"result": "pass", "at": "2026-12-01T09:30:00"}))
        self.assertEqual(section(self.build(), "CHECK"), ["- pass, run today"])

    def test_cached_check_that_cannot_be_read(self):
        cache = self.m / ".git" / "acdd" / "check.json"
        cache.parent.mkdir()
        cache.write_text("{not json")
        self.assertEqual(section(self.build(), "CHECK"), ["- the cached result cannot be read"])


class StatusBase(Base):
    def run_status(self, *args, cwd=None, stdin="", script=STATUS, env=None):
        done = subprocess.run([sys.executable, str(script), *args], cwd=str(cwd or self.m),
                              input=stdin.encode("utf-8"), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")

    def context(self, out):
        payload = json.loads(out)
        inner = payload["hookSpecificOutput"]
        self.assertEqual(inner["hookEventName"], "SessionStart")
        self.assertEqual(set(payload), {"hookSpecificOutput"})
        return inner["additionalContext"]


class Status(StatusBase):
    def test_no_flag_prints_the_index(self):
        self.put("asks/2026-11-26-a.md", "question: a?\npick: b\n")
        code, out, _ = self.run_status()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("ACDD index"), out)
        self.assertIn("- 2026-11-26-a — a? — pick: b — answers: owner", out.split("\n"))

    def test_no_flag_outside_a_mission_says_so(self):
        code, out, _ = self.run_status(cwd=self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("No mission", out)

    def test_hook_prints_session_start_json(self):
        self.put("asks/2026-11-26-a.md", "question: a?\npick: b\n")
        code, out, _ = self.run_status("--hook")
        self.assertEqual(code, 0)
        text = self.context(out)
        self.assertTrue(text.startswith("ACDD index"), text)
        self.assertIn("2026-11-26-a", text)
        self.assertLessEqual(len(text), 10000)

    def test_hook_outside_a_mission_prints_nothing(self):
        code, out, err = self.run_status("--hook", cwd=self.tmp, stdin=json.dumps({"cwd": str(self.tmp)}))
        self.assertEqual((code, out, err), (0, "", ""))

    def test_hook_takes_the_folder_from_its_input(self):
        code, out, _ = self.run_status("--hook", cwd=self.tmp, stdin=json.dumps({"cwd": str(self.m)}))
        self.assertEqual(code, 0)
        self.assertIn(str(self.m), self.context(out))

    def test_hook_with_input_that_is_not_json_still_works(self):
        code, out, _ = self.run_status("--hook", stdin="not json")
        self.assertEqual(code, 0)
        self.assertTrue(self.context(out).startswith("ACDD index"))

    def test_session_started_in_a_sub_folder(self):
        sub = self.m / "log" / "deep er"
        sub.mkdir(parents=True)
        code, out, _ = self.run_status("--hook", cwd=sub)
        self.assertEqual(code, 0)
        self.assertIn(str(self.m), self.context(out))

    def test_hook_with_goals_that_cannot_be_listed_names_the_problem(self):
        # the loaders report this instead of raising, so the index is still built
        self.put("goals", "a file where the folder should be")
        code, out, _ = self.run_status("--hook")
        self.assertEqual(code, 0)
        self.assertIn("- goals/: cannot be listed", self.context(out))

    def test_hook_when_the_index_cannot_be_built(self):
        # a copy of the plugin whose index module is broken
        plugin = self.tmp / "broken plugin"
        (plugin / "bin").mkdir(parents=True)
        shutil.copy(STATUS, plugin / "bin" / "acdd-status")
        shutil.copytree(ROOT / "lib" / "acdd", plugin / "lib" / "acdd",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (plugin / "lib" / "acdd" / "index.py").write_text(
            "def build(m, today, session=None):\n    raise RuntimeError('boom')\n", encoding="utf-8")
        code, out, _ = self.run_status("--hook", script=plugin / "bin" / "acdd-status")
        self.assertEqual(code, 0)
        self.assertEqual(
            self.context(out),
            "ACDD: the index could not be built (boom). The guards may not be running; "
            "say so before any outward action.")

    def test_hook_when_the_library_is_missing(self):
        plugin = self.tmp / "half plugin"
        (plugin / "bin").mkdir(parents=True)
        shutil.copy(STATUS, plugin / "bin" / "acdd-status")
        code, out, _ = self.run_status("--hook", script=plugin / "bin" / "acdd-status")
        self.assertEqual(code, 0)
        self.assertIn("ACDD: the index could not be built (", self.context(out))

    def test_hook_does_not_run_proofs_or_the_check(self):
        self.put("facts/pointers.md", POINTERS + "proof: touch proof-ran\n")
        self.put("check", "#!/bin/sh\ntouch check-ran\n")
        os.chmod(str(self.m / "check"), 0o755)
        code, _, _ = self.run_status("--hook", "--live")
        self.assertEqual(code, 0)
        self.assertFalse((self.m / "proof-ran").exists())
        self.assertFalse((self.m / "check-ran").exists())


@unittest.skipUnless(GIT, "git is not installed")
class Live(StatusBase):
    def setUp(self):
        super().setUp()
        self.git("init", "-q")

    def check(self, body):
        self.put("check", "#!/bin/sh\n%s\n" % body)
        os.chmod(str(self.m / "check"), 0o755)

    def test_live_runs_proofs_and_the_check_and_caches_the_result(self):
        self.put("facts/pointers.md",
                 POINTERS + "proof: true\n\n## scale\nwhat: the bathroom scale\nproof: exit 3\n")
        self.check("exit 0")
        code, out, _ = self.run_status("--live")
        self.assertEqual(code, 0)
        self.assertEqual(section(out, "LIVE"),
                         ["- proof mail: pass", "- proof scale: fail (exit 3)", "- check: pass"])
        self.assertEqual(section(out, "CHECK"), ["- pass, run today"])
        cached = json.loads((self.m / ".git" / "acdd" / "check.json").read_text())
        self.assertEqual(cached["result"], "pass")

    def test_live_with_a_red_check(self):
        self.check("exit 1")
        code, out, _ = self.run_status("--live")
        self.assertEqual(code, 0)
        self.assertEqual(section(out, "LIVE"), ["- check: fail (exit 1)"])
        self.assertEqual(section(out, "CHECK"), ["- fail (exit 1), run today"])

    def test_live_with_no_check_file(self):
        code, out, _ = self.run_status("--live")
        self.assertEqual(code, 0)
        self.assertEqual(section(out, "LIVE"), ["- check: no check file"])
        self.assertEqual(section(out, "CHECK"), ["- no check yet"])
        self.assertFalse((self.m / ".git" / "acdd" / "check.json").exists())

    def test_check_that_is_not_executable_is_run_with_sh(self):
        self.put("check", "exit 0\n")
        code, out, _ = self.run_status("--live")
        self.assertEqual(section(out, "LIVE"), ["- check: pass"])

    def test_plain_status_does_not_run_the_check(self):
        self.check("touch check-ran")
        self.run_status()
        self.assertFalse((self.m / "check-ran").exists())


RULES_TEXT = ("You are my fat-loss coach.\n\nFour things block. Nothing else does.\n"
              "1. A secret in a tracked file or in anything about to leave.\n")


@unittest.skipUnless(GIT, "git is not installed")
class LinkedWorkRepo(StatusBase):
    """A session started in a work repo that a .mission line ties to the mission."""

    def setUp(self):
        super().setUp()
        self.put("AGENTS.md", RULES_TEXT)
        self.put("asks/2026-11-26-a.md", "question: a?\n")
        self.work = self.tmp / "work repo"
        (self.work / "src").mkdir(parents=True)
        self.wgit("init", "-q")
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")

    def wgit(self, *args):
        done = subprocess.run(
            ["git", "-C", str(self.work), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        return done.stdout.decode("utf-8", "replace").strip()

    def test_the_missions_rules_come_right_after_the_title(self):
        text = index.build(self.m, TODAY, self.work / "src")
        lines = text.split("\n")
        self.assertTrue(lines[0].startswith("ACDD index"), lines[0])
        self.assertEqual(lines[1:3], ["", "RULES"])
        self.assertIn("You are my fat-loss coach.", lines)
        self.assertIn("1. A secret in a tracked file or in anything about to leave.", lines)
        self.assertIn(str(self.m / "AGENTS.md"), text)
        self.assertLess(text.index("\nRULES\n"), text.index("\nASKS\n"))

    def test_no_rules_section_for_a_session_inside_the_mission(self):
        (self.m / "log").mkdir()
        for session in (None, self.m, self.m / "log"):
            text = index.build(self.m, TODAY, session) if session else index.build(self.m, TODAY)
            self.assertNotIn("RULES", text.split("\n"))

    def test_long_rules_are_cut_and_name_where_the_rest_is(self):
        self.put("AGENTS.md", "".join("rule %04d: keep this in mind\n" % n for n in range(600)))
        text = index.build(self.m, TODAY, self.work)
        self.assertLessEqual(len(text), index.LIMIT)
        self.assertIn("rule 0000: keep this in mind", text)
        self.assertNotIn("rule 0599", text)
        self.assertIn("the rest is in %s" % (self.m / "AGENTS.md"), text)
        rules = text[text.index("\nRULES\n"):text.index("\nGUARD\n")]
        self.assertLessEqual(len(rules), index.RULES_SHARE + 400)
        self.assertEqual(len(section(text, "ASKS")), 1)  # the index itself still fits

    def test_a_mission_with_no_root_file_says_so(self):
        (self.m / "AGENTS.md").unlink()
        text = index.build(self.m, TODAY, self.work)
        rules = "\n".join(section(text, "RULES"))
        self.assertIn("no AGENTS.md", rules)
        self.assertIn(str(self.work), rules)
        self.assertIn(str(self.m), rules)

    def test_a_work_repo_with_its_own_root_file_gets_no_rules_section(self):
        # the harness loads that file itself; the seed keeps it in the work repo
        (self.work / "AGENTS.md").write_text(RULES_TEXT, encoding="utf-8")
        for session in (self.work, self.work / "src"):
            for has_mission_file in (True, False):
                if not has_mission_file:
                    (self.m / "AGENTS.md").unlink()
                text = index.build(self.m, TODAY, session)
                self.assertNotIn("RULES", text.split("\n"), session)
                self.assertNotIn("not loaded", text)
                self.assertEqual(len(section(text, "ASKS")), 1)
                self.put("AGENTS.md", RULES_TEXT)

    def test_hook_from_a_work_repo_with_its_own_root_file(self):
        (self.work / "AGENTS.md").write_text(RULES_TEXT, encoding="utf-8")
        code, out, _ = self.run_status("--hook", cwd=self.work / "src")
        self.assertEqual(code, 0)
        text = self.context(out)
        self.assertNotIn("RULES", text.split("\n"))
        self.assertEqual(len(section(text, "ASKS")), 1)

    def test_unsettled_and_debt_of_the_work_repo_are_shown(self):
        (self.work / "src" / "pay.py").write_text("x = 1  # DEBT: no retry yet\n", encoding="utf-8")
        self.wgit("add", "-A")
        self.wgit("commit", "-q", "-m", "Charge the card\n\nIntent: bank charge order 17")
        sha = self.wgit("rev-parse", "HEAD")
        text = index.build(self.m, TODAY, self.work / "src")
        unsettled = section(text, "UNSETTLED")
        self.assertEqual(len(unsettled), 1)
        self.assertTrue(unsettled[0].startswith("- %s — bank charge order 17" % sha[:7]), unsettled[0])
        debt = section(text, "DEBT")
        self.assertEqual(len(debt), 1)
        self.assertIn("1 line marked DEBT:", debt[0])
        self.assertIn(str(self.work), debt[0])
        # from inside the mission the work repo is not looked at
        self.assertIsNone(section(index.build(self.m, TODAY), "UNSETTLED"))

    def test_hook_from_the_work_repo_carries_rules_and_index(self):
        code, out, _ = self.run_status("--hook", cwd=self.work / "src")
        self.assertEqual(code, 0)
        text = self.context(out)
        self.assertIn("You are my fat-loss coach.", text)
        self.assertEqual(len(section(text, "ASKS")), 1)

    def test_hook_when_the_mission_folder_is_gone_says_so(self):
        gone = self.tmp / "not mounted"
        (self.work / ".mission").write_text(str(gone) + "\n", encoding="utf-8")
        code, out, _ = self.run_status("--hook", cwd=self.work / "src")
        self.assertEqual(code, 0)
        text = self.context(out)
        # the guards do run here, and block: the text says that and not "may not be running"
        self.assertIn("ACDD: this folder is tied to a mission that cannot be read", text)
        self.assertIn(str(gone), text)
        self.assertIn("the two guards block", text)
        self.assertNotIn("may not be running", text)
        code, out, err = self.run_status(cwd=self.work)
        self.assertEqual(code, 1)
        self.assertIn(str(gone), out + err)
        self.assertNotIn("Traceback", out + err)

    def test_live_also_runs_and_caches_the_work_repos_check(self):
        (self.work / "check").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        os.chmod(str(self.work / "check"), 0o755)
        code, out, _ = self.run_status("--live", cwd=self.work)
        self.assertEqual(code, 0)
        self.assertIn("- check in %s: fail (exit 1)" % self.work, section(out, "LIVE"))
        cached = json.loads((self.work / ".git" / "acdd" / "check.json").read_text())
        self.assertEqual(cached["result"], "fail")

    def work_check(self, body="exit 0"):
        (self.work / "check").write_text("#!/bin/sh\n%s\n" % body, encoding="utf-8")
        os.chmod(str(self.work / "check"), 0o755)

    def test_the_work_repos_check_is_in_the_index_once_it_has_run(self):
        # 2026-12-02, in the pilot: the only check was the work folder's, it
        # passed, and every session was still told "no check yet"
        self.git("init", "-q")
        self.work_check()
        self.run_status("--live", cwd=self.work)
        _, out, _ = self.run_status(cwd=self.work)
        self.assertEqual(section(out, "CHECK"), ["- in %s: pass, run today" % self.work])

    def test_both_checks_are_listed_the_missions_first(self):
        self.git("init", "-q")
        self.put("check", "#!/bin/sh\nexit 1\n")
        os.chmod(str(self.m / "check"), 0o755)
        self.work_check()
        self.run_status("--live", cwd=self.work)
        _, out, _ = self.run_status(cwd=self.work)
        self.assertEqual(section(out, "CHECK"),
                         ["- fail (exit 1), run today", "- in %s: pass, run today" % self.work])

    def test_a_work_repo_check_that_has_not_run_says_so(self):
        self.git("init", "-q")
        self.work_check()
        _, out, _ = self.run_status(cwd=self.work)
        self.assertEqual(section(out, "CHECK"), ["- in %s: not run yet" % self.work])

    def test_the_work_repos_check_is_shown_when_the_mission_is_no_repo(self):
        self.work_check("exit 3")
        self.run_status("--live", cwd=self.work)
        _, out, _ = self.run_status(cwd=self.work)
        self.assertEqual(section(out, "CHECK"), ["- in %s: fail (exit 3), run today" % self.work])

    def test_with_no_check_in_either_it_is_no_check_yet(self):
        self.git("init", "-q")
        _, out, _ = self.run_status(cwd=self.work)
        self.assertEqual(section(out, "CHECK"), ["- no check yet"])

    def test_a_session_in_the_mission_is_shown_the_missions_check_only(self):
        self.git("init", "-q")
        self.work_check()
        self.run_status("--live", cwd=self.work)
        _, out, _ = self.run_status(cwd=self.m)
        self.assertEqual(section(out, "CHECK"), ["- no check yet"])

    def test_in_a_worktree_kept_inside_the_work_repo_the_check_shown_is_the_trees(self):
        # before a ship the checks that count are those of the tree the session is in
        self.git("init", "-q")
        with open(str(self.work / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write(".mission\n")
        self.work_check("exit 1")
        self.wgit("add", "-A")
        self.wgit("commit", "-q", "-m", "start")
        tree = self.work / ".claude" / "worktrees" / "fix one"
        self.wgit("worktree", "add", "-q", "-b", "fix-one", str(tree))
        self.assertFalse((tree / ".mission").exists())
        self.run_status("--live", cwd=self.work)  # the main checkout's check: red
        (tree / "check").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.run_status("--live", cwd=tree)       # the tree's own: green
        _, out, _ = self.run_status(cwd=tree)
        self.assertEqual(section(out, "CHECK"), ["- in %s: pass, run today" % tree])
        _, out, _ = self.run_status(cwd=self.work)
        self.assertEqual(section(out, "CHECK"), ["- in %s: fail (exit 1), run today" % self.work])

    def test_the_check_of_a_folder_below_the_top_of_its_repo(self):
        # one folder of a bigger repository is tied to the mission
        self.git("init", "-q")
        (self.work / ".mission").unlink()
        self.work = self.work / "builds" / "support agent"
        self.work.mkdir(parents=True)
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        self.work_check()
        self.run_status("--live", cwd=self.work)
        _, out, _ = self.run_status(cwd=self.work / "..")
        self.assertIsNone(section(out, "CHECK"))  # above the folder there is no mission
        _, out, _ = self.run_status(cwd=self.work)
        self.assertEqual(section(out, "CHECK"), ["- in %s: pass, run today" % self.work])

    def two_folders(self):
        """Two folders of one repository, each tied to the mission, each with a check."""
        (self.work / ".mission").unlink()
        folders = []
        for name, body in (("agent one", "exit 0"), ("agent two", "exit 1")):
            folder = self.work / "builds" / name
            folder.mkdir(parents=True)
            (folder / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
            (folder / "check").write_text("#!/bin/sh\n%s\n" % body, encoding="utf-8")
            os.chmod(str(folder / "check"), 0o755)
            folders.append(folder)
        return folders

    def test_two_folders_of_one_repository_keep_a_result_each(self):
        # found 2026-12-04: the last result was kept once per repository, so
        # the run in the second folder replaced what the first was shown
        self.git("init", "-q")
        one, two = self.two_folders()
        self.run_status("--live", cwd=one)
        self.run_status("--live", cwd=two)
        _, out, _ = self.run_status(cwd=one)
        self.assertEqual(section(out, "CHECK"), ["- in %s: pass, run today" % one])
        _, out, _ = self.run_status(cwd=two)
        self.assertEqual(section(out, "CHECK"), ["- in %s: fail (exit 1), run today" % two])

    def test_a_result_an_earlier_version_kept_names_no_folder_and_counts_for_the_top(self):
        # one result per repository, whatever folder it was for: read now from
        # a folder below the top, it is not that folder's
        self.git("init", "-q")
        one, _ = self.two_folders()
        cache = self.work / ".git" / "acdd" / "check.json"
        cache.parent.mkdir()
        cache.write_text(json.dumps({"result": "pass", "at": "2026-12-01T09:30:00"}), encoding="utf-8")
        text = index.build(self.m, TODAY, one)
        self.assertEqual(section(text, "CHECK"), ["- in %s: not run yet" % one])

    def test_in_a_tree_kept_inside_the_work_folder_the_check_shown_is_the_trees_folders(self):
        # the tree's folder has no .mission, and the main checkout's work
        # folder, which has one, is above it on disk
        self.git("init", "-q")
        (self.work / ".mission").unlink()
        folder = self.work / "builds" / "support agent"
        folder.mkdir(parents=True)
        (folder / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        with open(str(self.work / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write("builds/support agent/.mission\nbuilds/support agent/.trees/\n")
        (folder / "check").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(str(folder / "check"), 0o755)
        self.wgit("add", "-A")
        self.wgit("commit", "-q", "-m", "start")
        tree = folder / ".trees" / "w1"
        self.wgit("worktree", "add", "-q", "-b", "w1", str(tree))
        here = tree / "builds" / "support agent"
        self.run_status("--live", cwd=folder)  # the main checkout's folder: run, green
        _, out, _ = self.run_status(cwd=folder)
        self.assertEqual(section(out, "CHECK"), ["- in %s: pass, run today" % folder])
        _, out, _ = self.run_status(cwd=here)
        self.assertEqual(section(out, "CHECK"), ["- in %s: not run yet" % here])


@unittest.skipUnless(GIT, "git is not installed")
class WorktreeOfTheMission(StatusBase):
    """A git worktree of the mission repo has its own copy of the check and
    its own commits. A ship from it runs the main folder's check and the
    tree's, so `--live` runs both and the index shows both."""

    def setUp(self):
        super().setUp()
        self.put("AGENTS.md", RULES_TEXT)
        self.put("check", "#!/bin/sh\nexit 1\n")
        os.chmod(str(self.m / "check"), 0o755)
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")

    def shown(self, tree):
        self.git("worktree", "add", "-q", "-b", "try-one", str(tree))
        (tree / "check").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")  # the tree's own: green
        code, out, err = self.run_status("--live", cwd=tree)
        self.assertEqual(code, 0, err)
        live = section(out, "LIVE")
        _, out, _ = self.run_status(cwd=tree)
        return live, section(out, "CHECK")

    def test_kept_beside_the_mission(self):
        tree = self.tmp / "trees" / "try one"
        live, check = self.shown(tree)
        self.assertEqual(live, ["- check: fail (exit 1)", "- check in %s: pass" % tree])
        self.assertEqual(check, ["- fail (exit 1), run today", "- in %s: pass, run today" % tree])

    def test_kept_inside_the_mission_folder_it_is_the_same(self):
        # found 2026-12-04: a folder below the mission counted as the mission,
        # so the tree's own check was neither run by --live nor shown
        tree = self.m / ".claude" / "worktrees" / "try one"
        live, check = self.shown(tree)
        self.assertEqual(live, ["- check: fail (exit 1)", "- check in %s: pass" % tree])
        self.assertEqual(check, ["- fail (exit 1), run today", "- in %s: pass, run today" % tree])

    def test_a_tree_of_a_linked_work_repo_kept_inside_the_mission_folder(self):
        # the review of 2026-12-04: a ship from it runs its check, so --live
        # and the index have to as well, whichever repo the tree is of
        work = self.tmp / "work repo"
        work.mkdir()
        run = ["git", "-C", str(work), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
               "-c", "commit.gpgsign=false"]
        quiet = dict(check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(run + ["init", "-q"], **quiet)
        (work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        with open(str(work / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write(".mission\n")
        (work / "check").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(str(work / "check"), 0o755)
        subprocess.run(run + ["add", "-A"], **quiet)
        subprocess.run(run + ["commit", "-q", "-m", "start"], **quiet)
        tree = self.m / ".trees" / "of work"
        subprocess.run(run + ["worktree", "add", "-q", "-b", "w1", str(tree)], **quiet)
        code, out, err = self.run_status("--live", cwd=tree)
        self.assertEqual(code, 0, err)
        self.assertEqual(section(out, "LIVE"), ["- check: fail (exit 1)", "- check in %s: pass" % tree])
        _, out, _ = self.run_status(cwd=tree)
        self.assertEqual(section(out, "CHECK"),
                         ["- fail (exit 1), run today", "- in %s: pass, run today" % tree])

    def test_a_plain_folder_inside_the_mission_is_still_the_mission(self):
        (self.m / "log" / "2026").mkdir(parents=True)
        code, out, _ = self.run_status("--live", cwd=self.m / "log" / "2026")
        self.assertEqual(section(out, "LIVE"), ["- check: fail (exit 1)"])
        self.assertEqual(section(out, "CHECK"), ["- fail (exit 1), run today"])


class ACheckOnWindows(Base):
    """Windows cannot start a file by its first line, and says every file may
    be executed, so there a check is handed to `sh` (Git for Windows has one).
    Not run on Windows: this pins the choice by the one thing that differs
    here, a check file with no first line naming a shell."""

    def setUp(self):
        super().setUp()
        self.put("check", "exit 0\n")
        os.chmod(str(self.m / "check"), 0o755)

    def test_started_by_itself_such_a_file_does_not_run(self):
        self.assertFalse(index.run_check(self.m)[0])

    def test_on_windows_it_is_handed_to_sh(self):
        from unittest import mock
        with mock.patch.object(index, "WINDOWS", True):
            self.assertEqual(index.run_check(self.m), (True, ""))

    def test_the_ship_gate_does_the_same(self):
        from unittest import mock
        from acdd import shipping
        self.assertEqual(shipping.run_checks(self.m, []), ["check"])
        with mock.patch.object(shipping, "WINDOWS", True):
            self.assertEqual(shipping.run_checks(self.m, []), [])


@unittest.skipUnless(GIT, "git is not installed")
class CachedPass(Base):
    """A pass is taken from the cache only for the same commit and a clean tree."""

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")

    def cache(self, passed=True):
        from datetime import datetime
        self.assertTrue(index.cache_check(self.m, passed, "" if passed else "exit 1", datetime(2026, 12, 1, 9)))
        return json.loads((self.m / ".git" / "acdd" / "check.json").read_text())

    def passes(self):
        from datetime import datetime
        return index.cached_pass(self.m, now=datetime(2026, 12, 1, 18))

    def test_the_cache_records_the_commit_and_whether_the_tree_was_clean(self):
        record = self.cache()
        self.assertEqual(record["head"], self.git("rev-parse", "HEAD"))
        self.assertIs(record["clean"], True)
        self.assertTrue(self.passes())

    def test_a_fail_is_never_a_cached_pass(self):
        self.cache(passed=False)
        self.assertFalse(self.passes())

    def test_a_changed_tree_or_a_new_commit_ends_it(self):
        self.cache()
        self.put("notes.md", "changed since\n")
        self.assertFalse(self.passes())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "more")
        self.assertFalse(self.passes())

    def test_a_pass_recorded_on_a_dirty_tree_does_not_count(self):
        self.put("notes.md", "not committed\n")
        self.assertIs(self.cache()["clean"], False)
        self.assertFalse(self.passes())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "more")
        self.assertFalse(self.passes())

    def test_a_pass_from_another_day_does_not_count(self):
        from datetime import datetime
        self.cache()  # recorded 2026-12-01 09:00
        self.assertTrue(index.cached_pass(self.m, now=datetime(2026, 12, 1, 23, 59)))
        self.assertFalse(index.cached_pass(self.m, now=datetime(2026, 12, 2, 0, 1)))
        self.assertFalse(index.cached_pass(self.m, now=datetime(2026, 11, 30, 23, 59)))

    def test_another_folder_the_check_reads_is_recorded_and_compared(self):
        from datetime import datetime
        now = datetime(2026, 12, 1, 9)
        other = self.tmp / "other repo"
        other.mkdir()
        (other / "rows.csv").write_text("a\n1\n", encoding="utf-8")

        def ogit(*args):
            subprocess.run(["git", "-C", str(other), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "commit.gpgsign=false", *args], check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)

        # a folder that is no repo cannot be told changed from unchanged
        self.assertTrue(index.cache_check(self.m, True, "", now, [other]))
        self.assertFalse(index.cached_pass(self.m, [other], now))
        ogit("init", "-q")
        ogit("add", "-A")
        ogit("commit", "-q", "-m", "rows")
        self.assertTrue(index.cache_check(self.m, True, "", now, [other]))
        self.assertTrue(index.cached_pass(self.m, [other], now))
        self.assertFalse(index.cached_pass(self.m, [], now))        # recorded for two folders, asked for one
        self.assertTrue(index.cache_check(self.m, True, "", now))
        self.assertFalse(index.cached_pass(self.m, [other], now))   # and the other way round
        self.assertTrue(index.cache_check(self.m, True, "", now, [other]))
        (other / "rows.csv").write_text("a\n2\n", encoding="utf-8")
        self.assertFalse(index.cached_pass(self.m, [other], now))
        ogit("commit", "-q", "-am", "corrected")
        self.assertFalse(index.cached_pass(self.m, [other], now))

    def test_a_pass_of_one_folder_is_no_pass_for_another_folder_of_the_repository(self):
        # The cached pass lets a check too slow for the hook through. Found
        # 2026-12-04: kept once per repository, one folder's stood for another's.
        from datetime import datetime
        now = datetime(2026, 12, 1, 9)
        one, two = self.m / "builds" / "agent one", self.m / "builds" / "agent two"
        for folder in (one, two):
            folder.mkdir(parents=True)
            (folder / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "two folders")
        self.assertTrue(index.cache_check(one, True, "", now))
        self.assertTrue(index.cached_pass(one, now=now))
        self.assertFalse(index.cached_pass(two, now=now))
        self.assertFalse(index.cached_pass(self.m, now=now))
        # and a result for the second leaves the first's as it is
        self.assertTrue(index.cache_check(two, False, "exit 1", now))
        self.assertTrue(index.cached_pass(one, now=now))
        self.assertFalse(index.cached_pass(two, now=now))

    def test_a_folder_below_the_top_keeps_its_result_in_a_file_of_its_own(self):
        # nobody rewrites another folder's result: a write for one folder
        # cannot bring back an older result of another
        from datetime import datetime
        record = self.cache()
        top = self.m / ".git" / "acdd" / "check.json"
        before = top.read_bytes()
        self.assertTrue(index.cache_check(self.m / "facts", False, "exit 1", datetime(2026, 12, 1, 10)))
        self.assertEqual(top.read_bytes(), before)
        self.assertEqual(json.loads(before), record)
        others = sorted(p.name for p in top.parent.iterdir() if p.name != "check.json")
        self.assertEqual(len(others), 1, others)
        below = json.loads((top.parent / others[0]).read_text())
        self.assertEqual((below["result"], below["folder"]), ("fail", "facts"))
        self.assertTrue(self.passes())
        # and a new result for the top leaves the one below as it is
        kept = (top.parent / others[0]).read_bytes()
        self.cache(passed=False)
        self.assertEqual((top.parent / others[0]).read_bytes(), kept)

    def test_a_repo_whose_path_holds_a_line_break_keeps_its_result_in_its_own_git_folder(self):
        from datetime import datetime
        repo = self.tmp / "line\nbreak" / "repo"
        (repo / "svc").mkdir(parents=True)
        (repo / "svc" / "a.txt").write_text("a\n", encoding="utf-8")
        run = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
               "-c", "commit.gpgsign=false"]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
            subprocess.run(run + args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        now = datetime(2026, 12, 1, 9)
        for folder in (repo, repo / "svc"):
            self.assertTrue(index.cache_check(folder, True, "", now))
            self.assertTrue(index.cached_pass(folder, now=now))
        self.assertEqual(sorted(p.name for p in (self.tmp / "line\nbreak").iterdir()), ["repo"])
        self.assertFalse((self.tmp / "line").exists())
        self.assertEqual(len(list((repo / ".git" / "acdd").iterdir())), 2)

    def test_a_result_with_no_folder_named_is_no_pass_for_a_folder_below_the_top(self):
        from datetime import datetime
        self.cache()  # at the top, as an earlier version wrote it for any folder
        self.assertTrue(self.passes())
        self.assertFalse(index.cached_pass(self.m / "facts", now=datetime(2026, 12, 1, 18)))

    def test_no_cache_or_an_old_style_one(self):
        self.assertFalse(self.passes())
        cache = self.m / ".git" / "acdd" / "check.json"
        cache.parent.mkdir()
        cache.write_text(json.dumps({"result": "pass", "at": "2026-12-01T09:30:00"}))
        self.assertFalse(self.passes())
        cache.write_text("{not json")
        self.assertFalse(self.passes())


@unittest.skipUnless(GIT, "git is not installed")
class PrivateFilesGitAlreadyTracks(Base):
    """An ignore line does not hide a file git tracked before it was written."""

    def setUp(self):
        super().setUp()
        self.git("init", "-q")

    def test_a_tracked_env_file_and_private_folder_are_a_problem(self):
        self.put(".env", "A=b\n")
        self.put("private/notes.md", "x\n")
        self.put("private/more/deep.md", "x\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "before the mission")
        self.put(".gitignore", ".env\nprivate/\n")
        problems = "\n".join(section(self.build(), "PROBLEMS") or [])
        self.assertIn(".env and private/ (2 files) are tracked by git", problems)
        self.assertIn("git rm --cached", problems)

    def test_ignored_private_files_are_no_problem(self):
        self.put(".gitignore", ".env\nprivate/\n")
        self.put(".env", "A=b\n")
        self.put("private/notes.md", "x\n")
        self.put(".env.example", "A=\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")
        self.assertNotIn("tracked by git", self.build())

    def test_the_work_folder_is_looked_at_too(self):
        work = self.tmp / "work repo"
        work.mkdir()
        (work / ".env").write_text("JOB=x\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "start"]):
            subprocess.run(["git", "-C", str(work)] + args, check=True, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        (work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        problems = "\n".join(section(index.build(self.m, TODAY, work), "PROBLEMS") or [])
        self.assertIn(".env is tracked by git in %s" % work, problems)


if __name__ == "__main__":
    unittest.main()


class FilesSection(Base):
    """2026-12-17, measured on 208 fresh sessions: with the columns of a log in
    the index, recording a measurement took half the tool calls. A path to the
    formats page made the strongest model read that page and spend more, so no
    path is printed."""

    def lines(self):
        return section(self.build(), "FILES")

    def test_says_how_an_ask_is_written_even_with_no_ask_to_copy(self):
        first = self.lines()[0]
        for key in ("asks/<date>-<slug>.md", "question", "options", "pick", "if-silent", "answers", "goal", "date",
                    "blocker"):
            self.assertIn(key, first)

    def test_names_the_columns_of_each_log(self):
        self.put("log/body.csv", "date,weight_kg,bodyfat_pct,method\n2026-11-25,94.0,27.0,scale\n")
        self.put("log/steps.csv", "date,steps,method\n")
        lines = self.lines()
        self.assertIn("- log/body.csv: date,weight_kg,bodyfat_pct,method", lines)
        self.assertIn("- log/steps.csv: date,steps,method", lines)
        self.assertIn("one new last row", lines[-1])

    def test_with_no_log_it_is_one_line(self):
        self.assertEqual(len(self.lines()), 1)

    def test_a_data_file_a_goal_names_comes_first_wherever_it_is(self):
        self.put("goals/2026-11-25-a.md", "target: a\ndeadline: 2027-01-01\nknow: data numbers/a b.csv total\n")
        self.put("numbers/a b.csv", "date,total,method\n")
        self.put("log/aaa.csv", "date,x,method\n")
        lines = self.lines()
        self.assertEqual(lines[1], "- numbers/a b.csv: date,total,method")
        self.assertEqual(lines[2], "- log/aaa.csv: date,x,method")

    def test_a_goal_cannot_make_it_read_outside_the_mission(self):
        (self.tmp / "outside.csv").write_text("secret,columns\n", encoding="utf-8")
        self.put("goals/2026-11-25-a.md", "target: a\ndeadline: 2027-01-01\nknow: data ../outside.csv total\n")
        self.assertNotIn("secret", self.build())

    def test_a_goal_cannot_make_it_print_from_private_or_from_env(self):
        self.put("private/clients.csv", "Ana Torres,ana@clients.example,paid\n")
        self.put(".env", "MAIL_PASSWORD=quiet-harbor\n")
        self.put("goals/2026-11-25-a.md", "target: a\ndeadline: 2027-01-01\nknow: data private/clients.csv paid\n")
        self.put("goals/2026-11-25-b.md", "target: b\ndeadline: 2027-01-01\nknow: data .env x\n")
        text = self.build()
        self.assertNotIn("Ana Torres", text)
        self.assertNotIn("quiet-harbor", text)

    def test_a_link_that_loops_does_not_lose_the_index(self):
        os.symlink("loop.csv", str(self.m / "loop.csv"))
        self.put("goals/2026-11-25-a.md", "target: a\ndeadline: 2027-01-01\nknow: data loop.csv x\n")
        self.assertIn("ACDD index", self.build())

    def test_it_stays_under_a_thousand_characters_and_says_what_it_left_out(self):
        for n in range(40):
            self.put("log/thing-%02d.csv" % n, "date,%s,method\n" % ",".join("column_%d" % c for c in range(12)))
        lines = self.lines()
        self.assertLessEqual(len("\n".join(lines)), 1000)
        self.assertRegex(lines[-2], r"^- \+\d+ more in log/$")

    def test_a_long_or_odd_first_row_cannot_break_the_index(self):
        self.put("log/a.csv", "date," + "x" * 5000 + "\nGOALS\n")
        self.put("log/b.csv", "")
        lines = self.lines()
        self.assertTrue(all(len(line) <= 300 for line in lines))
        self.assertEqual(self.build().count("\nGOALS\n"), 0)

    def test_it_comes_last_so_it_is_the_first_thing_cut(self):
        self.put("log/body.csv", "date,weight_kg\n")
        text = self.build()
        self.assertTrue(text.rstrip().split("\n\n")[-1].startswith("FILES\n"))

    def test_no_path_into_the_plugin_is_printed(self):
        self.assertNotIn("formats.md", self.build())


class LayerFilesInFacts(Base):
    def test_a_context_file_in_facts_is_not_listed_as_a_fact(self):
        self.put("facts/knee.md", "no running\n")
        for name in ("CLAUDE.md", "AGENTS.md", "CONTEXT.md", "README.md", "index.md"):
            self.put("facts/" + name, "# what this folder holds\n")
        self.assertEqual(section(self.build(), "FACTS"), ["- knee"])


class AnAllowLineForAGoalWithNoFile(Base):
    """The guard treats it as lapsed and asks every time; until 0.7.1 nothing said so."""

    AUTH = '# Authorizations\n\n> "Replies are fine." (2026-11-20)\nallow: mail tool:mcp__mail__send* goal=%s\n'

    def test_it_is_named_under_problems(self):
        self.put("goals/2026-11-25-new-job.md", "target: a\ndeadline: 2027-01-01\nknow: owner\n")
        self.put("facts/authorizations.md", self.AUTH % "new-job")
        self.assertEqual(section(self.build(), "PROBLEMS"),
                         ["- facts/authorizations.md: goal=new-job names no file in goals/, so that allow line is "
                          "not applied (the name is the file's, without .md)"])

    def test_a_goal_that_has_its_file_is_no_problem_open_or_closed(self):
        self.put("goals/2026-11-25-new-job.md",
                 "target: a\ndeadline: 2027-01-01\nknow: owner\nresult: done\nclosed: 2026-11-30\n")
        self.put("facts/authorizations.md", self.AUTH % "2026-11-25-new-job")
        self.assertIsNone(section(self.build(), "PROBLEMS"))

    def test_a_never_line_is_left_alone(self):
        self.put("facts/authorizations.md", self.AUTH.replace("allow:", "never:") % "gone")
        self.assertIsNone(section(self.build(), "PROBLEMS"))

