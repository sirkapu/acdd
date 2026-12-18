"""Read a mission's files: pointers, authorizations, goals, asks.

Every loader returns (items, problems). A problem is one sentence a person can
act on, starting with the file and, where there is one, the line:
"facts/pointers.md:7: no '## name' heading before this line". Loaders do not
raise on bad input, because a hand-edited file is normal and the callers (the
index and the guards) have to say what could not be read.

The two files a guard reads are parsed strictly: a line that cannot be read is
a problem, an allow line that cannot be read is dropped (so the guard asks),
and a never line is kept as long as its pointer and pattern can be read (so it
still refuses). Goals and asks are parsed loosely: lines that are not
`key: value` are the owner's words and are left alone.
"""
import math
import re
from dataclasses import dataclass, field
from datetime import date as Date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

POINTERS = "facts/pointers.md"
AUTHS = "facts/authorizations.md"

PATTERN_KINDS = ("tool", "host", "cmd")

_PATTERN_KEYS = {"reach": "reach", "read-only": "read_only", "say": "say", "ship": "ship"}
_GLOB_KEYS = {"run-in-place": "run_in_place", "unattended": "unattended"}
_TEXT_KEYS = {"what": "what", "secret": "secret", "proof": "proof"}

_AUTH_OPTIONS = ("to", "limit", "until", "goal")

_KEY_LINE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*)\s*:\s*(.*)$")
# Files a folder of records may hold that are not records: a context file at
# every layer, a generated index. Compared in lower case, since a disk may fold it.
NOT_RECORDS = frozenset(("claude.md", "agents.md", "context.md", "gemini.md", "readme.md", "index.md", "log.md"))
_HEADING = re.compile(r"^(#+)\s*(.*)$")
_RULE = re.compile(r"^(allow|never)\s*:\s*(.*)$", re.IGNORECASE)
_OPTION = re.compile(r"^(%s)=(.*)$" % "|".join(_AUTH_OPTIONS))
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:-|$)")


@dataclass
class Pointer:
    name: str
    what: str = ""
    reach: List[str] = field(default_factory=list)
    read_only: List[str] = field(default_factory=list)
    say: List[str] = field(default_factory=list)
    ship: List[str] = field(default_factory=list)
    secret: str = ""
    proof: str = ""
    run_in_place: List[str] = field(default_factory=list)
    unattended: List[str] = field(default_factory=list)
    # True when the system returns text written by people the owner cannot
    # name (an inbox, a public issue tracker): see the pause in guard.py.
    others_text: bool = False
    extra: Dict[str, str] = field(default_factory=dict)


@dataclass
class Auth:
    kind: str  # "allow" or "never"
    pointer: str
    pattern: str
    to: Optional[str] = None
    limit: Optional[float] = None
    until: Optional[Date] = None
    goal: Optional[str] = None
    sentence: str = ""


@dataclass
class Goal:
    slug: str
    target: str = ""
    deadline: Optional[Date] = None
    know: str = ""
    stop: Optional[str] = None
    result: Optional[str] = None
    closed: Optional[Date] = None


@dataclass
class Ask:
    slug: str
    question: str = ""
    pick: str = ""
    answers: str = "owner"
    goal: Optional[str] = None
    date: Optional[Date] = None
    blocker: bool = False


# ---------------------------------------------------------------- helpers

def _read(m, rel: str) -> Tuple[Optional[str], Optional[str]]:
    """(text, problem). A file that is not there is (None, None)."""
    try:
        data = (Path(m) / rel).read_bytes()
    except FileNotFoundError:
        return None, None
    except OSError as e:
        return None, "%s: cannot be read (%s)" % (rel, e.strerror or e)
    try:
        return data.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        return None, "%s: cannot be read (not UTF-8 text)" % rel


def _iso(text: str) -> Optional[Date]:
    if not _ISO_DATE.match(text):
        return None
    try:
        return Date.fromisoformat(text)
    except ValueError:
        return None


def _key(raw: str) -> str:
    return raw.lower().replace("_", "-")


def _pattern_problem(pattern: str) -> Optional[str]:
    kind, colon, rest = pattern.partition(":")
    if not colon:
        return "'%s' has no kind in front (tool:, host: or cmd:)" % pattern
    if kind not in PATTERN_KINDS:
        return "unknown pattern kind in '%s' (known: tool:, host:, cmd:)" % pattern
    if not rest.strip():
        return "'%s' has nothing after the kind" % pattern
    if kind != "cmd" and len(rest.split()) > 1:
        return "'%s' has a space in it, which only a cmd: pattern may have" % pattern
    return None


def _split_list(value: str) -> List[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


# ---------------------------------------------------------------- pointers

def load_pointers(m) -> Tuple[List[Pointer], List[str]]:
    text, problem = _read(m, POINTERS)
    if text is None:
        return [], ([problem] if problem else [])

    pointers: List[Pointer] = []
    problems: List[str] = []
    first_line: Dict[str, int] = {}
    current: Optional[Pointer] = None
    seen_keys: set = set()
    skipping = False  # under a heading that was refused; its lines belong to nothing

    def bad(n: int, what: str) -> None:
        problems.append("%s:%d: %s" % (POINTERS, n, what))

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue

        heading = _HEADING.match(line)
        if heading:
            level, name = len(heading.group(1)), heading.group(2).strip()
            if level == 1:
                continue  # a title line
            if level > 2:
                bad(n, "only '## name' headings are read, not '%s'" % line)
                continue
            current, seen_keys, skipping = None, set(), False
            if not name:
                bad(n, "a '##' heading with no name; the lines under it are ignored")
                skipping = True
            elif name in first_line:
                bad(n, "a second '## %s' (the first is on line %d); this one is ignored"
                    % (name, first_line[name]))
                skipping = True
            else:
                first_line[name] = n
                current = Pointer(name=name)
                pointers.append(current)
            continue

        if skipping:
            continue

        pair = _KEY_LINE.match(line)
        if not pair or pair.group(1) in PATTERN_KINDS:
            # "tool:x" alone on a line is a pattern that lost its key, not a key
            bad(n, "not a 'key: value' line")
            continue
        if current is None:
            bad(n, "no '## name' heading before this line")
            continue

        key, value = _key(pair.group(1)), pair.group(2).strip()
        if key in seen_keys:
            bad(n, "'%s' is given twice for '%s'; the first is kept" % (key, current.name))
            continue
        seen_keys.add(key)

        if key in _PATTERN_KEYS:
            good = []
            for pattern in _split_list(value):
                why = _pattern_problem(pattern)
                if why:
                    bad(n, why)
                else:
                    good.append(pattern)
            setattr(current, _PATTERN_KEYS[key], good)
        elif key in _GLOB_KEYS:
            setattr(current, _GLOB_KEYS[key], _split_list(value))
        elif key in _TEXT_KEYS:
            setattr(current, _TEXT_KEYS[key], value)
        elif key == "others-text":
            if value.lower() == "yes":
                current.others_text = True
            elif value and value.lower() != "no":
                bad(n, "others-text '%s' is neither yes nor no; read as no" % value)
        else:
            current.extra[key] = value

    return pointers, problems


# ---------------------------------------------------------------- authorizations

def _parse_rule(rest: str):
    """(fields, fatal, errors) for the text after 'allow:' or 'never:'.

    `fatal` means the pointer or the pattern could not be read, so the line
    cannot be matched against anything.
    """
    out = {"pointer": "", "pattern": "", "to": None, "limit": None, "until": None, "goal": None}
    tokens = rest.split()
    if not tokens:
        return out, True, ["names no pointer"]
    out["pointer"] = tokens[0]

    # The pattern runs up to the first option; a cmd: pattern may hold spaces.
    i = 1
    while i < len(tokens) and not _OPTION.match(tokens[i]):
        i += 1
    pattern = " ".join(tokens[1:i])
    if not pattern:
        return out, True, ["has no pattern after the pointer (tool:, host: or cmd:)"]
    why = _pattern_problem(pattern)
    if why:
        return out, True, [why]
    out["pattern"] = pattern

    errors: List[str] = []
    given = set()
    for token in tokens[i:]:
        option = _OPTION.match(token)
        if not option:
            errors.append("cannot read '%s' (options are to=, limit=, until=, goal=)" % token)
            continue
        name, value = option.group(1), option.group(2)
        if name in given:
            errors.append("'%s=' is given twice" % name)
            continue
        given.add(name)
        if not value:
            errors.append("'%s=' has no value" % name)
        elif name == "until":
            day = _iso(value)
            if day is None:
                errors.append("until '%s' is not a date like 2027-02-25" % value)
            out["until"] = day
        elif name == "limit":
            try:
                number = float(value)
            except ValueError:
                number = math.nan
            if not math.isfinite(number):
                errors.append("limit '%s' is not a number" % value)
            else:
                out["limit"] = number
        else:
            out[name] = value
    return out, False, errors


def load_auths(m) -> Tuple[List[Auth], List[str]]:
    text, problem = _read(m, AUTHS)
    if text is None:
        return [], ([problem] if problem else [])

    known = {p.name for p in load_pointers(m)[0]}
    auths: List[Auth] = []
    problems: List[str] = []
    quote: List[str] = []
    quote_used = False  # a rule line already followed the current quote

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            quote, quote_used = [], False
            continue
        if line.startswith(">"):
            if quote_used:
                quote, quote_used = [], False
            quote.append(line[1:].strip())
            continue
        heading = _HEADING.match(line)
        if heading and len(heading.group(1)) == 1:
            continue  # a title line

        rule = _RULE.match(line)
        if not rule:
            problems.append("%s:%d: not a quoted sentence ('> ...'), an 'allow:' line or a 'never:' line"
                            % (AUTHS, n))
            continue
        kind = rule.group(1).lower()
        fields, fatal, errors = _parse_rule(rule.group(2))
        sentence = " ".join(part for part in quote if part)
        quote_used = True

        # An allow that cannot be fully read, or that no sentence from the owner
        # backs, is dropped: the guard then asks. A never is kept whenever it can
        # be matched at all, and an option that could not be read is left out,
        # which makes it refuse more, not less.
        dropped = fatal
        if not fatal:
            if not sentence:
                errors.append("no quoted sentence from the owner ('> ...') directly above it")
            dropped = kind == "allow" and bool(errors)
            if fields["pointer"] not in known:
                # Kept all the same: it can match nothing, and the problem says so.
                errors.append("names pointer '%s', which %s does not have" % (fields["pointer"], POINTERS))
        if errors:
            tail = " (line ignored)" if dropped else ""
            problems.append("%s:%d: %s%s" % (AUTHS, n, "; ".join(errors), tail))
        if dropped:
            continue
        auths.append(Auth(kind=kind, pointer=fields["pointer"], pattern=fields["pattern"],
                          to=fields["to"], limit=fields["limit"], until=fields["until"],
                          goal=fields["goal"], sentence=sentence))

    return auths, problems


# ---------------------------------------------------------------- goals and asks

def _markdown_files(m, folder: str) -> Tuple[List[Path], List[str]]:
    try:
        found = sorted(
            (p for p in (Path(m) / folder).iterdir()
             if p.suffix == ".md" and not p.name.startswith(".") and p.is_file()
             and p.name.lower() not in NOT_RECORDS),
            key=lambda p: p.name,
        )
    except FileNotFoundError:
        return [], []
    except OSError as e:
        return [], ["%s/: cannot be listed (%s)" % (folder, e.strerror or e)]
    return found, []


def _key_values(text: str) -> Dict[str, Tuple[str, int]]:
    """key -> (value, line number); the first line with a key wins.

    A block between two `---` lines at the very top is a header another reader
    may have asked for. Its keys count only where the lines below do not have
    them, so a `date:` written there cannot replace the file's own."""
    lines = text.splitlines()
    header_ends = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                header_ends = i + 1
                break
    out: Dict[str, Tuple[str, int]] = {}
    header: Dict[str, Tuple[str, int]] = {}
    for n, raw in enumerate(lines, 1):
        pair = _KEY_LINE.match(raw.strip())
        if not pair:
            continue
        value = pair.group(2).strip()
        if n <= header_ends:
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1].strip()
            header.setdefault(_key(pair.group(1)), (value, n))
        else:
            out.setdefault(_key(pair.group(1)), (value, n))
    for key, found in header.items():
        out.setdefault(key, found)
    return out


def _know_ok(know: str) -> bool:
    parts = know.split()
    if not parts:
        return False
    if parts[0] == "data":
        return len(parts) >= 3
    if parts[0] == "cmd":
        return len(parts) >= 2
    return know == "owner"


def _load_folder(m, folder: str, build):
    paths, problems = _markdown_files(m, folder)
    items = []
    for path in paths:
        rel = "%s/%s" % (folder, path.name)
        text, problem = _read(m, rel)
        if text is None:
            problems.append(problem or "%s: cannot be read (it went away)" % rel)
            continue
        missing: List[str] = []
        wrong: List[str] = []
        items.append(build(path.stem, _key_values(text),
                           lambda what, rel=rel: missing.append("%s: %s" % (rel, what)),
                           lambda n, what, rel=rel: wrong.append("%s:%d: %s" % (rel, n, what))))
        problems.extend(missing + wrong)
    return items, problems


def _build_goal(slug, kv, missing, wrong) -> Goal:
    goal = Goal(slug=slug)

    goal.target = kv.get("target", ("", 0))[0]
    if not goal.target:
        missing("no 'target' line")

    value, n = kv.get("deadline", ("", 0))
    if not value:
        missing("no 'deadline' line")
    else:
        goal.deadline = _iso(value)
        if goal.deadline is None:
            wrong(n, "deadline '%s' is not a date like 2027-05-25" % value)

    goal.know, n = kv.get("know", ("", 0))
    if not goal.know:
        missing("no 'know' line (data <path> <column>, cmd <command>, or owner)")
    elif not _know_ok(goal.know):
        wrong(n, "know '%s' is none of: data <path> <column>, cmd <command>, owner" % goal.know)

    goal.stop = kv.get("stop", ("", 0))[0] or None
    goal.result = kv.get("result", ("", 0))[0] or None

    value, n = kv.get("closed", ("", 0))
    if value:
        goal.closed = _iso(value)
        if goal.closed is None:
            wrong(n, "closed '%s' is not a date like 2027-05-25" % value)
    return goal


def _build_ask(slug, kv, missing, wrong) -> Ask:
    ask = Ask(slug=slug)

    ask.question = kv.get("question", ("", 0))[0]
    if not ask.question:
        missing("no 'question' line")
    ask.pick = kv.get("pick", ("", 0))[0]
    ask.answers = kv.get("answers", ("", 0))[0] or "owner"
    ask.goal = kv.get("goal", ("", 0))[0] or None

    named = _DATE_PREFIX.match(slug)
    from_name = _iso(named.group(1)) if named else None
    value, n = kv.get("date", ("", 0))
    if value:
        ask.date = _iso(value)
        if ask.date is None:
            wrong(n, "date '%s' is not a date like 2026-11-25" % value)
    if ask.date is None:
        ask.date = from_name

    value, n = kv.get("blocker", ("", 0))
    if value.lower() == "yes":
        ask.blocker = True
    elif value and value.lower() != "no":
        wrong(n, "blocker '%s' is neither yes nor no; read as no" % value)
    return ask


def load_goals(m) -> Tuple[List[Goal], List[str]]:
    return _load_folder(m, "goals", _build_goal)


def load_asks(m) -> Tuple[List[Ask], List[str]]:
    return _load_folder(m, "asks", _build_ask)
