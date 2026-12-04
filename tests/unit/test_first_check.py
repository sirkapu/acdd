"""The first check of a mission, written by bin/acdd-first-check.

2026-12-02, in the pilot: a session in a mode that cannot prompt tried to write
its mission's first `check`; guard-the-check refused the write and the `chmod`
that followed, an ask was opened, the owner said yes, and the file still had
to be made outside the session. Where there is no check nothing is red before
a ship, so a first one adds a gate and takes none away: this script writes it,
and only it. A change to a check that exists stays the owner's to confirm.
"""
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "bin" / "acdd-first-check"
STATUS = ROOT / "bin" / "acdd-status"
GIT = shutil.which("git")

POINTERS = """## mail
what: the owner's mailbox
reach: tool:mcp__mail__*
"""


def check_section(text):
    lines = text.split("\n")
    if "CHECK" not in lines:
        return None
    out = []
    for line in lines[lines.index("CHECK") + 1:]:
        if not line.strip():
            break
        out.append(line)
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        # a space in the path, on purpose: every mission path may have one
        self.m = self.tmp / "my mission"
        (self.m / "facts").mkdir(parents=True)
        (self.m / "facts" / "pointers.md").write_text(POINTERS, encoding="utf-8")
        self.here = self.m

    def git_init(self, folder):
        subprocess.run([GIT, "init", "-q", str(folder)], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def run_cli(self, *commands, cwd=None):
        return subprocess.run([sys.executable, str(SCRIPT)] + list(commands), cwd=str(cwd or self.here),
                              capture_output=True, text=True, timeout=60)

    def run_check(self, folder=None, cwd=None):
        """Run the check as a ship does: the file itself, from any folder."""
        check = (folder or self.here) / "check"
        return subprocess.run([str(check)], cwd=str(cwd or self.tmp), capture_output=True,
                              text=True, timeout=60).returncode

    def status(self, cwd):
        done = subprocess.run([sys.executable, str(STATUS)], cwd=str(cwd), capture_output=True,
                              text=True, timeout=60)
        return check_section(done.stdout)


class InAMission(Base):
    def test_it_writes_a_check_that_runs_and_passes(self):
        r = self.run_cli("test -f facts/pointers.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        check = self.m / "check"
        self.assertTrue(os.access(str(check), os.X_OK))
        self.assertIn("wrote %s" % check, r.stdout)
        # run from somewhere else: it goes to its own folder first
        self.assertEqual(self.run_check(), 0)
        # this folder is in no repository, and the result is kept in the git folder
        self.assertIn("no git repository", r.stdout)

    def test_nothing_of_the_trial_is_in_the_folder_while_the_commands_run(self):
        # a check may ask that the folder is clean: the trial leaves nothing in it to trip on
        r = self.run_cli('test "$(ls -A)" = facts')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(os.listdir(str(self.m))), ["check", "facts"])

    def test_a_check_the_commands_themselves_made_is_left_as_it_is(self):
        r = self.run_cli("touch check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("appeared", r.stderr)
        self.assertEqual((self.m / "check").read_text(encoding="utf-8"), "")

    def test_ended_from_outside_it_takes_what_it_started_with_it(self):
        proc = subprocess.Popen([sys.executable, str(SCRIPT), "sleep 2; touch late"], cwd=str(self.m),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.7)
        proc.terminate()
        self.assertNotEqual(proc.wait(timeout=10), 0)
        time.sleep(2.2)
        self.assertEqual(sorted(os.listdir(str(self.m))), ["facts"])

    def test_the_check_goes_red_when_a_command_stops_passing(self):
        (self.m / "marker").write_text("", encoding="utf-8")
        self.assertEqual(self.run_cli("test -f marker").returncode, 0)
        (self.m / "marker").unlink()
        self.assertEqual(self.run_check(), 1)

    def test_every_command_runs_and_any_one_failing_is_red(self):
        (self.m / "first").write_text("", encoding="utf-8")
        self.assertEqual(self.run_cli("test -f first", "touch ran-second").returncode, 0)
        (self.m / "first").unlink()
        (self.m / "ran-second").unlink()
        self.assertEqual(self.run_check(), 1)
        # the one after the failure still ran: a red check shows everything that is wrong
        self.assertTrue((self.m / "ran-second").exists())

    def test_a_command_that_changes_folder_does_not_move_the_next_one(self):
        r = self.run_cli("cd facts && test -f pointers.md", "test -f facts/pointers.md")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.run_check(), 0)

    def test_a_command_may_end_in_a_comment_or_span_lines(self):
        r = self.run_cli("test -d facts # the facts are there",
                         "for name in pointers; do\n  test -f facts/$name.md || exit 1\ndone")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.run_check(), 0)
        (self.m / "facts" / "pointers.md").rename(self.m / "facts" / "moved.md")
        self.assertEqual(self.run_check(), 1)

    def test_a_check_that_does_not_pass_now_is_not_kept(self):
        before = sorted(os.listdir(str(self.m)))
        r = self.run_cli("true", "test -f not-there")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not kept", r.stderr)
        self.assertFalse((self.m / "check").exists())
        self.assertEqual(sorted(os.listdir(str(self.m))), before)

    def test_it_never_replaces_or_changes_a_check(self):
        text = "#!/bin/sh\nexit 1\n"
        (self.m / "check").write_text(text, encoding="utf-8")
        r = self.run_cli("true")
        self.assertEqual(r.returncode, 1)
        self.assertIn("owner", r.stderr)
        self.assertEqual((self.m / "check").read_text(encoding="utf-8"), text)

    def test_a_link_named_check_that_leads_nowhere_is_a_check_all_the_same(self):
        try:
            os.symlink(str(self.tmp / "gone"), str(self.m / "check"))
        except (OSError, NotImplementedError):
            self.skipTest("no symbolic links here")
        self.assertEqual(self.run_cli("true").returncode, 1)
        self.assertTrue(os.path.islink(str(self.m / "check")))

    def test_from_a_sub_folder_it_writes_at_the_top(self):
        sub = self.m / "log" / "2026"
        sub.mkdir(parents=True)
        r = self.run_cli("test -f facts/pointers.md", cwd=sub)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.m / "check").is_file())
        self.assertFalse((sub / "check").exists())

    def test_outside_a_mission_it_writes_nothing(self):
        other = self.tmp / "elsewhere"
        other.mkdir()
        r = self.run_cli("true", cwd=other)
        self.assertEqual(r.returncode, 2)
        self.assertIn("no mission", r.stderr)
        self.assertEqual(os.listdir(str(other)), [])

    def test_with_no_command_it_writes_nothing(self):
        for commands in ((), ("  ",), ("true", "")):
            r = self.run_cli(*commands)
            self.assertEqual(r.returncode, 2, commands)
            self.assertFalse((self.m / "check").exists())

    @unittest.skipUnless(GIT, "git is not installed")
    def test_the_first_run_is_remembered_for_the_index(self):
        self.git_init(self.m)
        self.assertEqual(self.status(self.m), ["- no check yet"])
        self.assertEqual(self.run_cli("test -f facts/pointers.md").returncode, 0)
        self.assertEqual(self.status(self.m), ["- pass, run today"])
        self.assertNotIn("no git repository", self.run_cli("true").stdout)
        cached = json.loads((self.m / ".git" / "acdd" / "check.json").read_text(encoding="utf-8"))
        self.assertEqual(cached["result"], "pass")

    def test_a_check_that_does_not_finish_is_not_kept(self):
        loader = importlib.machinery.SourceFileLoader("acdd_first_check_script", str(SCRIPT))
        spec = importlib.util.spec_from_loader("acdd_first_check_script", loader)
        script = importlib.util.module_from_spec(spec)
        was = sys.dont_write_bytecode
        sys.dont_write_bytecode = True  # no cache folder inside the plugin's bin/
        try:
            loader.exec_module(script)
        finally:
            sys.dont_write_bytecode = was
        before = sorted(os.listdir(str(self.m)))
        said = io.StringIO()
        back = os.getcwd()
        handler = signal.getsignal(signal.SIGTERM)  # main() sets its own
        self.addCleanup(signal.signal, signal.SIGTERM, handler)
        os.chdir(str(self.m))
        try:
            with mock.patch.object(script, "TIMEOUT", 1), mock.patch.object(sys, "stderr", said):
                code = script.main(["sleep 3; touch late"])
        finally:
            os.chdir(back)
        self.assertEqual(code, 1)
        self.assertIn("did not finish in 1 s", said.getvalue())
        # and what it had started was stopped with it: nothing happens afterwards
        time.sleep(2.7)
        self.assertEqual(sorted(os.listdir(str(self.m))), before)


@unittest.skipUnless(GIT, "git is not installed")
class InALinkedWorkRepo(Base):
    """The check of a work repo tied to its mission is that repo's own: the
    code it runs is there."""

    def setUp(self):
        super().setUp()
        self.git_init(self.m)
        self.work = self.tmp / "work repo"
        (self.work / "src").mkdir(parents=True)
        self.git_init(self.work)
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        self.here = self.work

    def test_it_writes_the_work_repos_check_and_not_the_missions(self):
        r = self.run_cli("test -d src", cwd=self.work / "src")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.access(str(self.work / "check"), os.X_OK))
        self.assertFalse((self.m / "check").exists())
        self.assertEqual(self.run_check(), 0)

    def test_the_index_shows_it_at_once(self):
        self.assertEqual(self.run_cli("test -d src").returncode, 0)
        self.assertEqual(self.status(self.work), ["- in %s: pass, run today" % self.work])

    def test_a_check_in_the_mission_does_not_stand_in_the_way(self):
        (self.m / "check").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.assertEqual(self.run_cli("test -d src").returncode, 0)
        self.assertTrue((self.work / "check").is_file())

    def test_in_a_folder_below_the_top_of_its_repo_it_is_that_folders(self):
        (self.work / ".mission").unlink()
        folder = self.work / "builds" / "support agent"
        (folder / "tests").mkdir(parents=True)
        (folder / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        r = self.run_cli("test -d tests", cwd=folder / "tests")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((folder / "check").is_file())
        self.assertFalse((self.work / "check").exists())
        self.assertEqual(self.run_check(folder), 0)
        self.assertEqual(self.status(folder), ["- in %s: pass, run today" % folder])

    def test_in_a_worktree_of_a_bigger_repository_it_is_that_folder_of_the_tree(self):
        # found 2026-12-04: from such a worktree no mission was found at all
        (self.work / ".mission").unlink()
        folder = self.work / "builds" / "support agent"
        (folder / "tests").mkdir(parents=True)
        (folder / "tests" / "one.txt").write_text("1\n", encoding="utf-8")
        (folder / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        with open(str(self.work / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write("builds/support agent/.mission\n")
        git = [GIT, "-C", str(self.work), "-c", "user.name=t", "-c", "user.email=t@example.com",
               "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
        quiet = dict(check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(git + ["add", "-A"], **quiet)
        subprocess.run(git + ["commit", "-q", "-m", "one"], **quiet)
        tree = self.tmp / "trees" / "w 1"
        subprocess.run(git + ["worktree", "add", "-q", "-b", "w1", str(tree)], **quiet)
        here = tree / "builds" / "support agent"
        self.assertFalse((here / ".mission").exists())

        r = self.run_cli("test -f tests/one.txt", cwd=here / "tests")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.access(str(here / "check"), os.X_OK))
        for elsewhere in (folder, tree, self.work, self.m):
            self.assertFalse((elsewhere / "check").exists(), elsewhere)
        self.assertEqual(self.run_check(here), 0)
        self.assertEqual(self.status(here), ["- in %s: pass, run today" % here])


if __name__ == "__main__":
    unittest.main()
