"""The settings `init` writes: deny rules for `.env` and `private/`, and the
harness's sandbox when the owner said yes.

What the documentation says, read on 2026-12-01. Nothing here is from memory.

https://code.claude.com/docs/en/settings
  - Shared project settings are the file `.claude/settings.json`: "Everyone
    working in the folder that contains it. In a git repository, commit it so
    teammates get it". Project local settings are `.claude/settings.local.json`:
    "You, in this one project only"; "if you create it by hand, add it to
    `.gitignore` yourself".
  - "Settings files are strict JSON: a `//` comment or a trailing comma is a
    syntax error".
  - The example block: {"permissions": {"deny": ["Read(./.env)", "Read(./.env.*)"]}}
  - "When you set the same list key ... in more than one file, Claude Code
    combines the lists instead of picking one". "`deny` and `ask` rules apply
    right away" (they do not wait for the folder to be trusted).
  - "Claude Code reads the shared `.claude/settings.json` from the session's
    primary working directory, so to use a file committed at the repository
    root, start Claude Code there." The local file is read and written "at the
    repository root".

https://code.claude.com/docs/en/permissions
  - "To block Claude's file tools from reading a file or directory, add a
    `Read` deny rule for its path, such as `Read(./.env)` or
    `Read(./secrets/**)`".
  - Path forms: `//path` "Absolute path from filesystem root"; `~/path`;
    `/path` "Path relative to the settings source"; `path` or `./path` "Path
    relative to current directory". Gitignore pattern syntax: "`*` matches
    within a single path segment ... while `**` matches across directories".
  - "A `Read` deny rule also blocks the Edit and Write tools on the same path,
    including creating a new file there."
  - "Read and Edit deny rules apply to Claude's built-in file tools. In a Bash
    command Claude Code can analyze, they also apply to redirection targets
    and to file commands it recognizes, such as `cat`, `head`, `tail`, `sed`,
    and `tee`. ... They also don't apply to arbitrary subprocesses that read or
    write files indirectly, like a Python or Node script that opens files
    itself."
  - "If a tool is denied at any level, no other level can allow it."

https://code.claude.com/docs/en/sandboxing
  - Keys: `sandbox.enabled` (boolean, off by default) and
    `sandbox.network.allowedDomains`, example
    "allowedDomains": ["github.com", "*.npmjs.org"]. "An `allowedDomains`
    entry with no port allows every port on that host."
  - "The sandbox covers shell commands only": Bash, PowerShell and Monitor
    commands and the processes they start. File tools, MCP servers and hooks
    run outside it. It "runs on macOS, Linux, and WSL2".
  - A host outside the allowed domains: the command "waits for a decision";
    Manual, acceptEdits and plan mode prompt, dontAsk refuses,
    bypassPermissions allows. `sandbox.network.strictAllowlist` refuses in
    every mode, and the settings reference
    (https://code.claude.com/docs/en/settings-reference) gives its scope as
    "User or managed", so a project file cannot set it and this script does
    not write it.
  - `sandbox.filesystem.allowWrite`, example "allowWrite": ["~/.kube",
    "/tmp/build"]: "By default, sandboxed commands can write to the current
    working directory, the per-user temp directory, and any directories
    you've added." Sandbox paths "use standard conventions: `/tmp/build` is
    absolute", unlike Read and Edit rules.
  - Protected paths: the sandbox denies sandboxed commands writes to "the
    `.claude` settings files", even inside writable folders.

Not found on those pages, so not relied on: whether a rule's path may hold a
space, and any wildcard in `allowedDomains` other than a leading `*.`.

Read again on 2026-12-04, for a work folder that is one folder of a bigger
repository (the `.mission` file below the top of the repo).

https://code.claude.com/docs/en/settings, "Where Claude Code keeps the local
file in a git repository":
  - "If you start Claude Code in a subdirectory of a git repository, it reads
    and writes that file at the repository root and applies the approval
    across the whole repository." "In a worktree, it uses the file at the main
    checkout's root."
  - "When the file stays with `.claude/settings.json` instead: outside a git
    repository, when the repository root is your home directory, on Windows,
    or when the repository root or its `.git` or `.claude` entry isn't owned
    by your user."
  - "Before v2.1.211, Claude Code kept the file in the starting directory. It
    still reads a file an earlier version left there alongside the root file;
    where both set the same key, the root's value applies, and permission
    rules from both files apply."

https://code.claude.com/docs/en/permissions, "Where output styles, hooks, and
local settings load from":
  - "Hooks and other `.claude/settings.json` keys load from the current
    working directory's `.claude/` folder with no parent-directory fallback".
  - "Local settings rules anchor at the session's primary working directory,
    not at the repository root where Claude Code stores the file."
"""
import importlib.machinery
import importlib.util
import json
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

from acdd import files  # noqa: E402
from acdd import settings  # noqa: E402

SCRIPT = ROOT / "bin" / "acdd-settings"

DENY = ["Read(./.env)", "Read(./private/**)"]

POINTERS = """## mail
what: the owner's mailbox
reach: tool:mcp__mail__*, host:smtp.example.com

## site
what: the public site
reach: host:Deploy.example.com, host:*.cdn.example.com, cmd:rsync
read-only: host:status.example.com

## log
what: where measurements are kept
reach: host:smtp.example.com, host:api*.example.com
"""


def pointer(name, *reach):
    return files.Pointer(name=name, reach=list(reach))


class Hosts(unittest.TestCase):
    def test_hosts_come_from_reach_lines_sorted_and_once(self):
        ps = [pointer("mail", "tool:mcp__mail__*", "host:smtp.example.com"),
              pointer("site", "host:deploy.example.com", "cmd:rsync"),
              pointer("log", "host:smtp.example.com", "host: api.example.com ")]
        self.assertEqual(settings.hosts(ps),
                         ["api.example.com", "deploy.example.com", "smtp.example.com"])

    def test_no_pointers_no_hosts(self):
        self.assertEqual(settings.hosts([]), [])

    def test_case_is_folded_and_a_leading_wildcard_is_kept(self):
        ps = [pointer("site", "host:Deploy.Example.com", "host:*.cdn.example.com")]
        self.assertEqual(settings.hosts(ps), ["*.cdn.example.com", "deploy.example.com"])

    def test_only_reach_counts(self):
        p = pointer("site", "host:deploy.example.com")
        p.read_only = ["host:status.example.com"]
        self.assertEqual(settings.hosts([p]), ["deploy.example.com"])

    def test_a_form_the_sandbox_page_does_not_document_is_left_out_and_named(self):
        ps = [pointer("log", "host:api*.example.com", "host:example.com/path", "host:ok.example.com")]
        self.assertEqual(settings.hosts(ps), ["ok.example.com"])
        self.assertEqual(settings.left_out(ps), ["api*.example.com", "example.com/path"])

    def test_a_port_is_kept(self):
        self.assertEqual(settings.hosts([pointer("db", "host:127.0.0.1:8080")]), ["127.0.0.1:8080"])


class Merge(unittest.TestCase):
    def test_empty_file_gets_the_deny_rules_and_nothing_else(self):
        self.assertEqual(settings.merge({}, ["smtp.example.com"], False),
                         {"permissions": {"deny": DENY}})

    def test_sandbox_turns_it_on_with_the_hosts(self):
        out = settings.merge({}, ["a.example.com", "b.example.com"], True)
        self.assertEqual(out, {
            "permissions": {"deny": DENY},
            "sandbox": {"enabled": True,
                        "network": {"allowedDomains": ["a.example.com", "b.example.com"]}},
        })

    def test_unrelated_keys_are_kept(self):
        before = {"model": "some-alias", "hooks": {"Stop": []},
                  "permissions": {"allow": ["Bash(ls)"], "defaultMode": "plan"},
                  "sandbox": {"excludedCommands": ["docker *"], "network": {"allowLocalBinding": True}}}
        out = settings.merge(before, ["a.example.com"], True)
        self.assertEqual(out["model"], "some-alias")
        self.assertEqual(out["hooks"], {"Stop": []})
        self.assertEqual(out["permissions"]["allow"], ["Bash(ls)"])
        self.assertEqual(out["permissions"]["defaultMode"], "plan")
        self.assertEqual(out["sandbox"]["excludedCommands"], ["docker *"])
        self.assertTrue(out["sandbox"]["network"]["allowLocalBinding"])
        self.assertEqual(out["sandbox"]["network"]["allowedDomains"], ["a.example.com"])

    def test_an_existing_deny_list_is_added_to_not_replaced(self):
        before = {"permissions": {"deny": ["Bash(rm -rf *)", "Read(./.env)"]}}
        out = settings.merge(before, [], False)
        self.assertEqual(out["permissions"]["deny"],
                         ["Bash(rm -rf *)", "Read(./.env)", "Read(./private/**)"])

    def test_existing_domains_are_kept_and_new_ones_added_once(self):
        before = {"sandbox": {"network": {"allowedDomains": ["z.example.com", "a.example.com"]}}}
        out = settings.merge(before, ["a.example.com", "b.example.com"], True)
        self.assertEqual(out["sandbox"]["network"]["allowedDomains"],
                         ["z.example.com", "a.example.com", "b.example.com"])

    def test_the_input_is_not_changed(self):
        before = {"permissions": {"deny": ["Bash(x)"]}}
        settings.merge(before, ["a.example.com"], True)
        self.assertEqual(before, {"permissions": {"deny": ["Bash(x)"]}})

    def test_twice_is_the_same_as_once(self):
        once = settings.merge({"model": "m"}, ["a.example.com"], True)
        self.assertEqual(settings.merge(once, ["a.example.com"], True), once)

    def test_without_the_flag_a_sandbox_block_is_left_as_it_is(self):
        before = {"sandbox": {"enabled": True, "network": {"allowedDomains": ["a.example.com"]}}}
        out = settings.merge(before, ["b.example.com"], False)
        self.assertEqual(out["sandbox"], before["sandbox"])

    def test_extra_deny_rules_are_added_after_the_two(self):
        out = settings.merge({}, [], False, extra_deny=["Read(//m/.env)"])
        self.assertEqual(out["permissions"]["deny"], DENY + ["Read(//m/.env)"])

    def test_the_two_rules_that_follow_the_current_folder_can_be_left_out(self):
        out = settings.merge({}, [], False, extra_deny=["Read(//m/.env)"], relative=False)
        self.assertEqual(out["permissions"]["deny"], ["Read(//m/.env)"])
        # one already in the file is the owner's, and stays
        kept = settings.merge({"permissions": {"deny": ["Read(./.env)"]}}, [], False, relative=False)
        self.assertEqual(kept["permissions"]["deny"], ["Read(./.env)"])

    def test_a_folder_commands_may_write_is_added_only_with_the_sandbox(self):
        out = settings.merge({}, [], True, allow_write=["/tmp/my mission"])
        self.assertEqual(out["sandbox"]["filesystem"]["allowWrite"], ["/tmp/my mission"])
        self.assertEqual(settings.merge(out, [], True, allow_write=["/tmp/my mission"]), out)
        self.assertNotIn("sandbox", settings.merge({}, [], False, allow_write=["/tmp/my mission"]))
        with self.assertRaises(settings.SettingsError):
            settings.merge({"sandbox": {"filesystem": {"allowWrite": "/x"}}}, [], True, allow_write=["/y"])

    def test_a_key_of_the_wrong_shape_is_not_overwritten(self):
        for before in ({"permissions": "ask"}, {"permissions": {"deny": "Read(./.env)"}},
                       {"sandbox": True}, {"sandbox": {"network": []}},
                       {"sandbox": {"network": {"allowedDomains": "a.example.com"}}}):
            with self.assertRaises(settings.SettingsError, msg=before):
                settings.merge(before, ["a.example.com"], True)
        with self.assertRaises(settings.SettingsError):
            settings.merge(["not", "an", "object"], [], False)


class DenyRulesForAnotherFolder(unittest.TestCase):
    """https://code.claude.com/docs/en/permissions, read 2026-12-04 for
    Windows: "paths are normalized to POSIX form before matching.
    `C:\\Users\\alice` becomes `/c/Users/alice`, so use `//c/**/.env` to match
    `.env` files anywhere on that drive." """

    def test_a_path_from_the_root_gets_two_slashes(self):
        self.assertEqual(settings.deny_for("/home/ana/my mission"),
                         ["Read(//home/ana/my mission/.env)", "Read(//home/ana/my mission/private/**)"])

    def test_a_windows_path_is_written_the_way_the_harness_matches_it(self):
        want = ["Read(//c/Users/ana/my coach/.env)", "Read(//c/Users/ana/my coach/private/**)"]
        for spelled in ("C:\\Users\\ana\\my coach", "C:/Users/ana/my coach", "c:\\Users\\ana\\my coach\\"):
            self.assertEqual(settings.deny_for(spelled), want, spelled)


class Base(unittest.TestCase):
    name = "mission"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.m = self.tmp / self.name
        (self.m / "facts").mkdir(parents=True)
        (self.m / "facts" / "pointers.md").write_text(POINTERS, encoding="utf-8")
        self.file = self.m / ".claude" / "settings.json"

    def run_cli(self, *args, cwd=None, env=None):
        return subprocess.run([sys.executable, str(SCRIPT)] + [str(a) for a in args],
                              cwd=str(cwd or self.m), capture_output=True, text=True, timeout=60,
                              env=env)

    def read(self, path=None):
        return json.loads((path or self.file).read_text(encoding="utf-8"))


class Script(Base):
    def test_day_one_writes_the_deny_rules_to_the_shared_project_file(self):
        r = self.run_cli()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(), {"permissions": {"deny": DENY}})
        self.assertIn(".claude/settings.json", r.stdout)

    def test_sandbox_adds_the_hosts_of_the_pointers(self):
        r = self.run_cli("--sandbox")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = self.read()
        self.assertTrue(got["sandbox"]["enabled"])
        self.assertEqual(got["sandbox"]["network"]["allowedDomains"],
                         ["*.cdn.example.com", "deploy.example.com", "smtp.example.com"])
        # the one reach line the sandbox page has no form for is named, not dropped silently
        self.assertIn("api*.example.com", r.stdout + r.stderr)

    def test_run_twice_gives_the_same_file(self):
        self.run_cli("--sandbox")
        first = self.file.read_bytes()
        r = self.run_cli("--sandbox")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.file.read_bytes(), first)

    def test_a_file_already_complete_is_not_rewritten(self):
        text = '{"permissions": {"deny": ["Read(./.env)",   "Read(./private/**)"]}}'
        self.file.parent.mkdir()
        self.file.write_text(text, encoding="utf-8")
        self.assertEqual(self.run_cli().returncode, 0)
        self.assertEqual(self.file.read_text(encoding="utf-8"), text)

    def test_what_the_owner_set_is_kept(self):
        self.file.parent.mkdir()
        self.file.write_text(json.dumps({"model": "some-alias",
                                         "permissions": {"deny": ["Bash(rm -rf *)"]}}), encoding="utf-8")
        self.assertEqual(self.run_cli("--sandbox").returncode, 0)
        got = self.read()
        self.assertEqual(got["model"], "some-alias")
        self.assertEqual(got["permissions"]["deny"], ["Bash(rm -rf *)"] + DENY)

    def test_print_shows_the_result_and_writes_nothing(self):
        r = self.run_cli("--sandbox", "--print")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["sandbox"]["enabled"])
        self.assertFalse(self.file.exists())
        self.assertFalse(self.file.parent.exists())

    def test_a_file_that_is_not_json_is_left_alone(self):
        text = '{"permissions": {"deny": [  // mine\n'
        self.file.parent.mkdir()
        self.file.write_text(text, encoding="utf-8")
        for args in ((), ("--sandbox",), ("--print",)):
            r = self.run_cli(*args)
            self.assertEqual(r.returncode, 1, args)
            self.assertIn("not valid JSON", r.stderr)
            self.assertIn("left as it is", r.stderr)
            self.assertEqual(r.stdout, "")
        self.assertEqual(self.file.read_text(encoding="utf-8"), text)

    def test_a_key_of_the_wrong_shape_leaves_the_file_alone(self):
        text = '{"permissions": "ask"}'
        self.file.parent.mkdir()
        self.file.write_text(text, encoding="utf-8")
        r = self.run_cli()
        self.assertEqual(r.returncode, 1)
        self.assertIn("permissions", r.stderr)
        self.assertEqual(self.file.read_text(encoding="utf-8"), text)

    def test_from_a_sub_folder_it_writes_at_the_mission_root(self):
        sub = self.m / "log" / "2026"
        sub.mkdir(parents=True)
        self.assertEqual(self.run_cli(cwd=sub).returncode, 0)
        self.assertTrue(self.file.is_file())
        self.assertFalse((sub / ".claude").exists())

    def test_outside_a_mission_it_writes_nothing(self):
        other = self.tmp / "elsewhere"
        other.mkdir()
        r = self.run_cli(cwd=other)
        self.assertEqual(r.returncode, 2)
        self.assertIn("no mission", r.stderr)
        self.assertFalse((other / ".claude").exists())

    def test_pointers_that_cannot_be_read_stop_the_sandbox(self):
        (self.m / "facts" / "pointers.md").write_bytes(b"\xff\xfe not text")
        r = self.run_cli("--sandbox")
        self.assertEqual(r.returncode, 1)
        self.assertIn("facts/pointers.md", r.stderr)
        self.assertFalse(self.file.exists())

    def test_an_unknown_option_is_refused(self):
        r = self.run_cli("--force")
        self.assertEqual(r.returncode, 2)
        self.assertFalse(self.file.exists())

    def test_a_file_that_cannot_be_written_says_so(self):
        self.file.parent.mkdir()
        self.file.parent.chmod(0o500)
        self.addCleanup(self.file.parent.chmod, 0o700)
        r = self.run_cli()
        self.assertEqual(r.returncode, 1)
        self.assertIn("could not be written", r.stderr)


class PathWithASpace(Script):
    name = "my mission"


class LinkedRepo(Base):
    """A work repo others can read: the hosts are the owner's, so they go in
    the file the documentation keeps to one person, and the mission's own
    `.env` and `private/` are named by their full path."""
    name = "my mission"

    def setUp(self):
        super().setUp()
        self.work = self.tmp / "work repo"
        (self.work / ".git" / "info").mkdir(parents=True)
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        self.local = self.work / ".claude" / "settings.local.json"

    def test_it_writes_the_local_file_of_the_work_repo(self):
        r = self.run_cli("--sandbox", cwd=self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.work / ".claude" / "settings.json").exists())
        self.assertFalse(self.file.exists())
        got = self.read(self.local)
        # `./` follows the current directory, so the work repo's own two are
        # named by full path as well: a session started in a sub-folder reads
        # this same file from the repo root
        self.assertEqual(got["permissions"]["deny"],
                         DENY + ["Read(/%s/.env)" % self.m, "Read(/%s/private/**)" % self.m,
                                 "Read(/%s/.env)" % self.work, "Read(/%s/private/**)" % self.work])
        self.assertIn("smtp.example.com", got["sandbox"]["network"]["allowedDomains"])
        # the mission folder is outside the folder the session starts in, and the
        # sandbox lets commands write only there, so a commit in the mission needs this
        self.assertEqual(got["sandbox"]["filesystem"]["allowWrite"], [str(self.m)])

    def test_without_the_sandbox_no_sandbox_key_is_written(self):
        self.assertEqual(self.run_cli(cwd=self.work).returncode, 0)
        self.assertNotIn("sandbox", self.read(self.local))

    def test_the_local_file_is_kept_out_of_git(self):
        self.run_cli(cwd=self.work)
        self.run_cli(cwd=self.work)
        lines = (self.work / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines.count(".claude/settings.local.json"), 1)

    def test_an_exclude_file_already_there_is_added_to(self):
        exclude = self.work / ".git" / "info" / "exclude"
        exclude.write_text(".mission", encoding="utf-8")  # no newline at the end
        self.run_cli(cwd=self.work)
        self.assertEqual(exclude.read_text(encoding="utf-8").splitlines(),
                         [".mission", ".claude/settings.local.json"])

    def test_a_link_to_a_mission_that_is_gone_writes_nothing(self):
        (self.work / ".mission").write_text(str(self.tmp / "gone") + "\n", encoding="utf-8")
        r = self.run_cli(cwd=self.work)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(self.local.exists())


def fake_worktree(main, tree, name="w1"):
    """What `git worktree add` leaves, written by hand (see test_mission.py)."""
    own = main / ".git" / "worktrees" / name
    own.mkdir(parents=True)
    (own / "commondir").write_text("../..\n", encoding="utf-8")
    tree.mkdir(parents=True, exist_ok=True)
    (tree / ".git").write_text("gitdir: %s\n" % own, encoding="utf-8")
    return tree


class Worktree(LinkedRepo):
    """https://code.claude.com/docs/en/settings, "Where Claude Code keeps the
    local file in a git repository", read 2026-12-01: "If you start Claude
    Code in a subdirectory of a git repository, it reads and writes that file
    at the repository root ... In a worktree, it uses the file at the main
    checkout's root." And: "Paths in the file don't anchor at the repository
    root: a permission rule that starts with `/` or a relative sandbox path
    anchors at the session's primary working directory instead." The
    permissions page gives `./path` as "Path relative to current directory",
    so what is in the main checkout is named by its full path."""

    def test_from_a_worktree_of_the_work_repo_it_writes_the_main_checkouts_local_file(self):
        tree = fake_worktree(self.work, self.tmp / "trees" / "w 1")
        (tree / "src").mkdir()
        r = self.run_cli("--sandbox", cwd=tree / "src")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((tree / ".claude").exists())
        self.assertIn("wrote %s" % self.local, r.stdout)
        got = self.read(self.local)
        self.assertEqual(got["permissions"]["deny"],
                         DENY + ["Read(/%s/.env)" % self.m, "Read(/%s/private/**)" % self.m,
                                 "Read(/%s/.env)" % self.work, "Read(/%s/private/**)" % self.work])
        self.assertEqual(got["sandbox"]["filesystem"]["allowWrite"], [str(self.m)])
        lines = (self.work / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines.count(".claude/settings.local.json"), 1)
        self.assertNotIn("by hand", r.stdout)
        # it says the file is the main checkout's and so reaches every session of the repo
        self.assertIn("main checkout", r.stdout)

    def test_from_a_worktree_of_the_mission_the_main_folder_is_not_made_writable(self):
        (self.m / ".git" / "info").mkdir(parents=True)
        tree = fake_worktree(self.m, self.tmp / "tries", name="tries")
        (tree / "facts").mkdir()
        (tree / "facts" / "pointers.md").write_text(POINTERS, encoding="utf-8")
        r = self.run_cli("--sandbox", cwd=tree)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((tree / ".claude").exists())
        local = self.m / ".claude" / "settings.local.json"
        got = self.read(local)
        self.assertTrue(got["sandbox"]["enabled"])
        # shell commands in the copy stay in the copy
        self.assertNotIn("filesystem", got["sandbox"])
        self.assertNotIn("may also write", r.stdout)
        self.assertEqual(got["permissions"]["deny"],
                         DENY + ["Read(/%s/.env)" % self.m, "Read(/%s/private/**)" % self.m])
        lines = (self.m / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines.count(".claude/settings.local.json"), 1)
        self.assertNotIn("by hand", r.stdout)


class LinkedFolderOutsideAnyRepo(Base):
    """A work folder that is in no git repository: the settings page keeps the
    local file in the starting folder there, and there is no git to keep it
    out of."""

    def setUp(self):
        super().setUp()
        self.work = self.tmp / "plain folder"
        self.work.mkdir()
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")

    def test_the_file_stays_in_the_folder_and_nothing_is_said_about_git(self):
        r = self.run_cli(cwd=self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.work / ".claude" / "settings.local.json").is_file())
        self.assertNotIn("exclude", r.stdout)
        self.assertNotIn("by hand", r.stdout)


class LinkedSubFolder(Base):
    """One folder of a bigger repository is tied to the mission: `.mission`
    sits below the top of the repo (2026-12-02, in the pilot: the file landed
    in the sub-folder and could not be kept out of git). The harness keeps one
    local file for the whole repository, at its top, so that is where the
    rules go, and only the ones that name the mission's own paths."""
    name = "my mission"

    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "company repo"
        (self.repo / ".git" / "info").mkdir(parents=True)
        self.work = self.repo / "builds" / "support agent"
        self.work.mkdir(parents=True)
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        self.local = self.repo / ".claude" / "settings.local.json"
        self.named = ["Read(/%s/.env)" % self.m, "Read(/%s/private/**)" % self.m,
                      "Read(/%s/.env)" % self.work, "Read(/%s/private/**)" % self.work]

    def exclude_lines(self):
        return (self.repo / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()

    def test_it_writes_the_local_file_at_the_top_of_the_repository(self):
        r = self.run_cli(cwd=self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.local.is_file())
        self.assertFalse((self.work / ".claude").exists())
        self.assertIn("wrote %s" % self.local, r.stdout)

    def test_only_rules_that_name_the_missions_own_paths_are_written(self):
        # `./` follows the folder a session starts in, and every session in the
        # repository reads this file: the two relative rules would reach folders
        # that are not the mission's
        self.run_cli(cwd=self.work)
        self.assertEqual(self.read(self.local)["permissions"]["deny"], self.named)

    def test_the_folder_is_the_one_that_holds_the_link_wherever_it_is_run(self):
        deeper = self.work / "service" / "tests"
        deeper.mkdir(parents=True)
        self.assertEqual(self.run_cli(cwd=deeper).returncode, 0)
        self.assertEqual(self.read(self.local)["permissions"]["deny"], self.named)
        self.assertFalse((deeper / ".claude").exists())

    def test_what_the_file_at_the_top_already_holds_is_kept(self):
        self.local.parent.mkdir()
        self.local.write_text(json.dumps({"permissions": {"allow": ["Bash(ssh *)"]}}), encoding="utf-8")
        self.assertEqual(self.run_cli(cwd=self.work).returncode, 0)
        got = self.read(self.local)
        self.assertEqual(got["permissions"]["allow"], ["Bash(ssh *)"])
        self.assertEqual(got["permissions"]["deny"], self.named)

    def test_the_file_is_kept_out_of_git_at_the_top(self):
        r = self.run_cli(cwd=self.work)
        self.run_cli(cwd=self.work)
        self.assertEqual(self.exclude_lines().count(".claude/settings.local.json"), 1)
        self.assertNotIn("by hand", r.stdout)

    def test_it_says_that_every_session_in_the_repository_reads_it(self):
        r = self.run_cli(cwd=self.work)
        said = [line for line in r.stdout.splitlines() if "every session" in line]
        self.assertEqual(len(said), 1, r.stdout)
        self.assertIn(str(self.repo), said[0])
        # and the line that lists the rules lists the ones that were written
        rules = [line for line in r.stdout.splitlines() if line.startswith("deny rules:")]
        self.assertEqual(rules, ["deny rules: " + ", ".join(self.named)])

    def test_the_sandbox_goes_to_the_same_file_and_its_reach_is_said(self):
        r = self.run_cli("--sandbox", cwd=self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = self.read(self.local)
        self.assertTrue(got["sandbox"]["enabled"])
        self.assertEqual(got["sandbox"]["filesystem"]["allowWrite"], [str(self.m)])
        said = [line for line in r.stdout.splitlines() if line.startswith("sandbox on")]
        self.assertEqual(len(said), 1, r.stdout)
        self.assertIn("every session in %s" % self.repo, said[0])

    def test_a_file_an_earlier_run_left_in_the_folder_is_named_and_left_alone(self):
        old = self.work / ".claude" / "settings.local.json"
        old.parent.mkdir()
        text = '{"permissions": {"deny": ["Read(./.env)"]}, "sandbox": {"enabled": true}}'
        old.write_text(text, encoding="utf-8")
        r = self.run_cli(cwd=self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(old.read_text(encoding="utf-8"), text)
        self.assertIn(str(old), r.stdout)
        # what it holds is not carried to the top: a sandbox said yes to for one
        # folder is not turned on for the whole repository
        self.assertNotIn("sandbox", self.read(self.local))
        # it holds the mission's path and maybe its hosts, so it is kept out of git as well
        self.assertEqual(sorted(self.exclude_lines()),
                         [".claude/settings.local.json", "builds/support agent/.claude/settings.local.json"])

    def test_from_a_worktree_of_that_repository_it_is_the_main_checkouts_file(self):
        # found 2026-12-04: from such a worktree the script found no mission.
        # What git does not track (.env, private/, this file) is in the main
        # checkout, and the page says the harness uses its local file in a tree.
        tree = fake_worktree(self.repo, self.tmp / "trees" / "w 1")
        here = tree / "builds" / "support agent" / "service"
        here.mkdir(parents=True)
        r = self.run_cli(cwd=here)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("wrote %s" % self.local, r.stdout)
        # the paths named are the main checkout's, where the files are
        self.assertEqual(self.read(self.local)["permissions"]["deny"], self.named)
        self.assertFalse((tree / ".claude").exists())
        self.assertFalse((tree / "builds" / "support agent" / ".claude").exists())
        self.assertEqual(self.exclude_lines(), [".claude/settings.local.json"])
        self.assertIn("main checkout", r.stdout)
        self.assertIn("every session in %s" % self.repo, r.stdout)

    def test_print_writes_nothing_at_the_top_either(self):
        r = self.run_cli("--print", cwd=self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["permissions"]["deny"], self.named)
        self.assertFalse(self.local.parent.exists())
        self.assertFalse((self.repo / ".git" / "info" / "exclude").exists())

    def test_a_repository_at_the_home_folder_keeps_the_file_in_the_starting_folder(self):
        # the settings page: the file stays beside settings.json "when the
        # repository root is your home directory"
        r = self.run_cli(cwd=self.work, env=dict(os.environ, HOME=str(self.repo)))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.local.exists())
        kept = self.work / ".claude" / "settings.local.json"
        # in the folder sessions start in, `./` is that folder: the two relative rules hold
        self.assertEqual(self.read(kept)["permissions"]["deny"], DENY + self.named)
        self.assertEqual(self.exclude_lines(), ["builds/support agent/.claude/settings.local.json"])
        self.assertNotIn("every session", r.stdout)


def load_script():
    loader = importlib.machinery.SourceFileLoader("acdd_settings_script", str(SCRIPT))
    spec = importlib.util.spec_from_loader("acdd_settings_script", loader)
    module = importlib.util.module_from_spec(spec)
    was = sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # no cache folder inside the plugin's bin/
    try:
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = was
    return module


class WhereTheHarnessKeepsTheLocalFile(unittest.TestCase):
    """`local_folder(start)` gives (the folder whose local file the harness
    uses for a session started in `start`, the top of the repository `start`
    is in). The cases are the settings page's, quoted at the top."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.repo = self.tmp / "repo"
        (self.repo / ".git").mkdir(parents=True)
        self.work = self.repo / "a" / "b c"
        self.work.mkdir(parents=True)
        self.script = load_script()

    def test_in_a_sub_folder_it_is_the_top_of_the_repository(self):
        self.assertEqual(self.script.local_folder(str(self.work)), (str(self.repo), str(self.repo)))

    def test_at_the_top_it_is_that_folder(self):
        self.assertEqual(self.script.local_folder(str(self.repo)), (str(self.repo), str(self.repo)))

    def test_the_nearest_repository_is_the_one(self):
        (self.work / ".git").write_text("gitdir: ../../.git/modules/b\n", encoding="utf-8")  # a submodule
        self.assertEqual(self.script.local_folder(str(self.work)), (str(self.work), str(self.work)))

    def test_outside_a_repository_it_is_the_starting_folder(self):
        plain = self.tmp / "plain" / "x"
        plain.mkdir(parents=True)
        self.assertEqual(self.script.local_folder(str(plain)), (str(plain), None))

    def test_a_repository_at_the_home_folder(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.repo)}):
            self.assertEqual(self.script.local_folder(str(self.work)), (str(self.work), str(self.repo)))

    def test_a_top_git_entry_or_claude_entry_that_is_not_the_users(self):
        (self.repo / ".claude").mkdir()
        for entry in (self.repo, self.repo / ".git", self.repo / ".claude"):
            with mock.patch.object(self.script, "mine", lambda path, entry=entry: path != str(entry)):
                self.assertEqual(self.script.local_folder(str(self.work)), (str(self.work), str(self.repo)),
                                 entry)

    def test_what_is_the_users_is_told_by_its_owner(self):
        self.assertTrue(self.script.mine(str(self.repo)))
        if os.getuid() != 0:
            self.assertFalse(self.script.mine(os.sep))  # the filesystem root is not a user's
        self.assertFalse(self.script.mine(str(self.tmp / "not there")))

    def test_on_windows_it_is_the_starting_folder(self):
        with mock.patch.object(self.script, "WINDOWS", True):
            self.assertEqual(self.script.local_folder(str(self.work)), (str(self.work), str(self.repo)))


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class ALocalFileGitAlreadyTracks(Base):
    """An exclude line does not hide a file git already tracks: what is written
    into it (the mission's path, its hosts) would be committed with the rest."""
    name = "my mission"

    def setUp(self):
        super().setUp()
        self.work = self.tmp / "work repo"
        self.local = self.work / ".claude" / "settings.local.json"
        self.local.parent.mkdir(parents=True)
        self.local.write_text("{}\n", encoding="utf-8")
        self.git("init", "-q")
        # forced: a machine's own ignore list usually names this file already
        self.git("add", "-f", ".claude/settings.local.json")
        self.git("commit", "-q", "-m", "start")
        (self.work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")

    def git(self, *args):
        done = subprocess.run(
            ["git", "-C", str(self.work), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
             "-c", "commit.gpgsign=false", *args], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_it_is_left_as_it_is_and_the_owner_is_told_why(self):
        r = self.run_cli("--sandbox", cwd=self.work)
        self.assertEqual(r.returncode, 1)
        self.assertIn("tracked by git", r.stderr)
        self.assertIn("git rm --cached", r.stderr)
        self.assertEqual(self.local.read_text(encoding="utf-8"), "{}\n")
        self.assertEqual(self.git("status", "--porcelain", "--", ".claude"), "")

    def test_print_still_shows_what_would_be_written(self):
        r = self.run_cli("--sandbox", "--print", cwd=self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("my mission", r.stdout)

    def test_once_git_no_longer_tracks_it_the_file_is_written(self):
        self.git("rm", "-q", "--cached", ".claude/settings.local.json")
        r = self.run_cli("--sandbox", cwd=self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("my mission", self.local.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
