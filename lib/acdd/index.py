"""Build the session-start index: where things stand, read from files and git.

Nothing here is written by hand and nothing reaches the network. `build` reads
the mission's files and asks git three local questions (intents with no
receipt, the cached check result, the count of DEBT: markers). A folder that is
not a repo, a repo with no commits, or a machine with no git simply gets an
index without those lines.

A session started in a work repo that a .mission line ties to the mission also
gets the intents and DEBT: markers of that work repo, and the result of that
repo's own check beside the mission's. The root file stays in
the work repo, where the harness loads it; only a work repo with no AGENTS.md
of its own is given the mission's, which the harness does not load from
another folder.

`run_live` is the one part that runs anything: pointer proofs and the root
check. Only `acdd-status --live` calls it.
"""
import csv
import hashlib
import io
import json
import os
import re
import subprocess
from datetime import date as Date
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from . import files, mission

LIMIT = 10000  # the harness's cap on what a session-start hook may inject
CUT = "(index cut; run acdd-status, or ask the owner for /acdd:status)"
MAX_LINES = 10  # per section that can grow without bound, then "+N more"
MAX_LINE = 300  # characters; one long line must not push the rest out
MAX_DATA_BYTES = 5 * 1024 * 1024
GIT_TIMEOUT = 5  # seconds; the hook has 20 in all
PROOF_TIMEOUT = 60
CHECK_TIMEOUT = 120

RULES_SHARE = 4000  # characters of the mission's root file a linked session is given
ROOT_FILE = "AGENTS.md"

TITLES = ("RULES", "UNSETTLED", "PROBLEMS", "GUARD", "ASKS", "GOALS", "FACTS", "CHECK", "DEBT", "FILES")
# What the outward guard does with a connector, for the agent: a mission written
# before this default has no line about it, and the guard's question is in
# English whatever the owner speaks.
GUARD = (
    "- A connector needs no pointer to be used. Reads, and changes such as a new or updated page, "
    "pass with no question. The guard asks before a call other people will see, one that goes "
    "public, one that moves money, and one that deletes or cancels.",
    "- Before such a call, tell the owner in one line, in the owner's language, what it does, to "
    "whom and how much: the guard's own question is short and in English.",
)
NOT_FACTS = ("pointers", "authorizations", "people", "models")
# How the two files a session writes most are shaped, so that writing one costs
# no reading. Measured on 2026-12-17 over 208 fresh sessions: with a log's
# columns here, recording a measurement took half the tool calls; a path to the
# formats page made the strongest model read that page and spend more, so none
# is printed. The section comes last: it is the first thing a full index drops.
ASK_SHAPE = ("- A new ask is asks/<date>-<slug>.md, one `key: value` a line: question, options, pick, if-silent, "
             "answers, goal, date, blocker. `pick` is your own choice and work goes on with it; `blocker: yes` "
             "only at one of the four blockers.")
ROW = "- A measurement is one new last row, with its date and how it was measured."
FILES_LIMIT = 1000  # characters for the whole section
CHECK_CACHE = os.path.join("acdd", "check.json")
# Windows cannot start a file by its first line, and says any file may be
# executed, so there a check is handed to `sh` (Git for Windows has one).
WINDOWS = os.name == "nt"

_INTENT = re.compile(r"^Intent:\s*(.+)$", re.IGNORECASE)
_RECEIPT = re.compile(r"^Receipt-for:\s*([0-9a-fA-F]{4,40})\b", re.IGNORECASE)


# ---------------------------------------------------------------- helpers

def _one(text, limit: int = MAX_LINE) -> str:
    """One line of plain text: a file name or a value may hold line breaks,
    and a line break here could pass itself off as another section."""
    flat = " ".join(str(text).split())
    if len(flat) > limit:
        flat = flat[:limit - 1].rstrip() + "…"
    return flat


def _days(n: int, word: str) -> str:
    return "%d day%s %s" % (n, "" if n == 1 else "s", word)


def _capped(lines: List[str]) -> List[str]:
    if len(lines) <= MAX_LINES:
        return lines
    return lines[:MAX_LINES] + ["+%d more" % (len(lines) - MAX_LINES)]


def _git(m, *args) -> Optional[str]:
    """git's output, or None when git is absent, slow, or says no."""
    try:
        done = subprocess.run(
            ["git", "-C", str(m), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            timeout=GIT_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", "replace")


def git_dir(m) -> Optional[Path]:
    """The git folder of the repo `m` is in, or None when it is in none."""
    out = _git(m, "rev-parse", "--absolute-git-dir")
    if out is None:
        return None
    out = out.rstrip("\r\n")
    return Path(out) if out else None


def _place(folder) -> Optional[Tuple[Path, str]]:
    """(the git folder of the repo `folder` is in, `folder` as a path from the
    top of its tree, which is '' at the top); None when it is in no repo. Two
    questions to git, each answered whole: a path may hold a line break."""
    gitdir = git_dir(folder)
    if gitdir is None:
        return None
    below = _git(folder, "rev-parse", "--show-prefix")
    if below is None:
        return None
    return gitdir, below.rstrip("\r\n").rstrip("/")


def _outside(session, m) -> Optional[Path]:
    """The session's folder when it is not the mission or inside it, else None.

    A git worktree kept inside the mission folder, of the mission or of a
    work repo tied to it, is a tree of its own with its own check and its own
    commits. A ship from it runs that check, so a session there counts as
    outside, the same as in a tree kept beside the mission."""
    if session is None:
        return None
    try:
        here, home = Path(session).resolve(), Path(m).resolve()
    except (OSError, RuntimeError):
        return None
    if here == home:
        return None
    if home in here.parents:
        try:
            tied = mission.link(here)
        except mission.MissionError:
            tied = None
        if tied is None:
            return None
    return here


# ---------------------------------------------------------------- sections

def _work_top(session: Path) -> Path:
    """The work folder a session outside the mission is in: the nearest folder
    at or above it that holds the .mission line, looked for no higher than the
    top of its git tree. A worktree has no .mission, and one kept inside the
    main checkout has the main checkout's above it, which is not its own:
    there the folder the session was handed over with is the answer."""
    for folder in [session] + list(session.parents):
        if (folder / ".mission").is_file():
            return folder
        if (folder / ".git").exists():
            break
    return session


def _rules(m, session: Path) -> List[str]:
    """The mission's root file, for a session in a work repo that has none of
    its own. A work repo that keeps its AGENTS.md (where the seed leaves it)
    gets no section: the harness loads that file itself."""
    top = _work_top(session)
    if (top / ROOT_FILE).is_file():
        return []
    path = Path(m) / ROOT_FILE
    try:
        with open(str(path), "rb") as handle:
            text = handle.read(4 * RULES_SHARE + 1).decode("utf-8", "replace").strip()
    except OSError:
        return ["- no %s could be read in %s or in the mission (%s); its rules are not loaded here"
                % (ROOT_FILE, _one(top, 500), _one(m, 500))]
    lines = ["(from %s, which a session in this folder does not load by itself)" % _one(path, 500)]
    if len(text) <= RULES_SHARE:
        return lines + text.split("\n")
    kept = text[:RULES_SHARE]
    if "\n" in kept:
        kept = kept[:kept.rindex("\n")]
    return lines + kept.rstrip().split("\n") + ["(rules cut; the rest is in %s)" % _one(path, 500)]


def _unsettled(m) -> List[str]:
    out = _git(m, "log", "--format=%H%x1f%cs%x1f%B%x1e", "-i", "-E",
               "--grep=^(Intent|Receipt-for):")
    if not out:
        return []
    intents: List[Tuple[str, str, str]] = []
    receipts: List[str] = []
    for record in out.split("\x1e"):
        parts = record.strip("\n").split("\x1f", 2)
        if len(parts) != 3:
            continue
        sha, day, body = parts
        for line in body.splitlines():
            line = line.strip()
            intent = _INTENT.match(line)
            if intent:
                intents.append((sha, day, intent.group(1)))
                continue
            receipt = _RECEIPT.match(line)
            if receipt:
                receipts.append(receipt.group(1).lower())
    lines = []
    for sha, day, text in intents:  # newest first, as git gives them
        if any(sha.startswith(r) for r in receipts):
            continue
        lines.append("- %s — %s — intended %s" % (sha[:7], _one(text), day))
    return _capped(lines)


def _problems(found: List[str]) -> List[str]:
    return _capped(["- " + _one(p) for p in found])


def _tracked_private(folder, where: str = "") -> List[str]:
    """A problem line when git already tracks `.env` or files of `private/` in
    `folder`: an ignore line written afterwards does not hide them."""
    names = [n for n in (_git(folder, "ls-files", "-z", "--", ".env", "private") or "").split("\0") if n]
    found = [".env"] if ".env" in names else []
    held = sum(1 for n in names if n.startswith("private/"))
    if held:
        found.append("private/ (%d file%s)" % (held, "" if held == 1 else "s"))
    if not found:
        return []
    return ["%s %s tracked by git%s: an ignore line does not hide what git already tracks, so it is "
            "pushed with the rest. `git rm --cached` stops the tracking and keeps the file; it changes "
            "the repo for everybody who uses it, so it is the owner's call"
            % (" and ".join(found), "is" if len(found) == 1 and held <= 1 else "are", where)]


def _asks(asks) -> List[str]:
    # blockers first, then newest first; an ask with no date goes last
    ordered = sorted(asks, key=lambda a: a.slug, reverse=True)
    ordered.sort(key=lambda a: a.date or Date.min, reverse=True)
    ordered.sort(key=lambda a: not a.blocker)
    lines = []
    for a in ordered:
        line = "- %s — %s — pick: %s — answers: %s" % (
            _one(a.slug), _one(a.question) or "(no question written)",
            _one(a.pick) or "(none yet)", _one(a.answers))
        if a.blocker:
            line += " — blocker"
        lines.append(line)
    return _capped(lines)


def _latest(m, know: str) -> str:
    """What is last known about a goal, without running or fetching anything."""
    parts = know.split()
    if not parts or parts[0] == "owner":
        return "closes on the owner's word"
    if parts[0] == "cmd":
        return "known by running: %s" % _one(know.split(None, 1)[1] if len(parts) > 1 else "")
    if parts[0] != "data" or len(parts) < 3:
        return "closes on the owner's word"
    column = parts[-1]
    rel = " ".join(parts[1:-1])
    shown = _one(rel)
    try:
        with open(str(Path(m) / rel), "rb") as handle:
            raw = handle.read(MAX_DATA_BYTES + 1)
    except FileNotFoundError:
        return "no %s yet" % shown
    except OSError:
        return "%s cannot be read" % shown
    if len(raw) > MAX_DATA_BYTES:
        return "%s is too large to read here" % shown
    try:
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig", "replace").replace("\x00", ""))))
    except csv.Error:
        return "%s cannot be read" % shown
    rows = [r for r in rows if r]
    if not rows:
        return "no measurement yet"
    header = [cell.strip() for cell in rows[0]]
    if column not in header:
        return "no column %s in %s" % (_one(column), shown)
    at = header.index(column)
    best = None  # (date, value); a later row wins a tie
    for row in rows[1:]:
        try:
            day = Date.fromisoformat(row[0].strip())
        except ValueError:
            continue
        if at >= len(row) or not row[at].strip():
            continue
        if best is None or day >= best[0]:
            best = (day, row[at].strip())
    if best is None:
        return "no measurement yet"
    return "%s on %s" % (_one(best[1], 60), best[0].isoformat())


def _goals(m, goals, today: Date) -> List[str]:
    lines = []
    for g in goals:
        if g.closed is not None:
            continue
        if g.deadline is None:
            due = "no deadline read"
        else:
            left = (g.deadline - today).days
            due = "due %s (%s)" % (g.deadline.isoformat(),
                                   _days(left, "left") if left >= 0 else _days(-left, "late"))
        lines.append("- %s — %s — %s — %s" % (
            _one(g.slug), _one(g.target) or "(no target written)", due, _latest(m, g.know)))
    return lines


def _facts(m) -> List[str]:
    try:
        names = sorted(p.stem for p in (Path(m) / "facts").iterdir()
                       if p.is_file() and not p.name.startswith(".")
                       and p.name.lower() not in files.NOT_RECORDS)
    except OSError:
        return []
    return ["- " + _one(n) for n in names if n not in NOT_FACTS]


def _cache_file(gitdir: Path, below: str) -> Path:
    """Where the last result of the check in one folder is kept. The top of
    the tree has check.json, as every version has had it. A folder under it
    has a file of its own beside that one, named after its path from the top.
    One file for each folder: two folders of one repository tied to missions
    each keep their own result, and no write for one touches another's."""
    if not below:
        return gitdir / CHECK_CACHE
    name = hashlib.sha1(below.encode("utf-8", "surrogateescape")).hexdigest()[:16]
    return gitdir / "acdd" / ("check.%s.json" % name)


def _kept(folder) -> Tuple[Optional[dict], bool]:
    """(the result kept for the check in `folder`, whether one is there that
    cannot be read). A result an earlier version kept names no folder and is
    in check.json, so it counts for the top of the tree."""
    place = _place(folder)
    if place is None:
        return None, False
    try:
        record = json.loads(_cache_file(*place).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, False
    except (OSError, ValueError):
        return None, True
    if not isinstance(record, dict) or (place[1] and record.get("folder") != place[1]):
        return None, True
    return record, False


def _cached(folder, today: Date) -> Optional[str]:
    """The last result of the check in `folder`, in words; None when none is kept."""
    unread = "the cached result cannot be read"
    record, broken = _kept(folder)
    if broken:
        return unread
    if record is None:
        return None
    try:
        result = record["result"]
        ran = datetime.fromisoformat(record["at"]).date()
    except (ValueError, KeyError, TypeError):
        return unread
    if result not in ("pass", "fail"):
        return unread
    detail = record.get("detail")
    if result == "fail" and isinstance(detail, str) and detail:
        result += " (%s)" % _one(detail, 80)
    age = (today - ran).days
    return "%s, run %s" % (result, "today" if age <= 0 else _days(age, "ago"))


def _check(m, gitdir: Optional[Path], outside: Optional[Path], today: Date) -> List[str]:
    """The mission's check, and for a session in a work folder tied to it that
    folder's own: before a ship both run, so a session there is told of both."""
    lines = ["- " + (_cached(m, today) or "no check yet")] if gitdir else []
    if outside is None:
        return lines
    work = _work_top(outside)
    if not (work / "check").is_file() or git_dir(work) is None:
        return lines
    if not (Path(m) / "check").is_file():
        lines = []  # the one check there is, is the work folder's
    return lines + ["- in %s: %s" % (_one(work, 500), _cached(work, today) or "not run yet")]


def _debt(m, where: str = "") -> List[str]:
    out = _git(m, "grep", "-I", "-c", "-F", "-e", "DEBT:")
    if not out:
        return []
    total = 0
    for line in out.splitlines():
        count = line.rpartition(":")[2]
        if count.isdigit():
            total += int(count)
    if not total:
        return []
    return ["- %d line%s marked DEBT: in tracked files%s" % (total, "" if total == 1 else "s", where)]


# ---------------------------------------------------------------- the index

def _lapsed_for_no_file(m, auths) -> List[str]:
    """An allow line whose goal= names no file: the guard takes the goal for
    closed and asks every time, and nothing else says why."""
    paths, problems = files._markdown_files(m, "goals")
    if problems:
        return []
    known = {p.stem for p in paths}
    out = []
    for a in auths:
        if a.kind == "allow" and a.goal and a.goal not in known:
            line = ("%s: goal=%s names no file in goals/, so that allow line is not applied "
                    "(the name is the file's, without .md)" % (files.AUTHS, a.goal))
            if line not in out:
                out.append(line)
    return out


def _first_row(m, rel: str) -> Optional[str]:
    """The first line of a data file inside the mission, or None."""
    try:
        root = Path(m).resolve()
        real = (root / rel).resolve()
        inside = [part.lower() for part in real.relative_to(root).parts]
        # what the deny rules keep away from the agent is not printed to it either
        if not inside or inside[0] == "private" or inside[-1] == ".env" or not real.is_file():
            return None
        with open(str(real), "rb") as handle:
            raw = handle.read(2048)
    except (OSError, ValueError, RuntimeError):  # RuntimeError: a link that loops, before 3.12
        return None
    rows = raw.decode("utf-8-sig", "replace").replace("\x00", "").splitlines()
    return (rows[0].strip() if rows else "") or None


def _files(m, goals) -> List[str]:
    named: List[str] = []
    for g in goals:
        parts = g.know.split()
        if g.closed is None and len(parts) >= 3 and parts[0] == "data":
            rel = " ".join(parts[1:-1])
            if rel not in named:
                named.append(rel)
    try:
        logs = sorted("log/" + p.name for p in (Path(m) / "log").iterdir()
                      if p.suffix == ".csv" and p.is_file() and not p.name.startswith("."))
    except OSError:
        logs = []
    lines = [ASK_SHAPE]
    room = FILES_LIMIT - len(ASK_SHAPE) - len(ROW) - 30  # 30: the "+N more" line and the line breaks around it
    shown = left = 0
    for rel in named + [name for name in logs if name not in named]:
        head = _first_row(m, rel)
        if head is None:
            continue
        line = "- %s: %s" % (_one(rel, 100), _one(head, 160))
        if left or len(line) + 1 > room:
            left += 1
            continue
        room -= len(line) + 1
        shown += 1
        lines.append(line)
    if left:
        lines.append("- +%d more in log/" % left)
    if shown or left:
        lines.append(ROW)
    return lines


def _cut(text: str) -> str:
    if len(text) <= LIMIT:
        return text
    room = LIMIT - len(CUT) - 1
    kept: List[str] = []
    size = 0
    for line in text.split("\n"):
        if size + len(line) + 1 > room:
            break
        kept.append(line)
        size += len(line) + 1
    # no blank line and no title with nothing under it just above the cut line
    while kept and (not kept[-1].strip() or kept[-1] in TITLES):
        kept.pop()
    return "\n".join(kept + [CUT])


def build(m, today: Date, session=None) -> str:
    """The index for mission `m` as of `today`; never more than LIMIT characters.

    `session` is the folder the session started in. When it is outside the
    mission (a work repo with a .mission line), that repo's intents and DEBT:
    markers are read too, its own check is shown beside the mission's, and if
    it has no AGENTS.md of its own the mission's rules come right after the
    title.
    """
    m = Path(m)
    outside = _outside(session, m)
    _, pointer_problems = files.load_pointers(m)
    auths, auth_problems = files.load_auths(m)
    goals, goal_problems = files.load_goals(m)
    asks, ask_problems = files.load_asks(m)
    gitdir = git_dir(m)
    unsettled = _unsettled(m) if gitdir else []
    debt = _debt(m) if gitdir else []
    tracked = _tracked_private(m) if gitdir else []
    if outside is not None and git_dir(outside) not in (None, gitdir):
        top = (_git(outside, "rev-parse", "--show-toplevel") or "").rstrip("\r\n") or str(outside)
        unsettled += _unsettled(top)
        debt += _debt(top, " of %s" % _one(top, 500))
        tracked += _tracked_private(outside, " in %s" % _one(outside, 500))

    sections = [
        ("RULES", _rules(m, outside) if outside is not None else []),
        ("UNSETTLED", unsettled),
        ("PROBLEMS", _problems(pointer_problems + auth_problems + _lapsed_for_no_file(m, auths)
                               + goal_problems + ask_problems + tracked)),
        ("GUARD", list(GUARD)),
        ("ASKS", _asks(asks)),
        ("GOALS", _goals(m, goals, today)),
        ("FACTS", _facts(m)),
        ("CHECK", _check(m, gitdir, outside, today)),
        ("DEBT", debt),
        ("FILES", _files(m, goals)),
    ]
    blocks = ["ACDD index, %s (mission: %s)" % (today.isoformat(), _one(m, 500))]
    blocks += ["\n".join([title] + lines) for title, lines in sections if lines]
    return _cut("\n\n".join(blocks))


# ---------------------------------------------------------------- live

def _run(command, m, timeout: int, shell: bool = False) -> Tuple[bool, str]:
    """(passed, why not). Output is dropped: only pass or fail is reported."""
    try:
        done = subprocess.run(command, shell=shell, cwd=str(m), timeout=timeout,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return False, "no answer in %d s" % timeout
    except (OSError, subprocess.SubprocessError) as e:
        return False, _one(getattr(e, "strerror", None) or e, 80)
    if done.returncode == 0:
        return True, ""
    return False, "exit %d" % done.returncode


def run_check(m) -> Optional[Tuple[bool, str]]:
    """Run the mission's root check. None when there is no check file."""
    check = Path(m) / "check"
    if not check.is_file():
        return None
    if not WINDOWS and os.access(str(check), os.X_OK):
        return _run([str(check)], m, CHECK_TIMEOUT)
    return _run(["sh", str(check)], m, CHECK_TIMEOUT)


def _tree(m) -> Tuple[Optional[str], bool]:
    """(the commit HEAD is at, whether nothing differs from it); (None, False)
    when git cannot say."""
    head = _git(m, "rev-parse", "--verify", "--quiet", "HEAD")
    status = _git(m, "status", "--porcelain")
    head = head.strip() if head else None
    return head or None, bool(head) and status is not None and not status.strip()


def _trees(folders) -> Optional[dict]:
    """{folder: the commit it is at} for folders a check may read besides its
    own repo; None when one of them is not a repo with a commit and a clean
    tree, since nothing then says whether it has changed."""
    out = {}
    for folder in folders or ():
        head, clean = _tree(folder)
        if not head or not clean:
            return None
        out[os.path.realpath(str(folder))] = head
    return out


def cached_pass(m, others=(), now: Optional[datetime] = None) -> bool:
    """True when the cached result of the check in `m` is a pass recorded on
    the day of `now` (today) for the commit HEAD is at, with a clean tree then
    and now, and the same holds for each of `others`: the folders that check
    may read as well (the mission, from a linked work repo). That lets a check
    too slow for a hook be run beforehand by `acdd-status --live`; the hook
    asks this only after the check could not finish in time. The result asked
    about is the one kept for that folder, not for another of its repository."""
    record, _ = _kept(m)
    if record is None:
        return False
    try:
        ran = datetime.fromisoformat(record["at"]).date()
    except (ValueError, KeyError, TypeError):
        return False
    if record.get("result") != "pass" or record.get("clean") is not True:
        return False
    if ran != (now or datetime.now()).date():
        return False
    head, clean = _tree(m)
    if not clean or head is None or record.get("head") != head:
        return False
    trees = _trees(others)
    return trees is not None and record.get("with", {}) == trees


def cache_check(m, passed: bool, detail: str, now: datetime, others=()) -> bool:
    """Remember the result of the check in `m` inside the git folder, where it
    is never committed. False when there is no repo or the file cannot be
    written. `others` are the folders the check may read besides its own repo;
    the commit each is at is recorded with the result. Only the file of that
    folder is written."""
    place = _place(m)
    if place is None:
        return False
    target = _cache_file(*place)
    record = {"result": "pass" if passed else "fail", "at": now.isoformat(timespec="seconds")}
    if place[1]:
        record["folder"] = place[1]
    if detail:
        record["detail"] = detail
    # what the result was about: a pass stands only for these commits, unchanged
    head, clean = _tree(m)
    if head:
        trees = _trees(others)
        record["head"] = head
        record["clean"] = clean and trees is not None
        if trees:
            record["with"] = trees
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(record) + "\n", encoding="utf-8")
    except OSError:
        return False
    return True


def _verdict(passed: bool, detail: str) -> str:
    if passed:
        return "pass"
    return "fail (%s)" % detail if detail else "fail"


def run_live(m, now: datetime, repo=None) -> List[str]:
    """Run each pointer's proof and the root check; one pass/fail line each.
    `repo` is the linked work repo the session is in, if any: its own check is
    run and cached as well."""
    lines = []
    pointers, _ = files.load_pointers(m)
    for p in pointers:
        if not p.proof:
            continue
        lines.append("- proof %s: %s" % (_one(p.name), _verdict(*_run(p.proof, m, PROOF_TIMEOUT, shell=True))))
    linked = repo if repo is not None and _outside(repo, m) is not None else None
    result = run_check(m)
    if result is None:
        lines.append("- check: no check file")
    else:
        cache_check(m, result[0], result[1], now, [linked] if linked is not None else [])
        lines.append("- check: %s" % _verdict(*result))
    if linked is not None:
        result = run_check(repo)
        if result is not None:
            cache_check(repo, result[0], result[1], now, [m])
            lines.append("- check in %s: %s" % (_one(repo, 500), _verdict(*result)))
    return lines
