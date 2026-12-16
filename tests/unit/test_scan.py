import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCAN = ROOT / "bin" / "acdd-scan"


def load_scan():
    """Import bin/acdd-scan as a module (it has no .py ending)."""
    loader = importlib.machinery.SourceFileLoader("acdd_scan", str(SCAN))
    spec = importlib.util.spec_from_loader("acdd_scan", loader)
    module = importlib.util.module_from_spec(spec)
    was = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = was
    return module


# Every sample is put together at run time, so that no line of this file is
# itself something a scanner would stop on. None of them is a real secret.
A36 = "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"
SAMPLES = {
    "private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "cloud access key id": "AKIA" + "ABCDEFGHIJKLMNOP",
    "code host token": "gh" + "p_" + A36,
    "chat token": "xox" + "b-" + "1234567890-abcdefghij",
    "live payment key": "sk_" + "live_" + "abcdefghijklmnop1234",
    "model provider key": "sk" + "-" + "abcdefghij0123456789ABCD",
    "named secret": "api_key" + " = '" + "abcdefghij0123456789/+=-" + "'",
}
ENV_VALUE = "hunter2-" + "correct-horse"


def git(cwd, *args):
    env = dict(os.environ)
    env.update(
        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
    )
    return subprocess.run(
        ["git", *args], cwd=str(cwd), env=env, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
    )


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # a space in the path, on purpose
        self.dir = Path(tmp.name).resolve() / "my mission"
        self.dir.mkdir()

    def run_scan(self, *args, stdin=None, cwd=None):
        return subprocess.run(
            [sys.executable, str(SCAN), *[str(a) for a in args]],
            cwd=str(cwd or self.dir), input=stdin,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )

    def put(self, rel, text):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")
        return p


class ScanText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scan = load_scan()

    def test_one_positive_per_pattern(self):
        for name, sample in SAMPLES.items():
            with self.subTest(pattern=name):
                self.assertEqual(self.scan.scan_text("x\nline " + sample + "\n", []), [name])

    def test_every_pattern_has_a_sample(self):
        self.assertEqual(sorted(SAMPLES), sorted(n for n, _ in self.scan.PATTERNS))

    def test_named_secret_forms(self):
        for line in (
            "TOKEN: " + "abcdefghij0123456789",
            'password="' + "abcdefghij0123456789" + '"',
            "passwd=" + "abcdefghij0123456789",
            "client_secret = " + "abcdefghij0123456789",
            "API-KEY=" + "abcdefghij0123456789",
        ):
            with self.subTest(line=line):
                self.assertEqual(self.scan.scan_text(line, []), ["named secret"])

    def test_clean_text(self):
        text = "weight_kg,bodyfat_pct\n82.0,27.0\nthe token is in the keychain\n"
        self.assertEqual(self.scan.scan_text(text, []), [])
        self.assertEqual(self.scan.scan_text("", []), [])

    def test_empty_value_is_not_a_hit(self):
        self.assertEqual(self.scan.scan_text("KEY=\nAPI_KEY=\ntoken:\nsecret = ''\n", []), [])
        self.assertEqual(self.scan.scan_text("KEY=\n", [""]), [])

    def test_short_value_is_not_a_hit(self):
        self.assertEqual(self.scan.scan_text("password = hunter2\n", []), [])

    def test_env_value_found_verbatim(self):
        self.assertEqual(
            self.scan.scan_text("Dear all, it is " + ENV_VALUE + ".\n", [ENV_VALUE]),
            [self.scan.ENV_NAME],
        )

    def test_env_value_under_eight_characters_is_ignored(self):
        self.assertEqual(self.scan.scan_text("the word is short7\n", ["short7"]), [])
        self.assertEqual(self.scan.scan_text("the word is eight888\n", ["eight888"]),
                         [self.scan.ENV_NAME])

    def test_names_come_once_each_in_order_found(self):
        text = SAMPLES["chat token"] + "\n" + SAMPLES["private key"] + "\n" + SAMPLES["chat token"]
        self.assertEqual(self.scan.scan_text(text, []), ["chat token", "private key"])

    def test_read_env(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".env"
            p.write_text(
                "# comment\n\nA=" + ENV_VALUE + "\nexport B='quoted value 4 here'\n"
                'C="double quoted 1"\nEMPTY=\nSHORT=abc\nnot a line\n',
                encoding="utf-8",
            )
            self.assertEqual(
                self.scan.read_env(str(p)),
                [ENV_VALUE, "quoted value 4 here", "double quoted 1"],
            )
            self.assertEqual(self.scan.read_env(str(Path(d) / "absent")), [])
            self.assertEqual(self.scan.read_env(d), [])


class Cli(Base):
    def test_clean_file_exits_zero(self):
        p = self.put("notes.md", "nothing here\n")
        r = self.run_scan(p)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_no_arguments_is_a_usage_error(self):
        r = self.run_scan()
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage", r.stderr.lower())

    def test_file_hit_names_where_and_what(self):
        p = self.put("notes.md", "one\ntwo " + SAMPLES["code host token"] + "\n")
        r = self.run_scan("notes.md")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "notes.md:2: code host token\n")
        self.assertTrue(p.exists())

    def test_hit_line_never_contains_the_secret(self):
        body = "\n".join(SAMPLES.values()) + "\nit is " + ENV_VALUE + "\n"
        self.put(".env", "MAIL_PASSWORD=" + ENV_VALUE + "\n")
        self.put("facts/pointers.md", "")
        self.put("out.txt", body)
        r = self.run_scan("out.txt")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(r.stdout.splitlines()), len(SAMPLES) + 1)
        for out in (r.stdout, r.stderr):
            self.assertNotIn(ENV_VALUE, out)
            self.assertNotIn(A36, out)
            for sample in SAMPLES.values():
                self.assertNotIn(sample, out)
            self.assertNotIn("abcdefghij", out)

    def test_text_from_stdin(self):
        r = self.run_scan("--text", stdin="hello\n" + SAMPLES["chat token"] + "\n")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "stdin:2: chat token\n")
        r = self.run_scan("--text", stdin="hello\n")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_env_flag(self):
        env = self.put("elsewhere/job.env", "DB_PASSWORD=" + ENV_VALUE + "\n")
        r = self.run_scan("--text", "--env", env, stdin="it is " + ENV_VALUE)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "stdin:1: value from the env file\n")

    def test_env_flag_missing_file_is_not_an_error(self):
        r = self.run_scan("--text", "--env", self.dir / "absent.env", stdin="hello")
        self.assertEqual(r.returncode, 0)

    def test_default_env_is_beside_the_nearest_pointers_file(self):
        self.put("facts/pointers.md", "")
        self.put(".env", "MAIL_PASSWORD=" + ENV_VALUE + "\n")
        sub = self.dir / "log" / "deep"
        sub.mkdir(parents=True)
        r = self.run_scan("--text", stdin="it is " + ENV_VALUE, cwd=sub)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "stdin:1: value from the env file\n")

    def test_no_mission_means_no_default_env(self):
        self.put(".env", "MAIL_PASSWORD=" + ENV_VALUE + "\n")
        r = self.run_scan("--text", stdin="it is " + ENV_VALUE)
        self.assertEqual(r.returncode, 0)

    def test_bytes_that_are_not_text_are_skipped(self):
        p = self.put("blob.bin", b"\xff\xfe\x00" + SAMPLES["chat token"].encode() + b"\n")
        r = self.run_scan(p)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertNotIn("Traceback", r.stderr)

    def test_six_megabyte_file_is_skipped_with_a_note(self):
        line = SAMPLES["chat token"] + "\n"
        p = self.put("big.txt", line + "x" * (6 * 1024 * 1024))
        r = self.run_scan(p)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertIn("big.txt", r.stderr)
        self.assertIn("skipped", r.stderr)

    def test_missing_path_is_noted_and_the_rest_is_scanned(self):
        self.put("bad.txt", SAMPLES["chat token"] + "\n")
        r = self.run_scan("absent.txt", "bad.txt")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "bad.txt:1: chat token\n")
        self.assertIn("absent.txt", r.stderr)

    def test_folder_is_walked_and_dot_git_left_out(self):
        self.put("a/b/bad file.txt", SAMPLES["chat token"] + "\n")
        self.put("a/.git/config", SAMPLES["chat token"] + "\n")
        self.put("a/ok.txt", "fine\n")
        r = self.run_scan("a")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, os.path.join("a", "b", "bad file.txt") + ":1: chat token\n")

    def test_runs_when_copied_alone(self):
        alone = self.dir / "hooks dir" / "acdd-scan"
        alone.parent.mkdir()
        alone.write_bytes(SCAN.read_bytes())
        r = subprocess.run(
            [sys.executable, "-I", str(alone), "--text"], cwd=str(self.dir),
            input=SAMPLES["private key"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True,
        )
        self.assertEqual((r.returncode, r.stdout), (1, "stdin:1: private key\n"))

    def test_is_executable_with_a_python3_first_line(self):
        self.assertTrue(os.access(str(SCAN), os.X_OK))
        self.assertEqual(SCAN.read_text(encoding="utf-8").splitlines()[0], "#!/usr/bin/env python3")


class Git(Base):
    def setUp(self):
        super().setUp()
        git(self.dir, "init", "-q")
        self.put("readme.md", "one\ntwo\nthree\n")
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", "first")

    def commit(self, message):
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", message)

    def test_staged_key_exits_one(self):
        self.put("my notes.md", "fine\n" + SAMPLES["cloud access key id"] + "\n")
        git(self.dir, "add", "-A")
        r = self.run_scan("--staged")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "my notes.md:2: cloud access key id\n")

    def test_staged_from_a_sub_folder(self):
        self.put("log/x.md", SAMPLES["chat token"] + "\n")
        git(self.dir, "add", "-A")
        r = self.run_scan("--staged", cwd=self.dir / "log")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "log/x.md:1: chat token\n")

    def test_staged_reads_added_lines_only(self):
        self.put("old.md", SAMPLES["chat token"] + "\nkeep\n")
        self.commit("had one already")
        # unstaged work is not what is being committed
        self.put("unstaged.md", SAMPLES["private key"] + "\n")
        self.put("old.md", SAMPLES["chat token"] + "\nkeep\nnew line\n")
        git(self.dir, "add", "old.md")
        r = self.run_scan("--staged")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_staged_removal_is_not_a_hit(self):
        self.put("old.md", SAMPLES["chat token"] + "\nkeep\n")
        self.commit("had one already")
        self.put("old.md", "keep\n")
        git(self.dir, "add", "-A")
        r = self.run_scan("--staged")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_staged_nothing_exits_zero(self):
        r = self.run_scan("--staged")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_staged_before_the_first_commit(self):
        fresh = self.dir / "fresh"
        fresh.mkdir()
        git(fresh, "init", "-q")
        (fresh / "a.md").write_text(SAMPLES["chat token"] + "\n", encoding="utf-8")
        git(fresh, "add", "-A")
        r = self.run_scan("--staged", cwd=fresh)
        self.assertEqual((r.returncode, r.stdout), (1, "a.md:1: chat token\n"))

    def test_staged_binary_and_odd_bytes_do_not_crash(self):
        self.put("blob.bin", b"\x00\x01\x02" + SAMPLES["chat token"].encode())
        self.put("latin.txt", b"caf\xe9 au lait\n")
        git(self.dir, "add", "-A")
        r = self.run_scan("--staged")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertNotIn("Traceback", r.stderr)

    def test_staged_line_that_looks_like_a_diff_header(self):
        # an added line "++ b/other" shows in the diff as "+++ b/other"
        self.put("tricky.md", "++ b/other\n" + SAMPLES["chat token"] + "\n")
        git(self.dir, "add", "-A")
        r = self.run_scan("--staged")
        self.assertEqual((r.returncode, r.stdout), (1, "tricky.md:2: chat token\n"))

    def test_staged_uses_the_mission_env(self):
        self.put("facts/pointers.md", "")
        self.put(".env", "MAIL_PASSWORD=" + ENV_VALUE + "\n")
        self.put(".gitignore", ".env\n")
        self.put("draft.md", "the password is " + ENV_VALUE + "\n")
        git(self.dir, "add", "-A")
        r = self.run_scan("--staged")
        self.assertEqual((r.returncode, r.stdout), (1, "draft.md:1: value from the env file\n"))

    def test_staged_outside_a_repo_exits_two(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_scan("--staged", cwd=d)
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertNotIn("Traceback", r.stderr)
        self.assertTrue(r.stderr.strip())

    def test_range_finds_a_secret_added_then_removed(self):
        base = git(self.dir, "rev-parse", "HEAD").stdout.strip()
        self.put("a.md", "x\n" + SAMPLES["chat token"] + "\n")
        self.commit("add")
        added = git(self.dir, "rev-parse", "--short", "HEAD").stdout.strip()
        self.put("a.md", "x\n")
        self.commit("remove")
        r = self.run_scan("--range", base + "..HEAD")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "%s:a.md:2: chat token\n" % added)

    def test_range_clean(self):
        base = git(self.dir, "rev-parse", "HEAD").stdout.strip()
        self.put("a.md", "x\n")
        self.commit("add")
        r = self.run_scan("--range", base + "..HEAD")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_range_leaves_out_what_was_there_before(self):
        self.put("a.md", SAMPLES["chat token"] + "\n")
        self.commit("old")
        base = git(self.dir, "rev-parse", "HEAD").stdout.strip()
        self.put("b.md", "fine\n")
        self.commit("new")
        r = self.run_scan("--range", base + "..HEAD")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_range_finds_a_line_added_while_merging(self):
        base = git(self.dir, "rev-parse", "HEAD").stdout.strip()
        main = git(self.dir, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        git(self.dir, "checkout", "-q", "-b", "side")
        self.put("side.md", "side\n")
        self.commit("side")
        git(self.dir, "checkout", "-q", main)
        self.put("main.md", "main\n")
        self.commit("main")
        git(self.dir, "merge", "-q", "--no-ff", "--no-commit", "side")
        self.put("readme.md", "one\ntwo\n+" + SAMPLES["chat token"] + "\nthree\n")
        self.commit("merge")
        merged = git(self.dir, "rev-parse", "--short", "HEAD").stdout.strip()
        r = self.run_scan("--range", base + "..HEAD")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "%s:readme.md:3: chat token\n" % merged)

    def test_folder_walk_leaves_out_the_env_file_itself(self):
        self.put("facts/pointers.md", "")
        self.put(".env", "MAIL_PASSWORD=" + ENV_VALUE + "\n")
        self.put("draft.md", "fine\n")
        r = self.run_scan(".")
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_range_that_git_cannot_read_exits_two(self):
        r = self.run_scan("--range", "nope..HEAD")
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertNotIn("Traceback", r.stderr)

    def test_range_that_looks_like_an_option_is_refused(self):
        r = self.run_scan("--range=--output=x")
        self.assertEqual(r.returncode, 2)
        self.assertFalse((self.dir / "x").exists())


class InlineComments(unittest.TestCase):
    def setUp(self):
        self.scan = load_scan()

    def test_read_env_drops_an_inline_comment(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".env"
            p.write_text(
                "WITHCOMMENT=hunter2hunter2 # the prod one\n"
                'Q="quoted-value-123456" # c\n'
                "S='single # kept inside' # dropped\n"
                "HASH=abc#def-ghi-jkl\n"
                'OPEN="never closed value\n',
                encoding="utf-8",
            )
            self.assertEqual(
                self.scan.read_env(str(p)),
                ["hunter2hunter2", "quoted-value-123456", "single # kept inside", "abc#def-ghi-jkl",
                 '"never closed value'],
            )


class NamedSecretOnOrdinaryCode(unittest.TestCase):
    def setUp(self):
        self.scan = load_scan()

    def test_code_that_only_names_a_token_is_clean(self):
        for line in (
            "csrf_token = generate_csrf_token_for_session(",
            "token = some_long_identifier_name",
            "api_key = settings.payment_provider_key_v2.value",
            "password = prompt_for_password_twice_v2(stream)",
            "secret: load_from_the_keychain_or_fail",
        ):
            with self.subTest(line=line):
                self.assertEqual(self.scan.scan_text(line, []), [])

    def test_values_that_look_like_values_are_still_found(self):
        for line in (
            "token = " + "abcdefghij0123456789",
            "token = '" + "abcdefghijklmnopqrstuvwx" + "'",
            'secret: "' + "ABCDEFGHIJKLMNOPQRSTUVWX" + '"',
            "PASSWORD=" + "a1b2c3d4e5f6g7h8i9j0k1" + "\n",
        ):
            with self.subTest(line=line):
                self.assertEqual(self.scan.scan_text(line, []), [self.scan.GENERIC])
        self.assertEqual(self.scan.GENERIC, "named secret")


class LinkedWorkRepoEnv(Cli):
    def test_default_env_follows_the_mission_line(self):
        mission = self.dir / "my mission"
        (mission / "facts").mkdir(parents=True)
        (mission / "facts" / "pointers.md").write_text("", encoding="utf-8")
        (mission / ".env").write_text("MAIL_PASSWORD=" + ENV_VALUE + "\n", encoding="utf-8")
        work = self.dir / "work repo"
        (work / "src").mkdir(parents=True)
        (work / ".mission").write_text(str(mission) + "\n", encoding="utf-8")
        (work / ".env").write_text("JOB_KEY=local-" + ENV_VALUE[::-1] + "\n", encoding="utf-8")
        r = self.run_scan("--text", stdin="it is " + ENV_VALUE, cwd=work / "src")
        self.assertEqual((r.returncode, r.stdout), (1, "stdin:1: value from the env file\n"))
        r = self.run_scan("--text", stdin="it is local-" + ENV_VALUE[::-1], cwd=work / "src")
        self.assertEqual((r.returncode, r.stdout), (1, "stdin:1: value from the env file\n"))
        # the work repo's own .env is where its values live: walking the folder skips it
        r = self.run_scan(".", cwd=work)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


class OneFolderOfABiggerRepository(Base):
    """A commit hook runs from the top of its repository. When one folder of
    it is tied to a mission, `.mission` is below the top, so the walk up from
    there finds no env file. Found 2026-12-04: a value from the mission's .env
    committed in that repository passed the scan. The hook line `init` writes
    there names the env files."""

    def setUp(self):
        super().setUp()
        self.mission = self.dir / "my mission"
        (self.mission / "facts").mkdir(parents=True)
        (self.mission / "facts" / "pointers.md").write_text("", encoding="utf-8")
        (self.mission / ".env").write_text("MAIL_PASSWORD=" + ENV_VALUE + "\n", encoding="utf-8")
        self.repo = self.dir / "company repo"
        self.work = self.repo / "builds" / "support agent"
        self.work.mkdir(parents=True)
        git(self.repo, "init", "-q")
        (self.work / ".mission").write_text(str(self.mission) + "\n", encoding="utf-8")
        self.local = "local-" + ENV_VALUE[::-1]
        (self.work / ".env").write_text("JOB_KEY=" + self.local + "\n", encoding="utf-8")
        with open(str(self.repo / ".git" / "info" / "exclude"), "a", encoding="utf-8") as handle:
            handle.write("builds/support agent/.mission\nbuilds/support agent/.env\n")
        (self.repo / "site").mkdir()
        (self.repo / "site" / "page.md").write_text("the password is " + ENV_VALUE + "\n", encoding="utf-8")
        (self.work / "notes.md").write_text("the key is " + self.local + "\n", encoding="utf-8")
        git(self.repo, "add", "-A")

    def test_from_the_top_nothing_says_where_the_env_files_are(self):
        r = self.run_scan("--staged", cwd=self.repo)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_with_both_env_files_named_a_value_of_either_is_found(self):
        r = self.run_scan("--staged", "--env", self.mission / ".env", "--env", self.work / ".env",
                          cwd=self.repo)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual(sorted(r.stdout.splitlines()),
                         ["builds/support agent/notes.md:1: value from the env file",
                          "site/page.md:1: value from the env file"])

    def test_a_folder_walk_leaves_out_every_env_file_named(self):
        # each env file is where its values live
        r = self.run_scan("--env", self.mission / ".env", "--env", self.work / ".env",
                          str(self.work), str(self.mission), cwd=self.repo)
        self.assertEqual(r.stdout.splitlines(),
                         ["%s:1: value from the env file" % (self.work / "notes.md")])


class NamedSecretInTheWaysItUsuallySits(unittest.TestCase):
    """A JSON key file, a settings module, a header."""
    V = "a1B2c3D4e5F6g7H8" + "i9J0k1L2m3N"   # 27 characters, mixed; not a real secret

    def setUp(self):
        self.scan = load_scan()

    def test_each_form_is_found(self):
        for line in (
            '{"api_key": "%s"}' % self.V,
            '{"token":"%s"}' % self.V,
            "'password': '%s'" % self.V,
            "AWS_SECRET_" + "ACCESS_KEY=%s" % self.V,
            "SECRET_KEY = '%s'" % self.V,
            "Authorization: Bearer %s" % self.V,
            'headers = {"Authorization": "Bearer %s"}' % self.V,
            "client-secret-value: %s" % self.V,
            'auth_token_secret="%s"' % self.V,
        ):
            with self.subTest(line=line.replace(self.V, "V")):
                self.assertEqual(self.scan.scan_text(line, []), [self.scan.GENERIC])

    def test_ordinary_lines_with_those_shapes_stay_clean(self):
        for line in (
            '{"token_count": 1234567890123456789012}',
            '"secret_name": "projects/1234/secrets/mail-password/versions/1"',
            'password_reset_template = "emails/password_reset_v2_template"',
            "tokenizer_path = '/usr/local/share/tokenizers/v2/base'",
            "Authorization: Bearer ${TOKEN_FROM_THE_ENVIRONMENT_1}",
            "Authorization: Bearer <your-token-goes-here-1234>",
            "Bearer authentication_is_described_in_the_docs",
            "the bearer of this letter is entitled to one coffee",
            "secret_key = settings.payment_provider_key_v2.value",
            "SECRET_KEY = os.environ['DJANGO_SECRET_KEY_FOR_APP_1']",
        ):
            with self.subTest(line=line):
                self.assertEqual(self.scan.scan_text(line, []), [])


class OrdinaryWordsAreNotSecrets(unittest.TestCase):
    """A scan that stops on ordinary words gets switched off, so these pass."""

    @classmethod
    def setUpClass(cls):
        cls.scan = load_scan()

    def env(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".env"
            p.write_text(text, encoding="utf-8")
            return self.scan.read_env(str(p))

    def test_a_key_shape_inside_a_longer_word_is_not_a_hit(self):
        for line in ("see task-update-customer-documents for the steps",
                     "the risk-assessment-for-the-new-customers page",
                     "run ask_" + "live_" + "abcdefghijklmnop1234 again"):
            with self.subTest(line=line):
                self.assertEqual(self.scan.scan_text(line, []), [])

    def test_a_key_that_starts_its_word_is_still_a_hit(self):
        for name in ("model provider key", "live payment key"):
            for line in (SAMPLES[name], "use " + SAMPLES[name] + " here", 'x="' + SAMPLES[name] + '"',
                         "key=" + SAMPLES[name], "(" + SAMPLES[name] + ")"):
                with self.subTest(line=line):
                    self.assertIn(name, self.scan.scan_text(line, []))

    def test_a_setting_in_the_env_file_is_not_looked_for(self):
        self.assertEqual(self.env(
            "NODE_ENV=production\nAPP_NAME='My Small Shop'\nSMTP_HOST=smtp.mailhost.example\n"
            "MAIL_USER=ana.perez@work.example\nCHAT_ID=1234567890\nPHONE=+57 300 123 4567\n"), [])

    def test_a_setting_is_looked_for_when_its_name_says_secret(self):
        self.assertEqual(self.env(
            "DB_PASSWORD=correcthorse\nAPI_KEY=abcdefghij\nMAIL_TOKEN=ana.perez@work.example\n"
            "CLIENT_SECRET=1234567890\n"),
            ["correcthorse", "abcdefghij", "ana.perez@work.example", "1234567890"])

    def test_an_id_is_a_setting_because_connectors_are_handed_ids_all_day(self):
        # a sheet, a database, a chat: the call that reads it names it
        self.assertEqual(self.env(
            "SHEET_ID=1AbC2dEf3GhI4jKl\nNOTION.DATABASE-ID=0a1b2c3d4e5f\nfolderId=9z8y7x6w5v\n"), [])
        self.assertEqual(self.env("ACCESS_KEY_ID=abc123def456\nIDENTITY=zz99yy88xx77\n"),
                         ["abc123def456", "zz99yy88xx77"])

    def test_a_value_that_mixes_letters_and_digits_is_looked_for_under_any_name(self):
        self.assertEqual(self.env("NOTE=" + ENV_VALUE + "\nHOOK=https://hooks.example/T0/B0\n"),
                         [ENV_VALUE, "https://hooks.example/T0/B0"])


if __name__ == "__main__":
    unittest.main()
