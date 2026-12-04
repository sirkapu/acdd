import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from acdd import mission  # noqa: E402

HAVE_GIT = shutil.which("git") is not None


def make_mission(path):
    (path / "facts").mkdir(parents=True)
    (path / "facts" / "pointers.md").write_text("", encoding="utf-8")
    return path


def git_init(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


class Find(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # resolve(): on some systems the temp dir is reached through a symlink
        self.tmp = Path(tmp.name).resolve()

    def test_from_the_mission_root(self):
        m = make_mission(self.tmp / "m")
        self.assertEqual(mission.find(str(m)), m)

    def test_from_a_sub_folder(self):
        m = make_mission(self.tmp / "m")
        sub = m / "log" / "2026"
        sub.mkdir(parents=True)
        self.assertEqual(mission.find(str(sub)), m)

    def test_the_nearest_mission_wins(self):
        outer = make_mission(self.tmp / "outer")
        inner = make_mission(outer / "inner")
        self.assertEqual(mission.find(str(inner)), inner)

    def test_unrelated_folder_is_none(self):
        other = self.tmp / "other"
        other.mkdir()
        self.assertIsNone(mission.find(str(other)))

    def test_a_folder_named_pointers_md_is_not_a_mission(self):
        other = self.tmp / "other"
        (other / "facts" / "pointers.md").mkdir(parents=True)
        self.assertIsNone(mission.find(str(other)))

    def test_a_folder_that_does_not_exist_is_none(self):
        self.assertIsNone(mission.find(str(self.tmp / "gone" / "deeper")))

    def test_mission_at_a_path_with_a_space(self):
        m = make_mission(self.tmp / "my mission")
        sub = m / "some notes"
        sub.mkdir()
        self.assertEqual(mission.find(str(m)), m)
        self.assertEqual(mission.find(str(sub)), m)

    def test_accepts_a_path_object(self):
        m = make_mission(self.tmp / "m")
        self.assertEqual(mission.find(m), m)

    def test_no_process_is_started(self):
        # Neither git nor anything else is run, so a git that is missing or
        # does not answer cannot make a mission look like no mission.
        m = make_mission(self.tmp / "m")
        work = self.tmp / "work"
        (work / "src").mkdir(parents=True)
        (work / ".mission").write_text(str(m) + "\n", encoding="utf-8")
        other = self.tmp / "other"
        other.mkdir()
        hung = subprocess.TimeoutExpired(cmd="git", timeout=1)
        for trouble in (FileNotFoundError("git"), hung):
            with mock.patch.object(subprocess, "run", side_effect=trouble), \
                    mock.patch.object(subprocess, "Popen", side_effect=trouble):
                self.assertEqual(mission.find(str(m)), m)
                self.assertEqual(mission.find(str(work / "src")), m)
                self.assertIsNone(mission.find(str(other)))


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class FindThroughALinkedRepo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()

    def test_linked_repo(self):
        m = make_mission(self.tmp / "m")
        work = git_init(self.tmp / "work")
        (work / ".mission").write_text(str(m) + "\n", encoding="utf-8")
        self.assertEqual(mission.find(str(work)), m)

    def test_linked_repo_from_a_sub_folder(self):
        m = make_mission(self.tmp / "m")
        work = git_init(self.tmp / "work")
        (work / ".mission").write_text(str(m) + "\n", encoding="utf-8")
        sub = work / "src" / "deep"
        sub.mkdir(parents=True)
        self.assertEqual(mission.find(str(sub)), m)

    def test_linked_repo_with_spaces_on_both_sides(self):
        m = make_mission(self.tmp / "my mission")
        work = git_init(self.tmp / "work repo")
        (work / ".mission").write_text(str(m) + "\n", encoding="utf-8")
        sub = work / "a b"
        sub.mkdir()
        self.assertEqual(mission.find(str(sub)), m)

    def test_mission_file_without_a_final_newline_and_with_blank_lines(self):
        m = make_mission(self.tmp / "m")
        work = git_init(self.tmp / "work")
        (work / ".mission").write_text("\n  " + str(m) + "  ", encoding="utf-8")
        self.assertEqual(mission.find(str(work)), m)

    def test_repo_with_no_mission_file_is_none(self):
        work = git_init(self.tmp / "work")
        self.assertIsNone(mission.find(str(work)))

    def test_mission_file_pointing_at_a_folder_that_is_not_a_mission_is_an_error(self):
        # A folder with a .mission line is inside a mission. When the mission
        # cannot be read the guards must not conclude there is none.
        notm = self.tmp / "notm"
        notm.mkdir()
        work = git_init(self.tmp / "work")
        (work / ".mission").write_text(str(notm) + "\n", encoding="utf-8")
        with self.assertRaises(mission.MissionError) as raised:
            mission.find(str(work))
        self.assertIn(str(notm), str(raised.exception))
        self.assertIn(str(work / ".mission"), str(raised.exception))

    def test_mission_file_pointing_nowhere_is_an_error(self):
        work = git_init(self.tmp / "work")
        (work / ".mission").write_text(str(self.tmp / "gone") + "\n", encoding="utf-8")
        sub = work / "src"
        sub.mkdir()
        for start in (work, sub):
            with self.assertRaises(mission.MissionError) as raised:
                mission.find(str(start))
            self.assertIn(str(self.tmp / "gone"), str(raised.exception))

    def test_empty_mission_file_is_none_and_an_unreadable_one_is_an_error(self):
        work = git_init(self.tmp / "work")
        (work / ".mission").write_text("", encoding="utf-8")
        self.assertIsNone(mission.find(str(work)))
        (work / ".mission").write_bytes(b"\xff\xfe\x00")
        with self.assertRaises(mission.MissionError):
            mission.find(str(work))

    def test_a_folder_named_mission_is_not_a_link(self):
        work = git_init(self.tmp / "work")
        (work / ".mission").mkdir()
        self.assertIsNone(mission.find(str(work)))

    def test_linked_folder_that_is_not_a_repo(self):
        m = make_mission(self.tmp / "m")
        work = self.tmp / "plain folder"
        (work / "src").mkdir(parents=True)
        (work / ".mission").write_text(str(m) + "\n", encoding="utf-8")
        self.assertEqual(mission.find(str(work / "src")), m)
        self.assertEqual(mission.link(str(work / "src")), work)
        self.assertIsNone(mission.link(str(m)))

    def test_walking_up_wins_over_the_link(self):
        m = make_mission(self.tmp / "m")
        other = make_mission(self.tmp / "other")
        git_init(m)
        (m / ".mission").write_text(str(other) + "\n", encoding="utf-8")
        self.assertEqual(mission.find(str(m)), m)

    def test_the_fixture_mission(self):
        fixture = ROOT / "tests" / "fixtures" / "bodyfat"
        self.assertEqual(mission.find(str(fixture / "log")), fixture)
        self.assertEqual(os.path.isfile(fixture / "facts" / "pointers.md"), True)


def fake_worktree(main, tree, name="w1", relative=False):
    """What `git worktree add` leaves, written by hand: a `.git` file in the
    tree naming a folder inside the main repo's git folder, and in that folder
    a `commondir` file naming the git folder the two share."""
    own = main / ".git" / "worktrees" / name
    own.mkdir(parents=True)
    (own / "commondir").write_text("../..\n", encoding="utf-8")
    tree.mkdir(parents=True, exist_ok=True)
    named = os.path.relpath(str(own), str(tree)) if relative else str(own)
    (tree / ".git").write_text("gitdir: %s\n" % named, encoding="utf-8")
    return tree


class FindThroughAWorktree(unittest.TestCase):
    """.mission is kept out of git, so a worktree of a linked work repo does not
    have it. The worktree's `.git` file says where the main repo is."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.m = make_mission(self.tmp / "my mission")
        self.work = self.tmp / "work repo"
        (self.work / ".git").mkdir(parents=True)
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")

    def test_a_worktree_of_a_linked_repo(self):
        tree = fake_worktree(self.work, self.tmp / "trees" / "fix one")
        (tree / "src").mkdir()
        self.assertFalse((tree / ".mission").exists())
        for start in (tree, tree / "src"):
            self.assertEqual(mission.find(str(start)), self.m)
            # the tree the session is in is the work repo for it: its check,
            # its desks and its commits are the ones that count
            self.assertEqual(mission.link(str(start)), tree)

    def test_a_worktree_kept_inside_the_work_repo(self):
        tree = fake_worktree(self.work, self.work / ".trees" / "w1")
        self.assertEqual(mission.find(str(tree)), self.m)
        self.assertEqual(mission.link(str(tree)), tree)
        self.assertEqual(mission.link(str(self.work)), self.work)

    def test_a_relative_gitdir_line(self):
        tree = fake_worktree(self.work, self.tmp / "trees" / "w1", relative=True)
        self.assertEqual(mission.find(str(tree)), self.m)

    def test_a_worktree_of_the_mission_repo_itself(self):
        # the worktree holds its own copy of facts/pointers.md; the mission is
        # still the main folder, where .env, private/ and the notes are
        (self.m / ".git").mkdir()
        for tree in (self.tmp / "trees" / "m2", self.m / ".trees" / "m3"):
            fake_worktree(self.m, tree, name=tree.name)
            make_mission(tree)
            self.assertEqual(mission.find(str(tree / "facts")), self.m)
            self.assertEqual(mission.link(str(tree / "facts")), tree)
        self.assertIsNone(mission.link(str(self.m)))

    def test_no_process_is_started(self):
        tree = fake_worktree(self.work, self.tmp / "trees" / "w1")
        trouble = FileNotFoundError("git")
        with mock.patch.object(subprocess, "run", side_effect=trouble), \
                mock.patch.object(subprocess, "Popen", side_effect=trouble):
            self.assertEqual(mission.find(str(tree)), self.m)

    def test_a_worktree_of_a_repo_with_no_mission_is_none(self):
        plain = self.tmp / "plain"
        (plain / ".git").mkdir(parents=True)
        tree = fake_worktree(plain, self.tmp / "trees" / "p1")
        self.assertIsNone(mission.find(str(tree)))
        self.assertIsNone(mission.link(str(tree)))

    def test_a_worktree_whose_main_repo_names_a_mission_that_is_gone(self):
        (self.work / ".mission").write_text(str(self.tmp / "gone") + "\n", encoding="utf-8")
        tree = fake_worktree(self.work, self.tmp / "trees" / "w1")
        with self.assertRaises(mission.MissionError):
            mission.find(str(tree))

    def test_a_gitdir_line_that_cannot_be_read_is_an_error(self):
        # the folder may be a worktree of a linked repo; the guards must not
        # conclude that it is in no mission
        tree = self.tmp / "trees" / "w1"
        (tree / "src").mkdir(parents=True)
        for content in (b"", b"\n\n", b"not what git writes\n", b"gitdir:\n", b"gitdir: \xff\xfe\x00\n"):
            (tree / ".git").write_bytes(content)
            for start in (tree, tree / "src"):
                with self.assertRaises(mission.MissionError, msg=repr(content)) as raised:
                    mission.find(str(start))
                self.assertIn(str(tree / ".git"), str(raised.exception))
                with self.assertRaises(mission.MissionError):
                    mission.link(str(start))

    def test_a_gitdir_line_whose_own_folder_is_gone_still_leads_to_the_main_repo(self):
        # the line reads <main>/.git/worktrees/<name>; that folder is gone and
        # the main repo is still there, so its .mission is still the answer
        tree = self.tmp / "trees" / "w1"
        tree.mkdir(parents=True)
        (tree / ".git").write_text("gitdir: %s\n" % (self.work / ".git" / "worktrees" / "w1"),
                                   encoding="utf-8")
        self.assertEqual(mission.find(str(tree)), self.m)
        self.assertEqual(mission.link(str(tree)), tree)
        self.assertEqual(mission.main_folder(str(tree)), self.work)

    def test_a_gitdir_line_leading_nowhere_with_no_mission_in_sight_is_no_mission(self):
        # a main repo that was moved or is not mounted, a submodule whose
        # module folder is gone: nothing says a mission is involved, and the
        # plugin is silent outside missions
        gone = self.tmp / "moved away"
        for named in (str(gone / ".git" / "worktrees" / "w1"), "../../moved away/.git/worktrees/w1",
                      "../.git/modules/sub", str(gone / "somewhere")):
            tree = self.tmp / "trees" / "w1"
            (tree / "src").mkdir(parents=True, exist_ok=True)
            (tree / ".git").write_text("gitdir: %s\n" % named, encoding="utf-8")
            for start in (tree, tree / "src"):
                self.assertIsNone(mission.find(str(start)), named)
                self.assertIsNone(mission.link(str(start)), named)
                self.assertIsNone(mission.main_folder(str(start)), named)

    def test_a_mission_above_a_git_file_leading_nowhere_is_still_found(self):
        sub = self.m / "vendor" / "lib"
        sub.mkdir(parents=True)
        (sub / ".git").write_text("gitdir: ../../.git/modules/lib\n", encoding="utf-8")
        self.assertEqual(mission.find(str(sub)), self.m)
        linked = self.work / "vendor" / "lib"
        linked.mkdir(parents=True)
        (linked / ".git").write_text("gitdir: ../../.git/modules/lib\n", encoding="utf-8")
        self.assertEqual(mission.find(str(linked)), self.m)

    def test_a_worktree_of_the_mission_whose_main_repo_is_gone_is_its_own_mission(self):
        tree = make_mission(self.tmp / "trees" / "m2")
        (tree / ".git").write_text("gitdir: %s\n" % (self.tmp / "moved away" / ".git" / "worktrees" / "m2"),
                                   encoding="utf-8")
        self.assertEqual(mission.find(str(tree / "facts")), tree)

    def test_a_mission_below_a_broken_git_file_is_still_found(self):
        tree = self.tmp / "trees" / "w1"
        tree.mkdir(parents=True)
        (tree / ".git").write_text("junk\n", encoding="utf-8")
        inner = make_mission(tree / "inner")
        self.assertEqual(mission.find(str(inner)), inner)

    def test_a_git_file_that_is_not_a_worktree_is_walked_past(self):
        # a submodule's `.git` file names a folder with no `commondir`
        own = self.work / ".git" / "modules" / "lib"
        own.mkdir(parents=True)
        sub = self.work / "vendor" / "lib"
        sub.mkdir(parents=True)
        (sub / ".git").write_text("gitdir: %s\n" % own, encoding="utf-8")
        self.assertEqual(mission.find(str(sub)), self.m)
        self.assertEqual(mission.link(str(sub)), self.work)

    def test_a_worktree_of_a_bare_repo_is_walked_past(self):
        bare = self.tmp / "store.git"
        own = bare / "worktrees" / "w1"
        own.mkdir(parents=True)
        (own / "commondir").write_text("../..\n", encoding="utf-8")
        tree = self.tmp / "trees" / "b1"
        tree.mkdir(parents=True)
        (tree / ".git").write_text("gitdir: %s\n" % own, encoding="utf-8")
        self.assertIsNone(mission.find(str(tree)))

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_a_worktree_git_made(self):
        work = self.tmp / "real work"
        env = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", str(work)], check=True)
        (work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        with open(str(work / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write(".mission\n")
        subprocess.run(["git"] + env + ["commit", "-q", "--allow-empty", "-m", "one"],
                       cwd=str(work), check=True)
        tree = self.tmp / "real trees" / "w 1"
        subprocess.run(["git", "worktree", "add", "-q", "-b", "w1", str(tree)], cwd=str(work), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertFalse((tree / ".mission").exists())
        self.assertEqual(mission.find(str(tree)), self.m)
        self.assertEqual(mission.link(str(tree)), tree)
        self.assertEqual(mission.main_folder(str(tree)), work)
        self.assertIsNone(mission.main_folder(str(work)))

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_a_worktree_git_made_whose_main_repo_was_moved(self):
        work = self.tmp / "plain work"
        env = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", str(work)], check=True)
        subprocess.run(["git"] + env + ["commit", "-q", "--allow-empty", "-m", "one"],
                       cwd=str(work), check=True)
        tree = self.tmp / "plain trees" / "w 1"
        subprocess.run(["git", "worktree", "add", "-q", "-b", "w1", str(tree)], cwd=str(work), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        work.rename(self.tmp / "plain work moved")
        self.assertIsNone(mission.find(str(tree)))


class WorktreeOfABiggerRepository(unittest.TestCase):
    """One folder of a bigger repository is tied to the mission: `.mission`
    sits below the top of the main checkout. A worktree of that repository does
    not have the file, and a session there starts in the matching folder of the
    tree. Found 2026-12-04 while reproducing the pilot's layout: the file was
    looked for at the top of the main checkout and above it only, so such a
    session had no mission, which means no index and no guard."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.m = make_mission(self.tmp / "my mission")
        self.repo = self.tmp / "company repo"
        (self.repo / ".git").mkdir(parents=True)
        self.work = self.repo / "builds" / "support agent"
        (self.work / "src").mkdir(parents=True)
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        self.tree = fake_worktree(self.repo, self.tmp / "trees" / "fix one")
        self.here = self.tree / "builds" / "support agent"
        (self.here / "src").mkdir(parents=True)

    def test_the_matching_folder_of_the_tree_belongs_to_the_mission(self):
        self.assertFalse((self.here / ".mission").exists())
        for start in (self.here, self.here / "src"):
            self.assertEqual(mission.find(str(start)), self.m)

    def test_its_work_folder_is_the_matching_folder_of_the_tree(self):
        # the check and the desks are tracked files: the tree's own count
        for start in (self.here, self.here / "src"):
            self.assertEqual(mission.link(str(start)), self.here)

    def test_what_git_does_not_track_is_in_the_matching_folder_of_the_main_checkout(self):
        # .env and private/ did not come along; they are beside .mission
        for start in (self.here, self.here / "src"):
            self.assertEqual(mission.main_folder(str(start)), self.work)

    def test_the_rest_of_the_tree_is_governed_no_more_than_the_rest_of_the_main_checkout(self):
        other = self.tree / "builds" / "another"
        other.mkdir()
        (self.repo / "builds" / "another").mkdir()
        for start in (self.tree, self.tree / "builds", other):
            self.assertIsNone(mission.find(str(start)))
            self.assertIsNone(mission.link(str(start)))
        for start in (self.repo, self.repo / "builds", self.repo / "builds" / "another"):
            self.assertIsNone(mission.find(str(start)))

    def test_a_folder_made_in_the_tree_that_the_main_checkout_does_not_have(self):
        new = self.here / "new" / "deeper"
        new.mkdir(parents=True)
        self.assertFalse((self.work / "new").exists())
        self.assertEqual(mission.find(str(new)), self.m)
        self.assertEqual(mission.link(str(new)), self.here)

    def test_a_mission_file_there_that_names_a_mission_that_is_gone_is_an_error(self):
        (self.work / ".mission").write_text(str(self.tmp / "gone") + "\n", encoding="utf-8")
        with self.assertRaises(mission.MissionError):
            mission.find(str(self.here / "src"))
        # and outside the folder it is still no mission, not an error
        self.assertIsNone(mission.find(str(self.tree)))

    def test_no_process_is_started(self):
        trouble = FileNotFoundError("git")
        with mock.patch.object(subprocess, "run", side_effect=trouble), \
                mock.patch.object(subprocess, "Popen", side_effect=trouble):
            self.assertEqual(mission.find(str(self.here / "src")), self.m)
            self.assertEqual(mission.link(str(self.here / "src")), self.here)

    def test_a_tree_kept_inside_the_main_checkout(self):
        # where the harness keeps its own: <repo>/.claude/worktrees/<name>
        tree = fake_worktree(self.repo, self.repo / ".claude" / "worktrees" / "w2", name="w2")
        here = tree / "builds" / "support agent"
        here.mkdir(parents=True)
        self.assertEqual(mission.find(str(here)), self.m)
        self.assertEqual(mission.link(str(here)), here)
        self.assertEqual(mission.main_folder(str(here)), self.work)
        self.assertIsNone(mission.find(str(tree)))

    def test_with_the_mission_file_at_the_top_nothing_changes(self):
        (self.work / ".mission").unlink()
        (self.repo / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        for start in (self.tree, self.here / "src"):
            self.assertEqual(mission.find(str(start)), self.m)
            self.assertEqual(mission.link(str(start)), self.tree)
            self.assertEqual(mission.main_folder(str(start)), self.repo)

    def test_in_the_main_checkout_there_is_no_other_folder_to_look_in(self):
        self.assertEqual(mission.link(str(self.work / "src")), self.work)
        self.assertIsNone(mission.main_folder(str(self.work / "src")))

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_a_worktree_git_made(self):
        repo = self.tmp / "real repo"
        work = repo / "builds" / "support agent"
        (work / "src").mkdir(parents=True)
        (work / "src" / "app.py").write_text("print('hello')\n", encoding="utf-8")
        env = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        with open(str(repo / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write("builds/support agent/.mission\n")
        subprocess.run(["git", "add", "-A"], cwd=str(repo), check=True)
        subprocess.run(["git"] + env + ["commit", "-q", "-m", "one"], cwd=str(repo), check=True)
        tree = self.tmp / "real trees" / "w 1"
        subprocess.run(["git", "worktree", "add", "-q", "-b", "w1", str(tree)], cwd=str(repo), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        here = tree / "builds" / "support agent"
        self.assertTrue((here / "src" / "app.py").is_file())
        self.assertFalse((here / ".mission").exists())
        self.assertEqual(mission.find(str(here / "src")), self.m)
        self.assertEqual(mission.link(str(here / "src")), here)
        self.assertEqual(mission.main_folder(str(here / "src")), work)


if __name__ == "__main__":
    unittest.main()
