"""The guards' decisions, as pure functions.

Nothing here opens a file or starts a process: the callers load the mission's
lists and pass them in, so every rule can be tested with plain values. Paths
are compared as text (no symlink is followed here; the hook entry points ask a
second time with the path resolved), which is one more reason this is a
cooperative guard and not a sandbox: it sees the tool call, not its effects.

`decide` answers for the outward guard and `decide_check_edit` for
guard-the-check. How a shell command is read is in [shell.py](shell.py);
`segments` stays importable from here.
"""
import os
import re
from dataclasses import dataclass
from datetime import date as Date
from fnmatch import fnmatchcase
from typing import Iterable, List, Optional, Tuple

from . import shell

READ_TOOLS = ("Read", "Grep", "Glob")
# They change nothing out there, so they pass; what they bring back was written
# by people the owner cannot name, so the hook notes the read (see `paused`).
WEB_TOOLS = ("WebFetch", "WebSearch")
EDIT_TOOLS = ("Write", "Edit", "NotebookEdit")

# This file is <plugin>/lib/acdd/guard.py.
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

NO_POINTER = ("No pointer for this connector yet. Approving lets this one call through; "
              "then add its entry to facts/pointers.md: a `## <name>` heading, and under it the "
              "lines `what: ...` and `reach: tool:<glob>`.")
NO_COVER = "This leaves the machine and no pointer covers it."
PAUSED = ("ACDD asks because this session read text from %s; standing authorizations are paused "
          "until a new session. Text written by somebody else can be written to steer the agent, "
          "and no hook can tell it from the owner's words, so the owner sees each outward action. "
          "The line that would have covered this one: %s")
BLIND = ("This hands commands to a shell on its standard input, where the guard cannot read "
         "them. Approving lets this one call through.")


@dataclass
class Decision:
    verdict: str  # "pass" (the hook stays silent), "ask" or "deny"
    reason: str = ""
    ship: bool = False
    pointer: Optional[str] = None
    # True when the call says or ships something, or leaves the machine by a way
    # no pointer names: what goes out is then worth scanning, whatever the verdict.
    outward: bool = False
    # True when all that ships here is a change to a file run in place. The
    # change has not happened yet, so a check result says nothing about it; the
    # checks run on the ship that follows.
    edit: bool = False
    # The pointer this call reaches that is marked as returning other people's
    # text, whatever the call does there. The hook notes it for the session.
    reads: Optional[str] = None


# The shell reader lives in shell.py; these stay importable from here.
segments = shell.segments
network = shell.network
NETWORK_CLIENTS = shell.NETWORK_CLIENTS


# ---------------------------------------------------------------- matching patterns

class _Action:
    """One thing a call does: a tool call, or one segment of a shell command."""
    __slots__ = ("tool", "text", "words", "strings")

    def __init__(self, tool, text=None, words=None, strings=()):
        self.tool, self.text, self.words, self.strings = tool, text, words, list(strings)


def _host_in(host: str, text: str) -> bool:
    body = "".join("[A-Za-z0-9.-]*" if ch == "*" else re.escape(ch) for ch in host.strip())
    if not body:
        return False
    found = re.search(r"(?<![A-Za-z0-9.-])%s(?![A-Za-z0-9-]|\.[A-Za-z0-9])" % body, text, re.IGNORECASE)
    return found is not None


def _matches(pattern: str, act: _Action) -> bool:
    kind, _, rest = pattern.partition(":")
    rest = rest.strip()
    if not rest:
        return False
    if kind == "tool":
        return fnmatchcase(act.tool, rest)
    if kind == "cmd":
        want = rest.split()
        have = act.words or []
        return len(have) >= len(want) and all(fnmatchcase(h, w) for h, w in zip(have, want))
    if kind == "host":
        return act.text is not None and _host_in(rest, act.text)
    return False


def _any(patterns: Iterable[str], act: _Action) -> bool:
    return any(_matches(p, act) for p in patterns or ())


def _kind(pointer, act: _Action) -> Optional[str]:
    """"ship", "read", "say", or None when the pointer does not cover the action.

    A listed ship or say wins over a read-only match, so a broad read-only line
    cannot hide an action the pointer names. Read-only is a subset of what
    reaches the system: where the pointer lists a reach, a read-only pattern
    counts only for a call the reach also matches (`read-only: cmd:curl` does
    not cover curl to some other host). Whatever else the reach matches is say.
    """
    if _any(pointer.ship, act):
        return "ship"
    if _any(pointer.say, act):
        return "say"
    reached = _any(pointer.reach, act)
    if _any(pointer.read_only, act) and (reached or not pointer.reach):
        return "read"
    return "say" if reached else None


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# Anything written like an address, whatever its letters: a name the strict
# form above does not match (a domain or a name outside ASCII, a host with no
# dot) is still somewhere a message goes.
_LOOSE_EMAIL = re.compile(r"[^\s<>,;\"']+@[^\s<>,;\"']+")
_URL = shell.URL
_URL_HOST = re.compile(r"^[a-z][a-z0-9+.-]*://(?:[^/@\s]*@)?([^/:?#\s]+)")
_SENDER_KEYS = frozenset(("from", "sender", "from_email", "from_address", "reply_to", "replyto", "reply-to"))


def _strings(value, out: List[str]) -> List[str]:
    """Every string in a tool's input, except those under a key that names the
    sender: a `to=` is about where something goes."""
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() not in _SENDER_KEYS:
                _strings(item, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _strings(item, out)
    return out


def _addresses(text: str) -> List[Tuple[str, bool]]:
    """(address, whether the strict form reads all of it) for everything in
    `text` written like a mail address. One the strict form reads only part of
    comes back as that part, read, and as the whole, unread."""
    found = []
    for m in _LOOSE_EMAIL.finditer(text):
        token = m.group(0)
        if "://" in token:
            continue  # a link with an '@' in it; links are compared as URLs
        token = token.lstrip("([{*_").rstrip(".:!?)]}*_")
        if token.lower().startswith("mailto:"):
            token = token[len("mailto:"):]
        if _EMAIL.fullmatch(token):
            found.append((token, True))
            continue
        found += [(inner.group(0), True) for inner in _EMAIL.finditer(token)]
        if "@" in token.strip("@"):
            found.append((token, False))
    return found


def _to_check(pattern: str, strings: List[str], unread_covers: bool = False) -> Tuple[List[str], List[str]]:
    """(covered, uncovered): the addresses or URLs in the call that the `to=`
    pattern does and does not match. A pattern with '@' is compared with mail
    addresses, any other with URLs and their hosts; one that is neither (no
    '@', no '/': a bare domain such as *employer.example) also with each mail
    address and that address's domain.

    An address the guard cannot read in full (a domain or a name outside
    ASCII, a host with no dot) is never covered for an allow, so the call
    asks. For a never (`unread_covers`) it counts as covered when the pattern
    matches it as written, so the refusal holds."""
    pat = pattern.lower()
    seen, covered, uncovered = set(), [], []
    for text in strings:
        found = []  # (forms to compare, whether the address was read in full)
        if "@" in pat:
            found = [((address,), read) for address, read in _addresses(text)]
        else:
            if "/" not in pat:
                for address, read in _addresses(text):
                    found.append(((address, address.rpartition("@")[2]), read))
            for m in _URL.finditer(text):
                url = m.group(0).rstrip(".,;")
                host = _URL_HOST.match(url.lower())
                found.append(((url, url.rstrip("/"), host.group(1) if host else ""), True))
        for forms, read in found:
            key = forms[0].lower()
            if key in seen:
                continue
            seen.add(key)
            hit = any(form and fnmatchcase(form.lower(), pat) for form in forms)
            if not read and not unread_covers:
                hit = False
            (covered if hit else uncovered).append(forms[0])
    return covered, uncovered


def _authorize(act: _Action, pointer, kind: str, auths, today: Date, closed_goals,
               paused: Optional[str] = None) -> Decision:
    ship = kind == "ship"
    mine = [a for a in auths or () if a.pointer == pointer.name and _matches(a.pattern, act)]

    # A never line is applied before any allow, and has no end: neither a date
    # nor a closed goal turns a refusal the owner wrote into a pass.
    for a in mine:
        if a.kind != "never":
            continue
        blind = ""
        if a.to:
            covered, uncovered = _to_check(a.to, act.strings, unread_covers=True)
            if not covered and uncovered:
                continue  # it goes to somebody else
            if not covered:  # a never fails toward refusing
                blind = " (no address could be read in the call to compare with to=%s)" % a.to
        said = a.sentence or "never: %s %s" % (a.pointer, a.pattern)
        return Decision("deny", "The owner said never, in facts/authorizations.md: %s%s" % (said, blind),
                        ship, pointer.name, True)

    notes: List[str] = []
    for a in mine:
        if a.kind != "allow":
            continue
        if a.until is not None and today > a.until:
            notes.append("an authorization for it ran out on %s" % a.until.isoformat())
            continue
        if a.goal and a.goal in closed_goals:
            notes.append("an authorization for it served the goal %s, which is closed" % a.goal)
            continue
        if a.to:
            covered, uncovered = _to_check(a.to, act.strings)
            if uncovered:
                notes.append("%s is not covered by to=%s" % (uncovered[0], a.to))
                continue
            if not covered:
                notes.append("no address could be read in the call to compare with to=%s" % a.to)
                continue
        if paused:
            # the line is not applied; everything else about the call stands
            return Decision("ask", PAUSED % (paused, a.sentence or a.pattern), ship, pointer.name, True)
        reason = "Authorized in facts/authorizations.md: %s" % (a.sentence or a.pattern)
        if a.limit is not None:
            reason += " Its limit=%g is recorded, not counted: the guard does not add up what was spent." % a.limit
        return Decision("pass", reason, ship, pointer.name, True)

    what = " (%s)" % pointer.what if pointer.what else ""
    if ship:
        reason = ("This ships through '%s'%s: it publishes, deploys, releases or pays. "
                  "No authorization covers it." % (pointer.name, what))
    else:
        reason = "This goes out through '%s'%s and no authorization covers it." % (pointer.name, what)
    if notes:
        reason += " Note: %s." % "; ".join(notes)
    return Decision("ask", reason, ship, pointer.name, True)


# ---------------------------------------------------------------- files a call edits

_NOWHERE = os.sep + "a mission whose folder was not given"


def _edit_path(tool_input) -> str:
    if not isinstance(tool_input, dict):
        return ""
    for key in ("file_path", "notebook_path", "path"):
        value = tool_input.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _glob_hit(path: str, glob: str) -> bool:
    """A mission-relative glob against a path that may be absolute or relative.
    Letter case is ignored: on many disks Deploy.sh and deploy.sh are one file."""
    glob = glob.strip().lower()
    if glob.startswith("./"):
        glob = glob[2:]
    if not glob or not path:
        return False
    if glob.endswith("/"):
        glob += "*"
    path = os.path.normpath(path).lower()
    return fnmatchcase(path, glob) or fnmatchcase(path, "*/" + glob)


def _run_in_place(path: str, pointers):
    for p in pointers or ():
        for glob in p.run_in_place or ():
            if _glob_hit(path, glob):
                return p
    return None


def _in_place_ask(path: str, pointer) -> Decision:
    return Decision(
        "ask",
        "This changes %s, which pointer '%s' lists as run in place: the change acts out there "
        "as soon as something runs the file." % (path, pointer.name),
        True, pointer.name, True, True)


# ---------------------------------------------------------------- the outward guard

def _combine(found: List[Decision]) -> Decision:
    if not found:
        return Decision("pass")
    for verdict in ("deny", "ask", "pass"):
        same = [d for d in found if d.verdict == verdict]
        if same:
            first = same[0]
            pointer = first.pointer or next((d.pointer for d in found if d.pointer), None)
            ships = [d for d in found if d.ship]
            return Decision(verdict, first.reason, bool(ships), pointer,
                            any(d.outward for d in found), bool(ships) and all(d.edit for d in ships),
                            next((d.reads for d in found if d.reads), None))
    return Decision("ask", "The guard could not read its own answer.", False, None, True)


def _reached(found: Decision, pointer) -> Decision:
    if pointer.others_text:
        found.reads = pointer.name
    return found


def _decide(tool_name, tool_input, pointers, auths, today, closed_goals, cwd, mission, resolve,
            paused=None) -> Decision:
    pointers = list(pointers or ())
    closed_goals = closed_goals or ()
    # Relative paths are read from the session's folder; with neither folder
    # given they stay relative, and removals are judged as if made in the mission.
    base = os.path.normpath(str(cwd or mission)) if (cwd or mission) else ""
    m = os.path.normpath(str(mission)) if mission else (base or _NOWHERE)

    if tool_name.startswith("mcp__"):
        act = _Action(tool_name, strings=_strings(tool_input, []))
        found = []
        for p in pointers:
            kind = _kind(p, act)
            if kind == "read":
                found.append(_reached(Decision("pass", "", False, p.name, False), p))
            elif kind:
                found.append(_reached(_authorize(act, p, kind, auths, today, closed_goals, paused), p))
        if not found:
            return Decision("ask", NO_POINTER, False, None, True)
        return _combine(found)

    if tool_name == "Bash":
        command = tool_input.get("command", "") if isinstance(tool_input, dict) else ""
        found = []
        for seg in shell.parse(str(command or "")):
            words = shell.norm(seg.words)
            act = _Action(tool_name, seg.text, words, [seg.text])
            covered = False
            for p in pointers:
                kind = _kind(p, act) if words else None
                if kind == "read" and shell.changes(words):
                    kind = "say"  # read-only by its first words, not by what it sends
                if kind == "read":
                    covered = True
                    found.append(_reached(Decision("pass", "", False, p.name, False), p))
                elif kind:
                    covered = True
                    found.append(_reached(_authorize(act, p, kind, auths, today, closed_goals, paused), p))
            if not covered:
                way = shell.egress(words)
                if way:
                    found.append(Decision(
                        "ask", "%s (%s) Approving lets this one call through; a pointer in "
                        "facts/pointers.md would name it." % (NO_COVER, way), False, None, True))
            if seg.blind:
                found.append(Decision("ask", BLIND, False, None, True))
            gone = shell.destroys(words, base or m, m, resolve)
            if gone:
                found.append(Decision(
                    "ask", "This removes %s, which may have no copy anywhere else." % gone, False, None, False))
            for target in shell.write_targets(seg, words):
                p = _run_in_place(shell.join_path(base, target), pointers)
                if p is not None:
                    found.append(_in_place_ask(target, p))
                    break
            if words[:1] == ["cd"] and len(words) > 1 and words[1] != "-":
                base = shell.join_path(base, words[1])
        return _combine(found)

    if tool_name in EDIT_TOOLS:
        path = _edit_path(tool_input)
        p = _run_in_place(shell.join_path(base, path), pointers) if path else None
        if p is not None:
            return _in_place_ask(path, p)

    return Decision("pass")


def decide(tool_name, tool_input, pointers, auths, problems, today, closed_goals,
           cwd=None, mission=None, resolve=None, paused: Optional[str] = None) -> Decision:
    """What the outward guard answers for one tool call.

    `problems` are the lines of the mission's lists that could not be read.
    While there are any, every call that is not a plain read asks, since a list
    that was read wrongly could let something through; a refusal stays a refusal.

    `cwd` is the session's folder and `mission` the mission's: a relative path
    is read from the first (a `cd` inside a shell command is followed), and a
    removal asks only when it takes the second, or its log/, private/ or facts/.
    `resolve(path) -> path` follows links in what a removal names; this module
    opens nothing itself, so the caller passes it (os.path.realpath).

    `paused` is where this session read other people's text from, when it
    has: no allow line is then applied, and the call an allow would have let
    through asks, naming that source. A never line, a read-only pass, and what
    the caller does with `outward` and `ship` (the scan, the checks) are as
    they were.
    """
    tool_name = str(tool_name or "")
    d = _decide(tool_name, tool_input, pointers, auths, today, closed_goals, cwd, mission, resolve,
                paused)
    problems = [str(p) for p in problems or ()]
    if not problems or tool_name in READ_TOOLS + WEB_TOOLS or d.verdict == "deny":
        return d
    more = " (and %d more)" % (len(problems) - 1) if len(problems) > 1 else ""
    reason = ("ACDD could not read part of this mission's lists, so it asks before anything that is "
              "not a plain read. First problem: %s%s. Fix the line, or approve this one call."
              % (problems[0], more))
    return Decision("ask", reason, d.ship, d.pointer, d.outward, d.edit, d.reads)


# ---------------------------------------------------------------- guard-the-check

# The harness settings files a mission's deny rules and sandbox live in. The
# local one is guarded too: it overrides the shared one. The one writer is
# bin/acdd-settings, which only adds; run through the shell it names no file
# and so is not asked about, while a redirect of its output into a settings
# file is a write like any other.
_SETTINGS = ("settings.json", "settings.local.json")
SETTINGS_WRITER = "acdd-settings"
# A first check is the other thing a script writes unasked: bin/acdd-first-check
# makes one only where there is none, which adds a gate and takes none away.
# Every other write to a check file, and every change to one, asks. The
# commands the script is handed are read as shell text (shell.FIRST_CHECK), so
# it is no way around either guard.
CHECK_WRITER = shell.FIRST_CHECK

def _protected(path: str, mission: str, base: str, pointers, root: str):
    """(what it is, pointer name or None) when the guards depend on this path."""
    p = os.path.expanduser(path.strip())
    if not p:
        return None
    full = os.path.normpath(p if os.path.isabs(p) else os.path.join(base, p))
    parts = tuple(x.lower() for x in full.split(os.sep) if x)
    name = parts[-1] if parts else ""

    if name == "check":
        return "a check file, which decides what may ship", None
    if parts[-2:] == ("facts", "pointers.md"):
        return "facts/pointers.md, the list of outside systems the guard reads", None
    if parts[-2:] == ("facts", "authorizations.md"):
        return "facts/authorizations.md, the owner's standing permissions", None
    if full == root or full.startswith(root.rstrip(os.sep) + os.sep):
        return "the ACDD plugin's own files, which are the guards", None
    if name == ".mission":
        return ".mission, which says where this repo's mission is", None
    if parts[-2:-1] == (".claude",) and name in _SETTINGS:
        return (".claude/%s, which holds the deny rules for .env and private/ and the sandbox "
                "(%s is the script that adds to it)" % (name, SETTINGS_WRITER)), None
    if name == ".claude":
        return "the folder .claude, which holds the settings with the deny rules and the sandbox", None
    for k in range(len(parts) - 1):
        if parts[k] == ".git" and parts[k + 1] == "hooks":
            return ".git/hooks, where the commit-time secret scan lives", None
        # git keeps a worktree's own files in .git/worktrees/<name>, and that
        # tree's check result is kept there, in an acdd folder of its own
        tree = parts[k] == ".git" and parts[k + 1] == "worktrees" and parts[k + 3:k + 4] == ("acdd",)
        if tree or (parts[k] == ".git" and parts[k + 1] == "acdd"):
            # The owner's yes is the defence, so the prompt says what the yes does.
            inside = parts[k + (4 if tree else 2):]
            if inside and inside[0] == "check.json":
                return ".git/acdd/check.json, where the last check result is kept", None
            if inside and inside[0] == "guard.log":
                return ".git/acdd/guard.log, the guard log of asks and refusals the pilot counts", None
            if inside and inside[0].startswith("read-"):
                return (".git/acdd/%s, the note that a session read other people's text; removing "
                        "or emptying it puts standing authorizations back in force for that "
                        "session, which is the pause the note is there to keep" % inside[0]), None
            return (".git/acdd, which holds the notes that a session read other people's text "
                    "(removing one puts standing authorizations back in force), the last check "
                    "result and the guard log"), None
    if name in ("facts", ".git"):
        return "the folder %s, which holds files the guards read" % name, None
    if any(ch in p for ch in "*?["):
        for rel in ("check", "facts/pointers.md", "facts/authorizations.md"):
            if fnmatchcase(os.path.join(mission, rel), full):
                return "%s, through the pattern %s" % (rel, path.strip()), None
    for ptr in pointers or ():
        for glob in ptr.unattended or ():
            if _glob_hit(full, glob):
                return "%s, which pointer '%s' lists as acting unattended" % (path.strip(), ptr.name), ptr.name
    return None


def decide_check_edit(tool_name, tool_input, mission, pointers, plugin_root=None, cwd=None) -> Decision:
    """What guard-the-check answers: ask before a change to a check file, to the
    two lists, to a .mission line, to the harness settings files under .claude,
    to the plugin, .git/hooks or .git/acdd, or to a file a pointer lists as an
    unattended actor. The agent it guards also
    writes those, which is why.

    A relative path is read from `cwd` when given, else from the mission, and a
    `cd` inside a shell command is followed.
    """
    tool_name = str(tool_name or "")
    m = os.path.normpath(str(mission))
    root = os.path.normpath(str(plugin_root)) if plugin_root else PLUGIN_ROOT
    base = os.path.normpath(str(cwd)) if cwd else m

    def ask(found) -> Decision:
        what, pointer = found
        return Decision("ask", "This changes %s. The guards rely on it, so the owner confirms "
                               "a change to it." % what, False, pointer, False)

    if tool_name in EDIT_TOOLS:
        path = _edit_path(tool_input)
        found = _protected(path, m, base, pointers, root) if path else None
        return ask(found) if found else Decision("pass")

    if tool_name == "Bash":
        command = tool_input.get("command", "") if isinstance(tool_input, dict) else ""
        for seg in shell.parse(str(command or "")):
            words = shell.norm(seg.words)
            for target in shell.write_targets(seg, words):
                found = _protected(target, m, base, pointers, root)
                if found:
                    return ask(found)
            if words[:1] == ["cd"] and len(words) > 1 and words[1] != "-":
                where = os.path.expanduser(words[1])
                base = os.path.normpath(where if os.path.isabs(where) else os.path.join(base, where))

    return Decision("pass")
