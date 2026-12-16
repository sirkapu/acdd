"""What runs before something leaves: the secret scan over what is going out,
and the checks before a ship.

The guard's decision (guard.py) says whether a call is outward and whether it
ships. This module does the work that needs files and processes: it gathers
the text that is about to leave, looks for secrets in it with bin/acdd-scan,
and runs the check files.

A session may sit in a work repo that a .mission line ties to a private
mission folder. Only facts/, asks/, goals/ and .env move out of a shared repo,
so its `check`, its desks/ and a running job's .env are still there: the
functions below take that repo as `repo` and read both places.
"""
import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from fnmatch import fnmatchcase
from pathlib import Path
from typing import List, Optional, Tuple

from . import guard, index, shell

MAX_BYTES = 5 * 1024 * 1024   # read from any one file, and from one push
MAX_FILES = 40                # files named by one call that are opened
CHECK_TIMEOUT = 120           # seconds for one check file
GIT_TIMEOUT = 20              # seconds; the hook has 60 in all

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCAN = os.path.join(PLUGIN_ROOT, "bin", "acdd-scan")
WINDOWS = os.name == "nt"  # there a check is handed to `sh`: see index.WINDOWS

CALL = "the call itself"
PUSH = "the commits being pushed"
MESSAGES = "the messages of the commits being pushed"

_scan = None


class ShippingError(Exception):
    """What is going out could not be read in full; the message is for the person."""


# ---------------------------------------------------------------- the scan

def scanner():
    """bin/acdd-scan as a module. It has no .py ending, so it is loaded by path."""
    global _scan
    if _scan is None:
        loader = importlib.machinery.SourceFileLoader("acdd_scan", SCAN)
        spec = importlib.util.spec_from_loader("acdd_scan", loader)
        module = importlib.util.module_from_spec(spec)
        was = sys.dont_write_bytecode
        sys.dont_write_bytecode = True  # no cache folder inside the plugin's bin/
        try:
            loader.exec_module(module)
        finally:
            sys.dont_write_bytecode = was
        _scan = module
    return _scan


def env_values(m, repo=None) -> List[str]:
    """The values long enough to look for in the mission's .env and, from a
    linked work repo, in that repo's own .env at its top level."""
    scan = scanner()
    values = list(scan.read_env(os.path.join(str(m), ".env")))
    if repo is not None:
        values += [v for v in scan.read_env(os.path.join(str(repo), ".env")) if v not in values]
    return values


def generic() -> str:
    """The name of the scan's one pattern that can fire on ordinary code."""
    return scanner().GENERIC


def find_secrets(parts, values) -> List[Tuple[str, int, str]]:
    """[(where, line, pattern name)] over (where, text) parts; never the secret."""
    scan = scanner()
    hits = []
    for where, text in parts:
        for line, name in scan.scan_lines(text, values):
            hits.append((where, line, name))
    return hits


def looks_secret(text: str, values) -> bool:
    return bool(scanner().scan_text(text, values))


# ---------------------------------------------------------------- what is going out

def _strings(value, out: List[str]) -> List[str]:
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            _strings(item, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _strings(item, out)
    return out


def _read_file(path: str) -> Optional[str]:
    """Up to MAX_BYTES of a regular file as text; None when it cannot be read."""
    try:
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as handle:
            return handle.read(MAX_BYTES).decode("utf-8", "replace")
    except (OSError, ValueError):
        return None


_INSIDE_A_WORD = re.compile(r"[=@;,]")


def _word_names(word: str) -> List[str]:
    """What one word of a shell command may name as a file: the word itself,
    what follows each `=` or `@` in it (`--file=notes.txt`, `-d @body.json`,
    `-F file=@a.png;type=image/png`), and the pieces between those marks. The
    word arrives with its quotes and escapes removed, so a path with a space
    in it is still one name."""
    names = [word]
    for k, ch in enumerate(word):
        if ch in "=@":
            rest = word[k + 1:].lstrip("@")
            names += [rest, rest.partition(";")[0]]
    names += _INSIDE_A_WORD.split(word)
    return names


def _command_names(command: str) -> List[str]:
    names = []
    for seg in shell.parse(command):
        for word in seg.words:
            names += _word_names(word)
        names += [t for t in list(seg.ins) + list(seg.outs) if not shell.FD.match(t)]
    return names


def _file_candidates(tool_name: str, strings: List[str]) -> List[str]:
    """Strings that may name a file: a whole value, and for a shell command
    each of its words as the shell would read them, with the files it
    redirects (`-d @"my notes/body.json"`, `--file=notes.txt`, `< rows.csv`)."""
    seen, out = set(), []
    for s in strings:
        found = [s.strip()] if len(s) <= 4096 and "\n" not in s else []
        if tool_name == "Bash":
            found += _command_names(s)
        for name in found:
            if name and len(name) <= 4096 and "\0" not in name and name not in seen:
                seen.add(name)
                out.append(name)
    return out


def _git(folder: str, *args) -> Optional[bytes]:
    """git's output; None when git is absent or says no. A git that does not
    answer in time is an error: what leaves could not be read."""
    try:
        done = subprocess.run(["git", "-C", folder, *args], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                              timeout=GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ShippingError("git did not answer in %d s while reading what is about to be pushed"
                            % GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


_GIT_ELSEWHERE = ("--git-dir", "--work-tree")
# The same two, said through the environment.
_GIT_ELSEWHERE_ENV = ("GIT_DIR", "GIT_WORK_TREE")


def pushes(command: str, cwd: str) -> List[Tuple[str, List[str]]]:
    """(folder, the words after `push`) for every `git push` in a shell
    command: `cd` and `git -C` are followed, the rest of the command is not
    run or guessed at.

    Raises ShippingError for a push whose folder the words do not settle: a
    `cd` or `-C` into a variable or a command's output, or a repo named with
    --git-dir or --work-tree, or with GIT_DIR or GIT_WORK_TREE (written before
    the command, or exported earlier in it), none of which is followed here."""
    base = os.path.abspath(str(cwd))
    unknown = None  # the `cd` target that left the folder unknown, if any
    exported = None  # GIT_DIR or GIT_WORK_TREE, once the command exports it
    found = []
    for seg in shell.parse(str(command or "")):
        words = shell.norm(seg.words)
        if words[:1] == ["export"]:
            names = [w.partition("=")[0] for w in words[1:]]
            exported = exported or next((n for n in names if n in _GIT_ELSEWHERE_ENV), None)
            continue
        if words[:1] == ["cd"] and len(words) > 1 and words[1] != "-":
            where = os.path.expanduser(words[1])
            if any(ch in where for ch in "$`"):
                unknown = unknown or words[1]
            elif os.path.isabs(where):
                base, unknown = os.path.normpath(where), None
            else:
                base = os.path.normpath(os.path.join(base, where))
            continue
        if words[:2] != ["git", "push"]:
            continue
        named = next((n for n, _ in seg.env if n in _GIT_ELSEWHERE_ENV), None) or exported
        if named:
            # the name only: the value is the owner's path, and nothing here needs it
            raise ShippingError("the push names its repo with %s in the environment, which is not "
                                "followed here; push from inside the repo or with git -C" % named)
        folder, lost = base, unknown
        raw = list(seg.words)
        for k in range(1, len(raw)):
            if raw[k] == "push":
                break
            if raw[k].partition("=")[0] in _GIT_ELSEWHERE:
                raise ShippingError("the push names its repo with %s, which is not followed here; "
                                    "push from inside the repo or with git -C" % raw[k].partition("=")[0])
            if raw[k] == "-C" and k + 1 < len(raw):
                where = os.path.expanduser(_fixed(raw[k + 1]))
                if os.path.isabs(where):
                    folder, lost = os.path.normpath(where), None
                else:
                    folder = os.path.normpath(os.path.join(folder, where))
        if lost is not None:
            _fixed(lost)
        if (folder, words[2:]) not in found:
            found.append((folder, words[2:]))
    return found


def push_folders(command: str, cwd: str) -> List[str]:
    """The folder of every `git push` in a shell command."""
    folders = []
    for folder, _ in pushes(command, cwd):
        if folder not in folders:
            folders.append(folder)
    return folders


def _in_a_repo(folder: str) -> None:
    """Raises ShippingError unless `folder` is inside a git repo that answers.
    "git said no" then never reads as "nothing to send": a folder that is not
    there, or is no repo, is not one with no commit yet."""
    if _git(folder, "rev-parse", "--git-dir") is None:
        raise ShippingError("%s is not a folder git can read as a repo, so what the push would "
                            "send from it is not known" % folder)


def _push_range(folder: str) -> Optional[List[str]]:
    """Revision arguments for what a push that names no remote would send from
    `folder`: the commits past the upstream, or with no upstream the commits
    no remote has (all of HEAD when there is no remote branch at all). None
    when the repo has no commit; ShippingError when `folder` is no repo."""
    _in_a_repo(folder)
    if _git(folder, "rev-parse", "--verify", "--quiet", "HEAD") is None:
        return None
    if _git(folder, "rev-parse", "--verify", "--quiet", "@{u}") is not None:
        return ["@{u}..HEAD"]
    return ["HEAD", "--not", "--remotes"]


_PUSH_EVERY = frozenset(("--all", "--mirror", "--branches"))
_PUSH_TAKES_VALUE = frozenset(("-o", "--push-option", "--repo", "--receive-pack", "--exec"))


def _fixed(word: str) -> str:
    """`word` when the command line says all of it; a variable or a command in
    it is only known once the command runs, and then the push is refused."""
    if any(ch in word for ch in "$`"):
        raise ShippingError("the push names %s, which is only known when the command runs" % word)
    return word


def push_revs(folder: str, args: List[str]) -> Optional[List[str]]:
    """Revision arguments (for git log) for what `git push <args>` would send
    from `folder`: every commit of each source ref that the named remote does
    not have yet, whatever branch HEAD is on. None when it sends no commit
    (nothing committed yet, or a push that only deletes).

    Raises ShippingError when the words do not say what goes out: a variable,
    a source that does not resolve to a commit here, a pattern of refs, a
    folder that is not a repo.
    """
    remote, repo_option, specs = None, None, []
    every = tags = delete = False
    k = 0
    while k < len(args):
        word = args[k]
        k += 1
        if word.startswith("-") and len(word) > 1:
            name, eq, value = word.partition("=")
            if name in _PUSH_EVERY:
                every = True
                tags = tags or name == "--mirror"
            elif name == "--tags":
                tags = True
            elif name == "--delete" or (not name.startswith("--") and "d" in name[1:] and name[1] != "o"):
                delete = True
            if name in _PUSH_TAKES_VALUE and not eq:
                value = args[k] if k < len(args) else ""
                k += 1
            if name == "--repo":
                repo_option = _fixed(value)
        elif remote is None:
            remote = _fixed(word)
        else:
            specs.append(_fixed(word))
    remote = remote or repo_option

    if delete:
        return None
    if remote is None and not every and not tags:
        return _push_range(folder)
    _in_a_repo(folder)

    if remote is None:
        held = ["--not", "--remotes"]
    else:
        names = _git(folder, "remote")
        known = names is not None and remote in os.fsdecode(names).split()
        # a URL or a path has no remote-tracking refs here: nothing is known to be there
        held = ["--not", "--remotes=%s" % remote] if known else []

    sources = []
    if every:
        sources.append("--branches")
    if tags:
        sources.append("--tags")
    k = 0
    while k < len(specs):
        spec = specs[k]
        k += 1
        if spec == "tag" and k < len(specs):
            source = "refs/tags/" + specs[k]
            k += 1
        else:
            spec = spec[1:] if spec.startswith("+") else spec
            if spec == ":":
                # the matching refspec: every branch that has a namesake over there
                if "--branches" not in sources:
                    sources.append("--branches")
                continue
            source = spec.partition(":")[0]
            if not source:
                continue  # `:branch` deletes over there and sends nothing
        sha = None
        if not source.startswith(("-", "^")) and ".." not in source:
            sha = _git(folder, "rev-parse", "--verify", "--quiet", source + "^{commit}")
        if sha is None:
            raise ShippingError("the push names %s, which does not resolve to one commit in %s"
                                % (source, folder))
        sources.append(os.fsdecode(sha).strip())
    if not specs and not every and not tags:
        if _git(folder, "rev-parse", "--verify", "--quiet", "HEAD") is None:
            return None
        sources.append("HEAD")
    return sources + held if sources else None


def unchecked(command, cwd) -> Optional[str]:
    """Why the checks cannot speak for a `git push` in this command, or None.

    A check runs on the files in the folder. So it says nothing about a push
    when tracked files there hold changes that are not committed (a fix that
    was never committed makes a broken commit look right), or when the push
    carries commits that are not in the branch checked out. A push that sends
    nothing new is left alone."""
    for folder, args in pushes(command, cwd):
        revs = push_revs(folder, args)
        if not revs or not (_git(folder, "rev-list", "--max-count=1", *revs) or b"").strip():
            continue
        if (_git(folder, "status", "--porcelain", "--untracked-files=no") or b"").strip():
            return ("tracked files in %s hold changes that are not committed, so the check ran on "
                    "files that are not what is pushed. Commit them or put them aside (`git stash`), "
                    "then push again" % folder)
        cut = revs.index("--not") if "--not" in revs else len(revs)
        for source in revs[:cut]:
            if source == "HEAD":
                continue
            if (_git(folder, "rev-list", "--max-count=1", source, "--not", "HEAD", *revs[cut + 1:])
                    or b"").strip():
                return ("the push carries commits that are not in the branch checked out in %s, so "
                        "no check ran on them. Check out the branch being pushed, then push again"
                        % folder)
    return None


def _pushed(folder: str, args: List[str]) -> Optional[Tuple[str, bytes]]:
    """(commit messages, `git log -p` output in the form bin/acdd-scan reads)
    for what `git push <args>` would send from `folder`; None when it sends
    no commit."""
    revs = push_revs(folder, args)
    if revs is None:
        return None
    scan = scanner()
    messages = _git(folder, "log", "--format=%B", *revs, "--")
    diff = _git(folder, "log", "-p", "--cc", "--format=%s%%h" % scan._COMMIT_MARK.replace("\x01", "%x01"),
                *scan._DIFF_OPTIONS, *revs, "--")
    if messages is None or diff is None:
        raise ShippingError("git could not list what is about to be pushed from %s" % folder)
    if len(diff) > 4 * MAX_BYTES:
        raise ShippingError(
            "the push from %s is too large to scan here (over %d MB of changes); run "
            "acdd-scan --range on it first" % (folder, 4 * MAX_BYTES // (1024 * 1024)))
    return messages.decode("utf-8", "replace"), diff


def _pushed_text(folder: str, args: List[str]) -> str:
    got = _pushed(folder, args)
    if got is None:
        return ""
    messages, diff = got
    added = [line.lstrip("+") for line in diff.decode("utf-8", "replace").splitlines()
             if line.startswith("+") and not line.startswith("+++ ")]
    return messages + "\n" + "\n".join(added)


def _folders(command, cwd) -> List[str]:
    """The session's folder, then each folder a `cd` in the command moves to:
    a file the command names is looked for in all of them, so that
    `cd out && curl -d @notes.txt` is read like `curl -d @out/notes.txt`.
    A `cd` into a variable or a command's output is not followed."""
    base = str(cwd)
    found = [base]
    for seg in shell.parse(str(command or "")):
        words = shell.norm(seg.words)
        if words[:1] == ["cd"] and len(words) > 1 and words[1] != "-":
            where = os.path.expanduser(words[1])
            if any(ch in where for ch in "$`"):
                continue
            base = os.path.normpath(where if os.path.isabs(where) else os.path.join(base, where))
            if base not in found:
                found.append(base)
    return found


def _named_files(names, folders) -> List[Tuple[str, str]]:
    """(where, text) for up to MAX_FILES of the files `names` name, each
    looked for in every one of `folders` when its path is not a full one."""
    parts, seen = [], set()
    for name in names:
        path = os.path.expanduser(name)
        for full in [path] if os.path.isabs(path) else [os.path.join(f, path) for f in folders]:
            if len(parts) >= MAX_FILES:
                return parts
            if full in seen:
                continue
            seen.add(full)
            text = _read_file(full)
            if text is not None:
                parts.append(("the file %s" % name, text))
    return parts


def _call_parts(tool_name, tool_input, cwd) -> List[Tuple[str, str]]:
    """(where, text) for the strings of a call and the files those strings name."""
    strings = _strings(tool_input, [])
    parts = [(CALL, "\n".join(strings))] if strings else []
    folders = [cwd]
    if tool_name == "Bash" and isinstance(tool_input, dict):
        folders = _folders(tool_input.get("command", ""), cwd)
    return parts + _named_files(_file_candidates(str(tool_name), strings), folders)


def web_parts(tool_input) -> List[Tuple[str, str]]:
    """(where, text) for what a web fetch or a web search sends: every string
    of the call. No file is opened: these tools take none."""
    strings = _strings(tool_input, [])
    return [(CALL, "\n".join(strings))] if strings else []


def _substitutions(command: str) -> List[str]:
    """The commands inside every $(...) and `...` of a shell command, read
    from its text whatever the quoting: too many is the safe side here."""
    found, i = [], command.find("$(")
    while i >= 0:
        end = shell.close_paren(command, i + 2)
        found.append(command[i + 2:end])
        i = command.find("$(", i + 2)
    ticks = command.split("`")
    found += ticks[1::2]
    return found


def network_parts(command, cwd) -> List[Tuple[str, str]]:
    """(where, text) for what a shell command could carry out by a plain
    request, when it starts a network client or holds a URL: its own text, the
    files a network client is given as standard input, and the files named
    inside a command substitution (`curl "https://host/?q=$(cat notes)"`).
    Empty for any other command.

    This is narrower than what an outward call is scanned for: a file that is
    only named beside a plain request (`. ./.env && curl ...`) is not sent."""
    command, cwd = str(command or ""), str(cwd)
    if not shell.network(command):
        return []
    parts = [(CALL, command)]
    names = []
    for seg in shell.parse(command):
        if seg.words and shell.norm(seg.words)[0] in shell.NETWORK_CLIENTS:
            names += [t for t in seg.ins if not shell.FD.match(t)]
    for inner in _substitutions(command):
        names += _command_names(inner)
    fit = []
    for name in names:
        if name and name not in fit and len(name) <= 4096 and "\0" not in name:
            fit.append(name)
    return parts + _named_files(fit, _folders(command, cwd))


def outgoing_parts(tool_name, tool_input, cwd) -> List[Tuple[str, str]]:
    """(where, text) for everything a call would send: the strings of the call,
    the files those strings name, and for `git push` the commits not yet sent."""
    cwd = str(cwd)
    parts = _call_parts(tool_name, tool_input, cwd)
    if tool_name == "Bash" and isinstance(tool_input, dict):
        for folder, args in pushes(tool_input.get("command", ""), cwd):
            text = _pushed_text(folder, args)
            if text.strip():
                parts.append((PUSH, text))
    return parts


def outgoing_hits(tool_name, tool_input, cwd, values) -> List[Tuple[str, int, str]]:
    """[(where, line, pattern name)] for everything a call would send. A hit in
    a commit being pushed is named by its file and the line in that file."""
    cwd = str(cwd)
    scan = scanner()
    hits = find_secrets(_call_parts(tool_name, tool_input, cwd), values)
    if tool_name == "Bash" and isinstance(tool_input, dict):
        for folder, args in pushes(tool_input.get("command", ""), cwd):
            got = _pushed(folder, args)
            if got is None:
                continue
            messages, diff = got
            hits += [(MESSAGES, line, name) for line, name in scan.scan_lines(messages, values)]
            for where, name in scan.scan_diff(diff, values):
                commit, _, rest = where.partition(":")
                path, _, line = rest.rpartition(":")
                hits.append(("%s (commit %s, among those being pushed)" % (path, commit),
                             int(line) if line.isdigit() else 0, name))
    return hits


def outgoing_text(tool_name, tool_input, cwd) -> str:
    """Everything a call would send, as one text to scan."""
    return "\n".join(text for _, text in outgoing_parts(tool_name, tool_input, cwd))


# ---------------------------------------------------------------- the checks

def _rel(path: str, m: str) -> Optional[str]:
    """`path` as seen from the mission, or None when it is outside it."""
    try:
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(m))
    except (OSError, ValueError):
        return None
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        return None
    return rel.replace(os.sep, "/")


def changed_paths(tool_name, tool_input, cwd, m) -> List[str]:
    """The paths a ship sends, as far as the call shows them: the file an edit
changes, or the files in the commits a `git push` would send (read from
    the push's own words, as the scan does). An empty list means it cannot be
    worked out, and then every desk's check runs."""
    cwd, m = str(cwd), str(m)
    if not isinstance(tool_input, dict):
        return []
    if tool_name in guard.EDIT_TOOLS:
        path = guard._edit_path(tool_input)
        if not path:
            return []
        path = os.path.expanduser(path)
        rel = _rel(path if os.path.isabs(path) else os.path.join(cwd, path), m)
        return [rel] if rel else []
    if tool_name != "Bash":
        return []
    changed = []
    try:
        for folder, args in pushes(tool_input.get("command", ""), cwd):
            top = _git(folder, "rev-parse", "--show-toplevel")
            revs = push_revs(folder, args)
            if top is None:
                return []
            if revs is None:
                continue
            names = _git(folder, "log", "-m", "--name-only", "--format=", "-z", *revs, "--")
            if names is None:
                return []
            top = os.fsdecode(top).rstrip("\r\n")
            for name in os.fsdecode(names).split("\0"):
                name = name.strip("\n")
                if not name:
                    continue
                rel = _rel(os.path.join(top, name), m) or name
                if rel not in changed:
                    changed.append(rel)
    except ShippingError:
        return []  # what goes out could not be read, so every desk's check runs
    return changed


_PATHS_LINE = re.compile(r"^\s*paths\s*:\s*(.*)$", re.IGNORECASE)


def desk_globs(desk) -> List[str]:
    """The globs a desk claims: the `paths:` line(s) of its CLAUDE.md, comma-separated."""
    try:
        text = (Path(desk) / "CLAUDE.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    globs = []
    for line in text.splitlines():
        found = _PATHS_LINE.match(line)
        if found:
            globs += [g.strip() for g in found.group(1).split(",") if g.strip()]
    return globs


def _claims(glob: str, path: str) -> bool:
    if glob.startswith("./"):
        glob = glob[2:]
    glob = glob.rstrip("/")
    if not glob:
        return False
    return fnmatchcase(path, glob) or fnmatchcase(path, glob + "/*")


def _folder_checks(folder: Path, changed: List[str], prefix: str) -> List[Tuple[str, Path, Path]]:
    found = [(prefix + "check", folder / "check", folder)] if (folder / "check").is_file() else []
    try:
        desks = sorted(d for d in (folder / "desks").iterdir() if d.is_dir())
    except OSError:
        desks = []
    for desk in desks:
        if not (desk / "check").is_file():
            continue
        globs = desk_globs(desk)
        if not changed or not globs or any(_claims(g, p) for g in globs for p in changed):
            found.append((prefix + "desks/%s/check" % desk.name, desk / "check", folder))
    return found


def _checks(m, changed, repo=None) -> List[Tuple[str, Path, Path]]:
    """(name, check file, folder it runs in) for a ship of `changed`."""
    m = Path(m)
    changed = [str(p).replace(os.sep, "/") for p in changed or ()]
    found = _folder_checks(m, changed, "")
    if repo is not None and _rel(str(repo), str(m)) != ".":
        repo = Path(repo)
        found += _folder_checks(repo, changed, str(repo) + os.sep)
    return found


def checks_for(m, changed, repo=None) -> List[str]:
    """Names of the check files a ship of `changed` has to pass: the root check
    always, and a desk's check when the desk claims a changed path. Every desk
    check when `changed` is empty, and a desk whose globs cannot be read is
    never left out. From a linked work repo (`repo`) that repo's own check and
    desk checks count as well, named by their full path."""
    return [name for name, _, _ in _checks(m, changed, repo)]


def _run_one(check: Path, m: Path, timeout: float) -> Tuple[bool, str, bool]:
    """(passed, why not, whether it simply did not finish in time)."""
    command = [str(check)] if not WINDOWS and os.access(str(check), os.X_OK) else ["sh", str(check)]
    try:
        done = subprocess.run(command, cwd=str(m), timeout=timeout, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return False, "no answer in %d s" % timeout, True
    except (OSError, subprocess.SubprocessError) as e:
        return False, " ".join(str(getattr(e, "strerror", None) or e).split())[:80], False
    return (True, "", False) if done.returncode == 0 else (False, "exit %d" % done.returncode, False)


def _others(folder, m, repo) -> List[str]:
    """The mission and the linked work repo, without `folder` itself: what a
    check in `folder` may read besides its own repo."""
    here = os.path.realpath(str(folder))
    out = []
    for other in (m, repo):
        if other is not None and os.path.realpath(str(other)) not in [here] + out:
            out.append(os.path.realpath(str(other)))
    return out


def run_checks(m, changed, timeout: float = CHECK_TIMEOUT, budget: Optional[float] = None,
               repo=None) -> List[str]:
    """Run the checks a ship of `changed` has to pass, each in its own folder
    (the mission, or the linked work repo `repo`), and return the names of
    those that failed. A check that does not answer in `timeout` seconds counts
    as failed; so does one that `budget` (seconds for all of them together)
    leaves no time for.

    Every check that has time to run is run: a check may read what no commit
    records (a row in the linked mission, an ignored file, the outside world),
    so an earlier pass says nothing certain about now. Only a root check that
    could not finish in the time there was falls back on its remembered result,
    and that counts when it is a pass recorded today for the commits its
    folder, the mission and the work repo are at, with nothing changed since:
    that is how a check too slow for a hook passes, after `acdd-status --live`
    has run it. A root check's result is remembered for the index."""
    end = None if budget is None else time.monotonic() + budget
    failed = []
    for name, check, folder in _checks(m, changed, repo):
        root = check.parent == folder
        limit = timeout if end is None else min(timeout, end - time.monotonic())
        if limit <= 0:
            passed, detail, late = False, "no time left to run it", True
        else:
            passed, detail, late = _run_one(check, folder, limit)
        if root:
            others = _others(folder, m, repo)
            if late and index.cached_pass(folder, others):
                continue  # and the remembered pass is left as it is
            index.cache_check(folder, passed, detail, datetime.now(), others)
        if not passed:
            failed.append(name)
    return failed
