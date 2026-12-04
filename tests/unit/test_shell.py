"""The shell reader: lib/acdd/shell.py, which the guard and the ship checks share."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib"))

from acdd import guard  # noqa: E402
from acdd import shell  # noqa: E402
from acdd import shipping  # noqa: E402


class TheReaderLivesApart(unittest.TestCase):
    def test_guard_still_offers_what_callers_import_from_it(self):
        self.assertIs(guard.segments, shell.segments)
        self.assertIs(guard.network, shell.network)
        self.assertIs(guard.NETWORK_CLIENTS, shell.NETWORK_CLIENTS)

    def test_segments_reads_a_compound_command(self):
        self.assertEqual(shell.segments("cd x && FOO=1 curl -d a=b https://other.example | ssh host 'ls'"),
                         ["cd x", "curl -d a=b https://other.example", "ssh host 'ls'"])

    def test_guard_holds_no_shell_reading(self):
        for name in ("_lex", "_word", "_parse", "_chunk", "_strip_leading", "_write_targets",
                     "_egress", "_sends", "_destroys", "_norm"):
            self.assertFalse(hasattr(guard, name), name)
        with open(guard.__file__, encoding="utf-8") as f:
            self.assertNotIn("import shlex", f.read())


class LeadingAssignmentsStayVisible(unittest.TestCase):
    def test_the_words_drop_them_and_env_keeps_them(self):
        seg = shell.parse("GIT_DIR='/x y/.git' FOO=1 git push origin main")[0]
        self.assertEqual(seg.words, ["git", "push", "origin", "main"])
        self.assertEqual(seg.env, [("GIT_DIR", "/x y/.git"), ("FOO", "1")])
        self.assertEqual(seg.text, "git push origin main")

    def test_a_wrapper_between_them_and_the_command_changes_nothing(self):
        for command in ("env GIT_WORK_TREE=/x git push", "GIT_WORK_TREE=/x sudo -u me git push",
                        "env -u HOME GIT_WORK_TREE=/x nice -n 5 git push"):
            seg = shell.parse(command)[0]
            self.assertEqual(seg.words, ["git", "push"], command)
            self.assertEqual(seg.env, [("GIT_WORK_TREE", "/x")], command)

    def test_they_reach_the_commands_a_shell_is_handed(self):
        segs = shell.parse("GIT_DIR=/x/.git bash -c 'cd y && git push'")
        self.assertEqual([s.words for s in segs], [["cd", "y"], ["git", "push"]])
        for seg in segs:
            self.assertEqual(seg.env, [("GIT_DIR", "/x/.git")])

    def test_a_command_with_none_has_none(self):
        self.assertEqual(shell.parse("git push")[0].env, [])
        self.assertEqual(shell.parse("git push FOO=1")[0].env, [])


class APushWhoseRepoTheEnvironmentNames(unittest.TestCase):
    """GIT_DIR and GIT_WORK_TREE move a push the way --git-dir and --work-tree do."""

    def refused(self, command):
        with self.assertRaises(shipping.ShippingError, msg=command) as caught:
            shipping.pushes(command, "/somewhere/else")
        return str(caught.exception)

    def test_each_form_is_refused(self):
        for command in ("GIT_DIR=/x/.git git push",
                        "GIT_WORK_TREE=/x git push",
                        "GIT_DIR='/x y/.git' GIT_WORK_TREE='/x y' git push origin main",
                        "cd /tmp && FOO=1 GIT_DIR=/x/.git git -C . push",
                        "env GIT_DIR=/x/.git git push",
                        "GIT_DIR=/x/.git sudo git push",
                        "GIT_DIR=/x/.git bash -c 'git push'",
                        "export GIT_DIR=/x/.git && git push",
                        "export FOO=1 GIT_WORK_TREE=/x; git push",
                        "GIT_DIR=$ELSEWHERE git push"):
            self.refused(command)

    def test_the_reason_names_the_variable_and_no_value(self):
        reason = self.refused("GIT_DIR=/x/.git git push")
        self.assertIn("GIT_DIR", reason)
        self.assertNotIn("/x/.git", reason)
        self.assertIn("GIT_WORK_TREE", self.refused("GIT_WORK_TREE=/x git push"))

    def test_other_assignments_do_not_refuse(self):
        for command in ("FOO=1 git push", "GIT_TRACE=1 git push", "GIT_SSH_COMMAND='ssh -i k' git push origin",
                        "export FOO=1 && git push", "MY_GIT_DIR=/x git push"):
            self.assertEqual([folder for folder, _ in shipping.pushes(command, "/somewhere/else")],
                             ["/somewhere/else"], command)

    def test_it_only_matters_to_a_push(self):
        self.assertEqual(shipping.pushes("GIT_DIR=/x/.git git status", "/somewhere/else"), [])
        self.assertEqual(shipping.pushes("GIT_DIR=/x/.git git log && ls", "/somewhere/else"), [])


if __name__ == "__main__":
    unittest.main()
