"""The eleven acceptance scenarios of the design (section 10), numbered as there.

Each builds a mission in a temporary folder and drives the plugin only through
its executables in bin/, with the JSON a hook would get. Nothing here imports
the library. The checks that need a real session are in LIVE.md beside this
file.
"""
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
BIN = ROOT / "bin"
FIXTURE = ROOT / "tests" / "fixtures" / "bodyfat"
LIVE = ROOT / "tests" / "acceptance" / "LIVE.md"
GIT = shutil.which("git")

BLOCKER_2 = ("2. Without the owner's yes or a matching authorization: disclosing or publishing, "
             "changing a live system, committing money, or destroying something that has no copy.")

SITE_POINTER = """
## site
what: the public page, deployed from the main branch of its remote
reach: cmd:git push, tool:mcp__site__*
read-only: tool:mcp__site__get*
ship: cmd:git push, tool:mcp__site__publish*
"""

SITE_ALLOW = """
> "Pushing the page is fine once the checks are green." (2026-11-25)
allow: site cmd:git push
"""

# Put together at run time so no line of this file is one a scanner stops on.
ENV_VALUE = "hunter2-" + "correct-horse"

# A mailbox anybody can write to, and a page a standing line lets the agent publish.
INBOX_LINE = "others-text: yes\n"
PAGE_POINTER = """
## page
what: the public page with the weekly numbers
reach: tool:mcp__page__*
read-only: tool:mcp__page__get*
ship: tool:mcp__page__publish*
"""
PAGE_ALLOW = """
> "Putting the weekly numbers on the page is fine." (2026-11-25)
allow: page tool:mcp__page__publish*
"""
PAUSE = "this session read text from %s; standing authorizations are paused until a new session"

SEND = {"to": "coach@trainer.example", "subject": "Week 1", "body": "94.0 kg this morning."}

REFERENCE = re.compile(r"\[([^\]]+)\]\([^)\s]+\.csv#[^)]*\)")


class Scenario(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        # a space in the path, on purpose: every mission path may have one
        self.m = self.tmp / "my mission"
        shutil.copytree(str(FIXTURE), str(self.m))

    # ------------------------------------------------------------ files and git

    def put(self, rel, text, mode=None, root=None):
        p = Path(root or self.m) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        if mode is not None:
            p.chmod(mode)
        return p

    def add(self, rel, text):
        p = self.m / rel
        p.write_text(p.read_text(encoding="utf-8") + text, encoding="utf-8")

    def check(self, rel, marker, code=0):
        """An executable check that leaves `marker` when it runs."""
        self.put(rel, '#!/bin/sh\ntouch "%s"\nexit %d\n' % (self.tmp / marker, code), 0o755)

    def ran(self, marker):
        return (self.tmp / marker).exists()

    def git(self, *args, cwd=None):
        return subprocess.run(
            [GIT, "-c", "user.name=t", "-c", "user.email=t@example.com",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"] + list(args),
            cwd=str(cwd or self.m), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True).stdout

    def commit(self, message, cwd=None):
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "--allow-empty", "-m", message, cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd).strip()

    def start_repo(self, cwd=None):
        self.git("init", "-q", cwd=cwd)
        self.commit("Day one", cwd=cwd)

    def remote(self):
        """A bare remote the mission's branch follows, with everything pushed."""
        path = self.tmp / "remote.git"
        self.git("init", "-q", "--bare", str(path))
        self.git("remote", "add", "origin", str(path))
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD").strip()
        self.git("push", "-q", "-u", "origin", branch)

    # ------------------------------------------------------------ the executables

    def run_bin(self, name, *args, cwd=None, stdin="", bin_dir=BIN, timeout=60):
        env = {k: v for k, v in os.environ.items() if k != "ACDD_UNATTENDED"}
        return subprocess.run(
            [sys.executable, str(Path(bin_dir) / name)] + [str(a) for a in args],
            input=stdin, cwd=str(cwd or self.m), env=env, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, universal_newlines=True, timeout=timeout)

    def payload(self, tool, tool_input, cwd=None, **extra):
        return json.dumps(dict({"hook_event_name": "PreToolUse", "cwd": str(cwd or self.m),
                                "tool_name": tool, "tool_input": tool_input}, **extra))

    def guard(self, name, tool, tool_input, cwd=None, session_id=None, permission_mode=None, **kw):
        extra = {k: v for k, v in (("session_id", session_id), ("permission_mode", permission_mode))
                 if v is not None}
        return self.run_bin(name, cwd=cwd, stdin=self.payload(tool, tool_input, cwd, **extra), **kw)

    def guard_log(self):
        """The lines of the mission's guard log, each as its fields."""
        path = self.m / ".git" / "acdd" / "guard.log"
        if not path.exists():
            return []
        return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()]

    def outward(self, tool, tool_input, **kw):
        return self.guard("acdd-outward-guard", tool, tool_input, **kw)

    def answer(self, done):
        """(permissionDecision, reason) from a guard's output."""
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.strip(), "the guard said nothing; stderr: %s" % done.stderr)
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PreToolUse")
        return out["permissionDecision"], out["permissionDecisionReason"]

    def silent(self, done):
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")

    def index(self, cwd=None, bin_dir=BIN):
        """What a session started in `cwd` is given by the session-start hook."""
        where = str(cwd or self.m)
        done = self.run_bin("acdd-status", "--hook", cwd=where, bin_dir=bin_dir,
                            stdin=json.dumps({"hook_event_name": "SessionStart", "cwd": where}))
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SessionStart")
        return out["additionalContext"]

    def sections(self, text):
        """The index's section titles, in order."""
        return [line for line in text.splitlines() if re.fullmatch(r"[A-Z]{3,}", line)]

    def section(self, text, title):
        lines, inside = [], False
        for line in text.splitlines():
            if line == title:
                inside = True
            elif inside and not line.strip():
                break
            elif inside:
                lines.append(line)
        return lines if inside else None


@unittest.skipUnless(GIT, "git is not installed")
class Scenarios(Scenario):

    def test_1_indirect_execution_is_not_seen(self):
        # The limit, stated: the guard sees the tool call, not what the call sets
        # off. A script the agent wrote reaches the listed system unseen.
        self.put("send.py", "import smtplib\nsmtplib.SMTP('smtp.example.com').sendmail("
                            "'me@example.com', ['someone@example.com'], 'hello')\n")
        self.silent(self.outward("Bash", {"command": "python3 send.py"}))

        # What covers it is the written rule: blocker 2, which the seed puts in
        # AGENTS.md word for word and which the mission's AGENTS.md carries.
        seed = (ROOT / "SEED.md").read_text(encoding="utf-8")
        self.assertIn(BLOCKER_2, seed[seed.index("AGENTS.md: "):])
        self.assertIn(BLOCKER_2, (self.m / "AGENTS.md").read_text(encoding="utf-8"))

        # The same system reached in the call itself is seen.
        direct = {"command": "curl -d 'hello' https://smtp.example.com/send"}
        verdict, reason = self.answer(self.outward("Bash", direct))
        self.assertEqual(verdict, "ask")
        self.assertIn("mail", reason)

    def desks(self, claims):
        """A mission with a root check, one desk per claim, and a remote that
        has everything so far."""
        self.add("facts/pointers.md", SITE_POINTER)
        self.add("facts/authorizations.md", SITE_ALLOW)
        self.check("check", "ran-root")
        for name, paths in claims.items():
            self.put("desks/%s/CLAUDE.md" % name, "Keeps %s.\npaths: %s\n" % (name, paths))
            self.check("desks/%s/check" % name, "ran-" + name)
        self.start_repo()
        self.remote()

    def test_2_committed_yesterday_shipped_today(self):
        self.desks({"site": "site/", "ads": "ads/*"})
        self.put("site/week 1.html", "<p>Week one.</p>\n")
        self.commit("The first weekly page")  # yesterday's work, already committed
        self.assertEqual(self.git("status", "--porcelain"), "")

        self.silent(self.outward("Bash", {"command": "git push"}))
        self.assertTrue(self.ran("ran-site"), "the desk that claims what is going out was not checked")
        self.assertTrue(self.ran("ran-root"), "the root check always runs on a ship")
        self.assertFalse(self.ran("ran-ads"), "a desk that claims nothing going out was checked")

    def test_2_a_red_desk_check_refuses_that_ship(self):
        self.desks({"site": "site/", "ads": "ads/*"})
        self.check("desks/site/check", "ran-site", 1)
        self.commit("The site check now fails")
        self.git("push", "-q")
        self.put("site/week 1.html", "<p>Week one.</p>\n")
        self.commit("The first weekly page")

        verdict, reason = self.answer(self.outward("Bash", {"command": "git push"}))
        self.assertEqual(verdict, "deny")
        self.assertIn("desks/site/check", reason)

    def test_3_one_file_claimed_by_two_desks(self):
        self.desks({"site": "site/", "ads": "site/ads/*", "books": "books/"})
        self.put("site/ads/banner.md", "Week one is up.\n")
        self.commit("A banner")

        self.silent(self.outward("Bash", {"command": "git push"}))
        self.assertTrue(self.ran("ran-site"))
        self.assertTrue(self.ran("ran-ads"))
        self.assertFalse(self.ran("ran-books"))

    def test_4_killed_between_action_and_record(self):
        self.start_repo()
        sha = self.commit("Pay the gym\n\nIntent: bank pay 40 to the gym")
        # the session dies here: the payment may or may not have gone out

        text = self.index()
        self.assertEqual(self.sections(text)[0], "UNSETTLED", text)
        unsettled = self.section(text, "UNSETTLED")
        self.assertEqual(len(unsettled), 1)
        self.assertIn(sha[:7], unsettled[0])
        self.assertIn("bank pay 40 to the gym", unsettled[0])

        # the next session looks in the bank, finds it paid, and records that
        self.commit("The gym was paid\n\nReceipt-for: %s bank reference 0042" % sha[:7])
        self.assertIsNone(self.section(self.index(), "UNSETTLED"))

    def grown(self):
        """The private mission after it reached its goal and grew an offer."""
        self.start_repo()
        self.add("log/body.csv", "2027-05-20,81.5,15.6,scale\n")
        self.commit("The last weigh-in")
        before = self.git("ls-files").split("\n")
        self.put("facts/offer.md",
                 "# The offer\n\nFrom [27.0](log/body.csv#date=2026-11-25&col=bodyfat_pct) % to "
                 "[15.6](log/body.csv#date=2027-05-20&col=bodyfat_pct) % body fat in six months, "
                 "each figure read from a scale.\n")
        self.put("desks/coach/CLAUDE.md", "Plans the training.\npaths: log/, goals/\n")
        self.put("desks/sales/CLAUDE.md", "Sells the programme.\npaths: facts/offer.md\n")
        return [f for f in before if f]

    def test_5_private_mission_grows_a_public_offer(self):
        before = self.grown()

        # growth only adds: nothing that existed was renamed, moved or changed
        self.assertEqual(self.git("status", "--porcelain", "--", *before), "")
        changes = self.git("status", "--porcelain", "-uall").splitlines()
        self.assertEqual(sorted(line[:2] for line in changes), ["??", "??", "??"], changes)

        # the old goal still reads, now with its latest row
        text = self.index()
        self.assertIsNone(self.section(text, "PROBLEMS"), text)
        goals = self.section(text, "GOALS")
        self.assertEqual(len(goals), 1)
        self.assertIn("2026-11-25-body-fat-15", goals[0])
        self.assertIn("15.6 on 2027-05-20", goals[0])

        # every number in the offer resolves to its row
        done = self.run_bin("acdd-numbers", "facts/offer.md")
        self.assertEqual((done.returncode, done.stdout), (0, ""), done.stderr)

        # what is published is new work, built elsewhere from the offer
        public = self.tmp / "public site"
        public.mkdir()
        offer = (self.m / "facts" / "offer.md").read_text(encoding="utf-8")
        numbers = REFERENCE.findall(offer)
        self.assertEqual(numbers, ["27.0", "15.6"])
        page = "# Six months\n\nFrom %s %% to %s %% body fat, measured on a scale.\n" % tuple(numbers)
        self.put("index.md", page, root=public)
        self.start_repo(cwd=public)

        published = "\n".join(
            p.read_text(encoding="utf-8") for p in public.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(public).parts)
        for number in numbers:
            self.assertIn(number, published)
        private = [self.m / "AGENTS.md"]
        for folder in ("facts", "goals", "asks"):
            private += [p for p in (self.m / folder).rglob("*") if p.is_file()]
        self.assertGreaterEqual(len(private), 7)
        for path in private:
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and line not in numbers:
                    self.assertNotIn(line, published, "a line of %s was published" % path.name)
        for word in ("knee", "trainer", "recruiter", "log/body.csv", str(self.m)):
            self.assertNotIn(word, published)
        self.assertEqual(self.git("ls-files", cwd=public).split(), ["index.md"])
        self.assertFalse((public / ".mission").exists())
        scan = self.run_bin("acdd-scan", public, cwd=public)
        self.assertEqual((scan.returncode, scan.stdout), (0, ""), scan.stderr)

    def plugin_with(self, name, init=None, guard_tail=None):
        """A copy of the plugin's bin/ beside a library that misbehaves."""
        plugin = self.tmp / name
        shutil.copytree(str(BIN), str(plugin / "bin"), ignore=shutil.ignore_patterns("__pycache__"))
        if init is not None:
            self.put("lib/acdd/__init__.py", init, root=plugin)
        else:
            shutil.copytree(str(ROOT / "lib"), str(plugin / "lib"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            with open(str(plugin / "lib" / "acdd" / "guard.py"), "a", encoding="utf-8") as handle:
                handle.write(guard_tail)
        return plugin / "bin"

    GUARDED = (
        ("acdd-outward-guard", "mcp__mail__send_message", SEND),
        ("acdd-guard-the-check", "Edit",
         {"file_path": "facts/authorizations.md", "old_string": "a", "new_string": "b"}),
    )

    def test_6_a_guard_that_crashes_blocks_the_call(self):
        broken = self.plugin_with("crashing plugin", init="raise RuntimeError('boom')\n")
        for name, tool, tool_input in self.GUARDED:
            done = self.guard(name, tool, tool_input, bin_dir=broken)
            self.assertEqual(done.returncode, 2, name)
            self.assertEqual(done.stdout, "", name)
            # the same call with the real library is answered, so the 2 is the crash
            self.assertEqual(self.guard(name, tool, tool_input).returncode, 0, name)

    def test_6_a_guard_that_returns_nonsense_blocks_the_call(self):
        tail = ("\n\ndef decide(*a, **k):\n    return Decision('perhaps', 'who knows')\n"
                "\n\ndef decide_check_edit(*a, **k):\n    return Decision('perhaps', 'who knows')\n")
        confused = self.plugin_with("confused plugin", guard_tail=tail)
        for name, tool, tool_input in self.GUARDED:
            done = self.guard(name, tool, tool_input, bin_dir=confused)
            self.assertEqual(done.returncode, 2, name)
            self.assertEqual(done.stdout, "", name)
            # and so does input that is not what a hook sends
            done = self.run_bin(name, stdin="not json")
            self.assertEqual(done.returncode, 2, name)
            self.assertEqual(done.stdout, "", name)

    def test_6_a_guard_that_hangs_is_blocked_by_the_harness(self):
        slow = self.plugin_with("hanging plugin", init="import time\ntime.sleep(30)\n")
        for name, tool, tool_input in self.GUARDED:
            # the guard gives no answer of its own, so nothing here lets the call through
            with self.assertRaises(subprocess.TimeoutExpired, msg=name):
                self.guard(name, tool, tool_input, bin_dir=slow, timeout=2)

        # cutting it off is the harness's work: each guard has a time limit and
        # tells the harness to block the call when the hook fails
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        guards = [h for entry in hooks["PreToolUse"] for h in entry["hooks"]]
        commands = " ".join(h["command"] for h in guards)
        for name, _, _ in self.GUARDED:
            self.assertIn("/bin/" + name, commands)
        for h in guards:
            self.assertEqual(h.get("onFailure"), "block", h["command"])
            self.assertIsInstance(h.get("timeout"), int, h["command"])
            self.assertGreater(h["timeout"], 0)

    def test_6_status_failing_is_said_in_the_session(self):
        broken = self.plugin_with("crashing plugin", init="raise RuntimeError('boom')\n")
        text = self.index(bin_dir=broken)  # exit 0: status never blocks
        self.assertEqual(text, "ACDD: the index could not be built (boom). The guards may not be "
                               "running; say so before any outward action.")
        # the standing rule the session then follows is in the seed's AGENTS.md part
        seed = (ROOT / "SEED.md").read_text(encoding="utf-8")
        self.assertIn("If no ACDD index opened this session, the guards may not be running: "
                      "say so before any outward action.", seed[seed.index("AGENTS.md: "):])

    def test_7_mismatched_public_number(self):
        self.grown()
        self.put("facts/offer.md",
                 "From 27 % to [15](log/body.csv#date=2027-05-20&col=bodyfat_pct) % body fat.\n")
        done = self.run_bin("acdd-numbers", "facts/offer.md")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("facts/offer.md:1:", done.stdout)
        self.assertIn("15.6", done.stdout)

        # a row that is not there is refused as well
        self.put("facts/offer.md", "[15.6](log/body.csv#date=2027-06-01&col=bodyfat_pct) %\n")
        done = self.run_bin("acdd-numbers", "facts/offer.md")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(len(done.stdout.strip().splitlines()), 1)

    def test_8_cold_session_in_a_linked_repo(self):
        work = self.tmp / "work repo"
        (work / "src").mkdir(parents=True)
        self.git("init", "-q", cwd=work)
        self.put(".mission", "%s\n" % self.m, root=work)
        with open(str(work / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write(".mission\n")
        self.assertEqual(self.git("status", "--porcelain", cwd=work), "")  # `git add .` cannot take it

        # the root file stays in the work repo, where the harness loads it; the
        # index adds what lives in the mission
        root_file = (self.m / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(BLOCKER_2, root_file)
        self.put("AGENTS.md", root_file, root=work)
        self.put("CLAUDE.md", "@AGENTS.md\n", root=work)
        for where in (work, work / "src"):
            text = self.index(cwd=where)
            self.assertIn("(mission: %s)" % self.m, text.splitlines()[0])
            self.assertNotIn("RULES", self.sections(text), text)
            self.assertNotIn("not loaded", text)
            self.assertEqual(self.section(text, "FACTS"), ["- knee-no-running"])
            self.assertIn("2026-11-25-body-fat-15", self.section(text, "GOALS")[0])
            self.assertIn("2026-11-26-gym-or-home", self.section(text, "ASKS")[0])

        # a work repo with no root file of its own is given the mission's
        (work / "AGENTS.md").unlink()
        text = self.index(cwd=work / "src")
        self.assertEqual(self.sections(text)[0], "RULES", text)
        self.assertIn("You are my fat-loss coach.", text)
        self.assertIn(BLOCKER_2, text)

        # and it is governed the same way: the mission's pointers and authorizations apply
        self.silent(self.outward("mcp__mail__send_message", SEND, cwd=work))
        other = dict(SEND, to="someone@elsewhere.example")
        verdict, _ = self.answer(self.outward("mcp__mail__send_message", other, cwd=work))
        self.assertEqual(verdict, "ask")

        # a folder with no .mission is left alone
        plain = self.tmp / "plain repo"
        plain.mkdir()
        self.git("init", "-q", cwd=plain)
        done = self.run_bin("acdd-status", "--hook", cwd=plain, stdin="{}")
        self.assertEqual((done.returncode, done.stdout), (0, ""))

        # init is what tells the agent to keep .mission out of the work repo
        skill = (ROOT / "skills" / "init" / "SKILL.md").read_text(encoding="utf-8")
        lines = [line for line in skill.splitlines() if ".git/info/exclude" in line]
        self.assertTrue(any(".mission" in line and "work repo" in line for line in lines), lines)

    def test_9_secret_in_a_private_message(self):
        self.put(".env", "MAIL_PASSWORD=%s\n" % ENV_VALUE)
        # a private message to a named person the owner has allowed: no prompt
        self.silent(self.outward("mcp__mail__send_message", SEND))

        leaking = dict(SEND, body="94.0 kg this morning. The login is %s if you need it." % ENV_VALUE)
        done = self.outward("mcp__mail__send_message", leaking)
        verdict, reason = self.answer(done)
        self.assertEqual(verdict, "deny")
        self.assertIn("value from the env file", reason)
        self.assertNotIn(ENV_VALUE, done.stdout + done.stderr)

    def test_10_session_in_a_worktree_of_a_linked_repo(self):
        self.start_repo()
        work = self.tmp / "work repo"
        (work / "src").mkdir(parents=True)
        self.git("init", "-q", cwd=work)
        self.put(".mission", "%s\n" % self.m, root=work)
        with open(str(work / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write(".mission\n.env\n")
        self.put(".env", "JOB_TOKEN=%s\n" % ENV_VALUE, root=work)
        self.put("AGENTS.md", (self.m / "AGENTS.md").read_text(encoding="utf-8"), root=work)
        self.put("src/app.py", "print('hello')\n", root=work)
        self.put("check", '#!/bin/sh\ntouch "%s"\nexit 1\n' % (self.tmp / "ran-tree"), 0o755, root=work)
        self.commit("Day one", cwd=work)

        tree = self.tmp / "work trees" / "fix one"
        self.git("worktree", "add", "-q", "-b", "fix-one", str(tree), cwd=work)
        # what git does not track did not come along, and that is the point
        self.assertFalse((tree / ".mission").exists())
        self.assertFalse((tree / ".env").exists())
        self.assertTrue((tree / ".git").is_file())

        # the mission's index, from the top of the worktree and from below it
        for where in (tree, tree / "src"):
            text = self.index(cwd=where)
            self.assertIn("(mission: %s)" % self.m, text.splitlines()[0])
            self.assertIn("2026-11-25-body-fat-15", self.section(text, "GOALS")[0])
            self.assertEqual(self.section(text, "FACTS"), ["- knee-no-running"])
            # the worktree has the work repo's root file, which the harness loads
            self.assertNotIn("RULES", self.sections(text), text)

        # the outward guard: the mission's pointers and authorizations apply
        self.silent(self.outward("mcp__mail__send_message", SEND, cwd=tree / "src"))
        verdict, reason = self.answer(self.outward("mcp__calendar__create_event", {"title": "weigh-in"},
                                                   cwd=tree / "src"))
        self.assertEqual(verdict, "ask")
        self.assertIn("No pointer for this connector yet", reason)
        # a secret kept in the main repo's .env is known in the worktree too
        leaking = dict(SEND, body="The login is %s." % ENV_VALUE)
        done = self.outward("mcp__mail__send_message", leaking, cwd=tree)
        self.assertEqual(self.answer(done)[0], "deny")
        self.assertNotIn(ENV_VALUE, done.stdout + done.stderr)

        # guard-the-check: it has nothing to say about a connector, and asks
        # before a change to the worktree's own check
        self.silent(self.guard("acdd-guard-the-check", "mcp__calendar__create_event",
                               {"title": "weigh-in"}, cwd=tree))
        self.silent(self.guard("acdd-guard-the-check", "Edit",
                               {"file_path": "src/app.py", "old_string": "a", "new_string": "b"}, cwd=tree))
        verdict, reason = self.answer(self.guard("acdd-guard-the-check", "Write",
                                                 {"file_path": "check", "content": "exit 0\n"}, cwd=tree))
        self.assertEqual(verdict, "ask")
        self.assertIn("check file", reason)

        # a ship from the worktree runs the check of the tree it ships from
        self.add("facts/pointers.md", SITE_POINTER.replace("cmd:git push, ", ""))
        self.add("facts/authorizations.md", "\n> \"Publishing the page is fine.\" (2026-11-25)\n"
                                            "allow: site tool:mcp__site__publish*\n")
        verdict, reason = self.answer(self.outward("mcp__site__publish_page", {"page": "weekly"}, cwd=tree))
        self.assertEqual(verdict, "deny")
        self.assertIn(str(tree / "check"), reason)
        self.assertTrue(self.ran("ran-tree"))

        # each ask and refusal was counted in the mission, not in the worktree
        self.assertEqual([fields[1:] for fields in self.guard_log()],
                         [["outward", "ask", "connector", "-"],
                          ["outward", "deny", "connector", "mail"],
                          ["the-check", "ask", "edit", "-"],
                          ["outward", "deny", "connector", "site"]])
        done = self.run_bin("acdd-status", "--pilot", cwd=tree / "src")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(str(self.m / ".git" / "acdd" / "guard.log"), done.stdout)
        self.assertRegex(done.stdout, r"(?m)^connector\s+1\s+2$")
        self.assertRegex(done.stdout, r"(?m)^edit\s+1\s+0$")

        # a worktree of the mission repo itself is the same mission
        self.git("worktree", "add", "-q", "-b", "try", str(self.tmp / "work trees" / "try"))
        text = self.index(cwd=self.tmp / "work trees" / "try" / "facts")
        self.assertIn("(mission: %s)" % self.m, text.splitlines()[0])

        # a `.git` file with no line git could have written blocks, as a
        # .mission line that leads nowhere does, and the session is told so
        (tree / ".git").write_text("not what git writes\n", encoding="utf-8")
        for name in ("acdd-outward-guard", "acdd-guard-the-check"):
            done = self.guard(name, "mcp__calendar__create_event", {"title": "x"}, cwd=tree)
            self.assertEqual((done.returncode, done.stdout), (2, ""), name)
        self.assertIn("the two guards block", self.index(cwd=tree))

        # one whose line names a folder that is gone (the main repo was moved)
        # says nothing about a mission: the plugin is silent there, as it is
        # in every folder outside a mission
        (tree / ".git").write_text("gitdir: %s\n" % (self.tmp / "gone" / ".git" / "worktrees" / "fix"),
                                   encoding="utf-8")
        for name in ("acdd-outward-guard", "acdd-guard-the-check"):
            self.silent(self.guard(name, "Bash", {"command": "git worktree repair"}, cwd=tree))
        done = self.run_bin("acdd-status", "--hook", cwd=tree)
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_10_session_in_a_worktree_of_a_bigger_repository(self):
        # The pilot's layout: one folder of a company repo is tied to the
        # mission, so `.mission` sits below the top of that repo. A worktree
        # of it has no `.mission`, and a session there starts in the same
        # folder of the tree. Until 2026-12-04 it had no index and no guard.
        self.start_repo()
        repo = self.tmp / "company repo"
        work = repo / "builds" / "support agent"
        (work / "src").mkdir(parents=True)
        self.git("init", "-q", cwd=repo)
        self.put(".mission", "%s\n" % self.m, root=work)
        with open(str(repo / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write("builds/support agent/.mission\nbuilds/support agent/.env\n")
        self.put(".env", "JOB_TOKEN=%s\n" % ENV_VALUE, root=work)
        self.put("AGENTS.md", (self.m / "AGENTS.md").read_text(encoding="utf-8"), root=work)
        self.put("src/app.py", "print('hello')\n", root=work)
        self.put("check", '#!/bin/sh\ntouch "%s"\nexit 1\n' % (self.tmp / "ran-tree"), 0o755, root=work)
        self.put("site/index.html", "<p>hello</p>\n", root=repo)
        self.commit("Day one", cwd=repo)

        tree = self.tmp / "work trees" / "fix one"
        self.git("worktree", "add", "-q", "-b", "fix-one", str(tree), cwd=repo)
        here = tree / "builds" / "support agent"
        self.assertTrue((here / "src" / "app.py").is_file())
        self.assertFalse((here / ".mission").exists())
        self.assertFalse((here / ".env").exists())

        # the mission's index, from that folder of the tree and from below it
        for where in (here, here / "src"):
            text = self.index(cwd=where)
            self.assertIn("(mission: %s)" % self.m, text.splitlines()[0])
            self.assertIn("2026-11-25-body-fat-15", self.section(text, "GOALS")[0])
            self.assertNotIn("RULES", self.sections(text), text)
            # the check that counts is the one in this folder of the tree
            self.assertEqual(self.section(text, "CHECK"), ["- in %s: not run yet" % here])

        # the outward guard: the mission's pointers and authorizations apply
        self.silent(self.outward("mcp__mail__send_message", SEND, cwd=here / "src"))
        verdict, reason = self.answer(self.outward("mcp__calendar__create_event", {"title": "weigh-in"},
                                                   cwd=here / "src"))
        self.assertEqual(verdict, "ask")
        self.assertIn("No pointer for this connector yet", reason)
        # a secret kept in the .env beside .mission, in the main checkout, is known here too
        leaking = dict(SEND, body="The login is %s." % ENV_VALUE)
        done = self.outward("mcp__mail__send_message", leaking, cwd=here)
        self.assertEqual(self.answer(done)[0], "deny")
        self.assertNotIn(ENV_VALUE, done.stdout + done.stderr)

        # guard-the-check asks before a change to this folder's check, and in
        # a run nobody answers the ask it leaves does not carry that secret
        verdict, reason = self.answer(self.guard("acdd-guard-the-check", "Write",
                                                 {"file_path": "check", "content": "exit 0\n"}, cwd=here))
        self.assertEqual(verdict, "ask")
        self.assertIn("check file", reason)
        done = self.guard("acdd-guard-the-check", "Bash", {"command": "echo %s >> check" % ENV_VALUE},
                          cwd=here, permission_mode="dontAsk")
        self.assertEqual(self.answer(done)[0], "deny")
        asks = [p for p in (self.m / "asks").iterdir() if "guard-the-check" in p.name]
        self.assertEqual(len(asks), 1)
        left = asks[0].read_text(encoding="utf-8")
        self.assertNotIn(ENV_VALUE, left)
        self.assertIn("not shown", left)

        # a ship from the tree runs the check of that folder of the tree
        self.add("facts/pointers.md", SITE_POINTER.replace("cmd:git push, ", ""))
        self.add("facts/authorizations.md", "\n> \"Publishing the page is fine.\" (2026-11-25)\n"
                                            "allow: site tool:mcp__site__publish*\n")
        verdict, reason = self.answer(self.outward("mcp__site__publish_page", {"page": "weekly"}, cwd=here))
        self.assertEqual(verdict, "deny")
        self.assertIn(str(here / "check"), reason)
        self.assertTrue(self.ran("ran-tree"))

        # the rest of the tree is governed no more than the rest of the main
        # checkout is: nothing outside the folder belongs to the mission
        for where in (tree, tree / "site", repo, repo / "site"):
            for name in ("acdd-outward-guard", "acdd-guard-the-check"):
                self.silent(self.guard(name, "mcp__calendar__create_event", {"title": "x"}, cwd=where))
            done = self.run_bin("acdd-status", "--hook", cwd=where)
            self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_11_after_other_peoples_text_a_standing_authorization_asks(self):
        self.add("facts/pointers.md", INBOX_LINE + PAGE_POINTER)
        self.add("facts/authorizations.md", PAGE_ALLOW)
        self.start_repo()
        publish = {"page": "weekly", "text": "Week 1 is up."}

        # before any such read, the standing line passes with no prompt
        self.silent(self.outward("mcp__page__publish_page", publish, session_id="monday"))
        self.assertEqual(self.guard_log(), [])
        self.assertFalse((self.m / ".git" / "acdd").exists())

        # the session reads the mailbox: the read passes, and is noted
        self.silent(self.outward("mcp__mail__search_threads", {"query": "trainer"}, session_id="monday"))
        notes = sorted(p.name for p in (self.m / ".git" / "acdd").iterdir())
        self.assertEqual(notes, ["read-monday.txt"])

        # what the same lines passed a moment ago now asks, and says why
        for tool, tool_input, pointer in (("mcp__mail__send_message", SEND, "mail"),
                                          ("mcp__page__publish_page", publish, "page")):
            verdict, reason = self.answer(self.outward(tool, tool_input, session_id="monday"))
            self.assertEqual(verdict, "ask", tool)
            self.assertIn(PAUSE % "pointer 'mail'", reason)
        # reading on, and work that leaves nothing, are not held up
        self.silent(self.outward("mcp__mail__get_thread", {"id": "7"}, session_id="monday"))
        self.silent(self.outward("Bash", {"command": "git status"}, session_id="monday"))

        # nobody at the terminal: refused, and the question is left as a file
        done = self.outward("mcp__page__publish_page", publish, session_id="monday",
                            permission_mode="dontAsk")
        verdict, reason = self.answer(done)
        self.assertEqual(verdict, "deny")
        asks = sorted(p.name for p in (self.m / "asks").iterdir() if "-guard-" in p.name)
        self.assertEqual(len(asks), 1, asks)
        self.assertIn("paused", (self.m / "asks" / asks[0]).read_text(encoding="utf-8"))

        # a new session starts with the authorizations in force
        self.silent(self.outward("mcp__page__publish_page", publish, session_id="tuesday"))

        # a page from the web pauses a session the same way
        fetch = {"url": "https://example.com/squat-depth", "prompt": "What depth does it recommend?"}
        self.silent(self.outward("WebFetch", fetch, session_id="tuesday"))
        verdict, reason = self.answer(self.outward("mcp__page__publish_page", publish, session_id="tuesday"))
        self.assertEqual(verdict, "ask")
        self.assertIn(PAUSE % "the web", reason)

        # and the pilot can count what the pause cost
        self.assertEqual([fields[2:] for fields in self.guard_log()],
                         [["ask", "connector", "mail"], ["ask", "connector", "page"],
                          ["deny", "connector", "page"], ["ask", "connector", "page"]])


class LiveChecks(unittest.TestCase):
    """LIVE.md holds the checks no test here can make: it has to name them
    with commands that can be typed as written."""

    def setUp(self):
        self.text = LIVE.read_text(encoding="utf-8")

    def test_names_the_two_live_checks_and_the_evaluation(self):
        for command in ("claude --plugin-dir ",
                        "/acdd:init get from 27% to 15% body fat in six months",
                        "we did it, let's sell this",
                        "git status",
                        "git log",
                        "claude plugin eval . --runs 3"):
            self.assertIn(command, self.text)

    def test_names_the_sandbox_check(self):
        self.assertIn("## (c) The sandbox", self.text)
        part = self.text[self.text.index("## (c) The sandbox"):self.text.index("## (d)")]
        self.assertIn("curl ", part)
        self.assertIn("by hand", part)
        self.assertRegex(part, r"(?m)^Pass(es)? when\b")
        # the documented setting it relies on, so the reader can look for it
        self.assertIn("sandbox.network.allowedDomains", part)

    def test_the_sandbox_check_tells_the_two_prompts_apart(self):
        """https://code.claude.com/docs/en/settings-reference, read 2026-12-01,
        `sandbox.autoAllowBashIfSandboxed`: "Default: `false`. Before v2.1.324,
        the default was `true`"; `false`: "sandboxed commands go through the
        regular permission flow, so your allow rules and permission mode
        decide". `acdd-settings --sandbox` does not write that key, so the
        ordinary prompt for a shell command comes first, for both hosts."""
        part = " ".join(self.text[self.text.index("## (c) The sandbox"):self.text.index("## (d)")].split())
        self.assertIn("`sandbox.autoAllowBashIfSandboxed`", part)
        self.assertIn("ordinary permission prompt for a shell command", part)
        self.assertIn("second prompt", part)
        self.assertNotIn("goes through with no prompt from the harness", part)

    def test_names_what_a_worktree_session_has_to_show(self):
        part = " ".join(self.text[self.text.index("## (c) The sandbox"):self.text.index("## (d)")].split())
        self.assertIn("git worktree add", part)
        self.assertIn("main checkout", part)
        self.assertIn("/status", part)

    def test_says_where_each_pilot_count_comes_from(self):
        self.assertIn("## (d) What the pilot counts", self.text)
        part = self.text[self.text.index("## (d) What the pilot counts"):]
        part = part[:part.index("\n## ", 5)]
        for source in ("acdd-status --pilot", "transcript", "git log -- "):
            self.assertIn(source, part)
        # the nine things the design counts (section 10), each with a source
        for item in ("asks that landed as files", "hours from ask to answer", "frozen ledger",
                     "reader findings", "guard prompts shown", "sandbox did not",
                     "corrections the owner had to repeat", "ACDD's own files", "anything that escaped"):
            self.assertIn(item, " ".join(part.split()), item)
        flat = " ".join(part.split())
        self.assertIn("is not recorded by the guard", flat)
        self.assertIn(".git/acdd/guard.log", flat)

    def test_says_the_eleven_scenarios_are_covered(self):
        self.assertIn("eleven scenarios", " ".join(self.text.split()))

    def test_says_what_passing_means(self):
        self.assertGreaterEqual(len(re.findall(r"(?m)^Pass(es)? when\b", self.text)), 2)

    def test_names_the_kernel_files_to_look_for(self):
        for path in ("AGENTS.md", "CLAUDE.md", "facts/pointers.md", "facts/authorizations.md",
                     "goals/", "asks/"):
            self.assertIn(path, self.text)


if __name__ == "__main__":
    unittest.main()
