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

NO_COVER = "This leaves the machine and no pointer covers it."
# what the call does, the owner's own line, where the text was read from
PAUSED = ("%s You allowed this ahead of time (%s). ACDD asks again because this session has read "
          "text from %s, and text written by somebody else can be written to steer the agent.")
UNREAD = ("ACDD could not read a line of this mission's lists (%s%s). Until it is fixed, nothing "
          "the lists allow applies, and a change outside this machine asks.")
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
    __slots__ = ("tool", "text", "words", "strings", "local", "amounts", "connector", "risk",
                 "reading", "input")

    def __init__(self, tool, text=None, words=None, strings=(), local=False, amounts=(), tool_input=None):
        self.tool, self.text, self.words, self.strings = tool, text, words, list(strings)
        # a connector call is read by what it risks out there (see `risk`)
        self.connector = tool.startswith("mcp__")
        self.risk = risk(tool, tool_input) if self.connector else None
        self.reading = self.connector and self.risk is None and _risk_by_name(tool, tool_input)[1]
        self.input = tool_input
        # a shell command that cannot reach a host it names (a search, a print)
        self.local = local
        # the amounts a connector call carries, for an allow line with a limit
        self.amounts = list(amounts)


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
        # a host written in a local command is text, not somewhere the command goes
        return act.text is not None and not act.local and _host_in(rest, act.text)
    return False


def _any(patterns: Iterable[str], act: _Action) -> bool:
    return any(_matches(p, act) for p in patterns or ())


def _kind(pointer, act: _Action) -> Optional[str]:
    """"ship", "say", "read", "quiet", or None when the pointer does not cover
    the action.

    A listed ship or say wins over a read-only match, so a broad read-only line
    cannot hide an action the pointer names. Read-only is a subset of what
    reaches the system: where the pointer lists a reach, a read-only pattern
    counts only for a call the reach also matches (`read-only: cmd:curl` does
    not cover curl to some other host).

    What the reach matches and no list names: a shell command is say. A
    connector call is read by what it risks: say when other people see it, it
    goes public, it moves money or it deletes; read when its name says it only
    looks; and quiet otherwise, which passes and is scanned like anything else
    that goes out.
    """
    if _any(pointer.ship, act):
        return "ship"
    if _any(pointer.say, act):
        return "say"
    reached = _any(pointer.reach, act)
    if _any(pointer.read_only, act) and (reached or not pointer.reach):
        return "read"
    if not reached:
        return None
    if act.connector and not act.risk:
        return "read" if act.reading else "quiet"
    return "say"


# ---------------------------------------------------------------- what a connector call risks

# A tool's name is read as words. The first word that says what the call does
# decides whether it only looks: `get_comments` reads, `create_view` does not.
_READ_WORDS = frozenset((
    "get", "list", "search", "read", "fetch", "query", "find", "view", "show", "describe", "lookup",
    "retrieve", "whoami", "preview", "inspect"))
_WRITE_WORDS = frozenset((
    "create", "update", "add", "set", "save", "edit", "write", "mark", "move", "upload", "insert",
    "put", "make", "rename", "copy", "duplicate", "import", "generate", "run", "execute"))
_RISK_WORDS = {word: kind for kind, words in (
    ("delete", "delete remove trash destroy drop purge erase wipe cancel revoke terminate truncate"),
    ("money", "pay payment purchase buy charge refund transfer subscription order checkout payout "
              "withdraw withdrawal donate invoice renew upgrade topup rent campaign adset budget boost"),
    ("public", "publish unpublish deploy release launch broadcast announce merge push"),
    ("people", "send reply forward post comment invite invitation share grant notify respond tweet dm "
               "sms schedule submit book reserve outbound dial"),
    # a shell behind a connector: the reader of shell commands never sees it
    ("run", "bash shell terminal powershell exec cmd"),
) for word in words.split()}
# two words that risk something only together
_RISK_PAIRS = (("create", "issue", "people"), ("create", "pull", "people"), ("add", "member", "people"),
               ("make", "public", "public"), ("go", "live", "public"), ("empty", "trash", "delete"),
               ("run", "command", "run"), ("execute", "command", "run"), ("run", "script", "run"))
# verbs that are never the name of a thing: one of these after a read word still counts
_STRONG = frozenset((
    "send", "delete", "destroy", "purge", "pay", "purchase", "buy", "publish", "deploy", "transfer",
    "refund", "cancel", "forward", "submit"))
# when a name carries words of more than one kind, the one that is hardest to undo
_RISK_ORDER = ("delete", "money", "public", "people", "run")
_RECIPIENT_KEYS = frozenset((
    "cc", "bcc", "recipient", "recipients", "torecipients", "attendee", "attendees", "invitee",
    "invitees", "guest", "guests"))
_NOTIFY_KEYS = frozenset(("notify", "sendupdates", "sendnotification", "sendnotifications"))
_PUBLIC_KEYS = frozenset(("visibility", "access", "privacy", "sharing", "audience", "status"))
_TRASH_KEYS = frozenset(("trashed", "intrash", "deleted", "permanentdelete", "deleteoriginal"))
_SQL_KEYS = frozenset(("sql", "query", "statement", "statements", "command", "commands"))
_SQL_DESTROYS = re.compile(
    r"\b(?:drop\s+(?:table|database|schema|view|index)|truncate\s+\w|delete\s+from)\b", re.IGNORECASE)
_PHONE = re.compile(r"\+?\d[\d ().-]{6,}\d")
_NAME_KEYS = ("title", "name", "subject", "summary", "page", "file", "filename", "path")
_SENTENCE = {
    "people": "Other people will see this, and it cannot be taken back.",
    "public": "This puts something where anyone may see or use it.",
    "money": "This moves money.",
    "delete": "This deletes or cancels something, and it may not come back.",
    "run": "This runs a command through a connector, where ACDD cannot read what it sends or deletes.",
    "ship": "This publishes, deploys, releases or pays.",
    "say": "This reaches other people, or changes something they use.",
}
_NO = ("", "false", "no", "none", "0")


def _key_name(key) -> str:
    return re.sub(r"[^a-z]", "", str(key).lower())


def _tool_parts(tool: str) -> Tuple[str, str]:
    """(connector, action) of a connector tool: mcp__<connector>__<action>."""
    parts = str(tool).split("__")
    if len(parts) > 2 and parts[0] == "mcp":
        return parts[1], "__".join(parts[2:])
    return "", str(tool)


def _name_words(name: str) -> List[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return [w.lower() for w in re.split(r"[^A-Za-z0-9]+", spaced) if w]


def _risk_word(word: str) -> Optional[str]:
    found = _RISK_WORDS.get(word)
    if found is None and word.endswith("s"):
        found = _RISK_WORDS.get(word[:-1])
    return found


def _risk_by_name(tool: str, tool_input=None) -> Tuple[Optional[str], bool]:
    """(risk, whether the name says the call only looks). A tool that takes
    what it does as an input (`action: delete`) is read with that word too."""
    words = _name_words(_tool_parts(tool)[1])
    if isinstance(tool_input, dict):
        for key in ("action", "operation", "op"):
            value = tool_input.get(key)
            if isinstance(value, str) and len(value) <= 40:
                words += _name_words(value)
    first = next((w for w in words if w in _READ_WORDS or w in _WRITE_WORDS or _risk_word(w)), None)
    if first in _READ_WORDS and not any(w in _STRONG for w in words):
        return None, True
    whole = set(words) | {w[:-1] for w in words if w.endswith("s")}
    found = {_risk_word(w) for w in words}
    found.update(kind for one, other, kind in _RISK_PAIRS if one in whole and other in whole)
    if "draft" in whole:
        found -= {"people", "public"}  # a draft is seen by nobody yet
    return next((kind for kind in _RISK_ORDER if kind in found), None), False


def _walk(value, key=""):
    """(the name of the nearest key, a leaf) for every leaf of a tool's input."""
    if isinstance(value, dict):
        for k, item in value.items():
            yield from _walk(item, _key_name(k))
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk(item, key)
    else:
        yield key, value


def _recipients(tool_input) -> List[str]:
    """Who a call names as getting it: what stands under a key such as `cc`
    or `attendees`, and under `to` when it is written like an address or a
    phone number (a `to` is also where a page is moved)."""
    found = []
    for key, leaf in _walk(tool_input):
        if not isinstance(leaf, str) or not leaf.strip():
            continue
        if key in _RECIPIENT_KEYS or (key == "to" and ("@" in leaf or _PHONE.fullmatch(leaf.strip()))):
            found.append(leaf.strip())
    return found


def _notifies(tool_input) -> bool:
    return any(key in _NOTIFY_KEYS and not isinstance(leaf, (dict, list)) and leaf is not None
               and str(leaf).strip().lower() not in _NO for key, leaf in _walk(tool_input))


def _goes_public(tool_input) -> bool:
    for key, leaf in _walk(tool_input):
        text = str(leaf).strip().lower()
        if "public" in key and (leaf is True or text in ("true", "yes", "public", "1")):
            return True
        if key == "private" and (leaf is False or text in ("false", "no")):
            return True
        if key in _PUBLIC_KEYS and isinstance(leaf, str) and re.fullmatch(r"public|anyone|published|live", text):
            return True
    return False


def _trashes(tool_input) -> bool:
    return any(key in _TRASH_KEYS and (leaf is True or str(leaf).strip().lower() in ("true", "yes", "1"))
               for key, leaf in _walk(tool_input))


def _sql_destroys(tool_input) -> bool:
    return any(key in _SQL_KEYS and isinstance(leaf, str) and _SQL_DESTROYS.search(leaf)
               for key, leaf in _walk(tool_input))


def reads(tool) -> bool:
    """True when a connector tool's name says the call only looks."""
    tool = str(tool or "")
    return tool.startswith("mcp__") and _risk_by_name(tool)[1]


def risk(tool, tool_input=None) -> Optional[str]:
    """What a connector call risks out there: "people" (somebody else sees
    it), "public", "money", "delete", or None.

    "run" is a shell behind a connector, which the reader of shell commands
    never sees.

    It goes by the words of the tool's own name and by a few keys of its
    input: a recipient, a mark that makes something public or sends it to the
    trash, SQL that drops or deletes. That is a reading of names, and a name
    can say nothing (a browser's `computer`, a `sync`) or the wrong thing;
    such a call has no risk here, and what is left for it is the host's own
    prompt and a pointer that lists the tool under `say` or `ship`.
    """
    tool = str(tool or "")
    if not tool.startswith("mcp__"):
        return None
    if _sql_destroys(tool_input):
        return "delete"
    by_name, looks = _risk_by_name(tool, tool_input)
    if by_name or looks:
        return by_name
    if _trashes(tool_input):
        return "delete"
    if _goes_public(tool_input):
        return "public"
    return "people" if _recipients(tool_input) or _notifies(tool_input) else None


def _one_line(text: str, most: int = 60) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "\u2026"


def _plain(act: "_Action", pointer, kind: str) -> str:
    """One sentence on what a connector call does, in words an owner who has
    never seen a pointer can weigh: the risk, the service, the action, the
    thing it names, and who gets it or how much it moves."""
    connector, action = _tool_parts(act.tool)
    service = pointer.name if pointer is not None else ""
    if pointer is None:
        service = re.sub(r"^claude_ai_", "", connector).replace("_", " ").strip() or connector
    words = _name_words(action)
    if len(words) > 1 and words[0] in (service.lower().split() or [""])[-1:]:
        words = words[1:]  # `Notes: notes create comment` says the service twice
    said = " ".join(words) or act.tool
    if service:
        said = "%s: %s" % (service, said)
    said = "%s %s" % (_SENTENCE[act.risk or kind], said)
    named = next((leaf for key, leaf in _walk(act.input)
                  if key in _NAME_KEYS and isinstance(leaf, str) and leaf.strip()), None)
    if named:
        said += ' "%s"' % _one_line(named)
    who = _recipients(act.input)
    if who:
        said += " to %s" % ", ".join(_one_line(w, 40) for w in who[:2])
        if len(who) > 2:
            said += " and %d more" % (len(who) - 2)
    if act.risk == "money":
        said += ", %g" % max(act.amounts) if act.amounts else ", the amount is not written in the call"
    return said + "."


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# Anything written like an address, whatever its letters: a name the strict
# form above does not match (a domain or a name outside ASCII, a host with no
# dot) is still somewhere a message goes.
_LOOSE_EMAIL = re.compile(r"[^\s<>,;\"']+@[^\s<>,;\"']+")
_URL = shell.URL
_URL_HOST = re.compile(r"^[a-z][a-z0-9+.-]*://(?:[^/@\s]*@)?([^/:?#\s]+)")
_SENDER_KEYS = frozenset(("from", "sender", "from_email", "from_address", "reply_to", "replyto", "reply-to"))


# What a message says, as opposed to where it goes.
_TEXT_KEYS = ("body", "text", "content", "message", "subject", "html", "note", "comment",
              "description", "caption", "summary")


def _says(key) -> bool:
    name = re.sub(r"[^a-z]", "", str(key).lower())
    return any(word in name for word in _TEXT_KEYS)


def _strings(value, out: List[str], said: bool = False) -> List[str]:
    """Every string in a tool's input that can say where it goes: a `to=` is
    about that. So not the strings under a key that names the sender, and not
    the message's own text (a string, or a list of them, under a key such as
    `body` or `subject`): an address written there is not a recipient, and
    must neither cover one nor count as one. A table under such a key is read
    by its own keys (`message: {to: ..., text: ...}`)."""
    if isinstance(value, str):
        if not said:
            out.append(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() not in _SENDER_KEYS:
                _strings(item, out, _says(key))
    elif isinstance(value, (list, tuple)):
        for item in value:
            _strings(item, out, said)
    return out


_AMOUNT_KEYS = ("amount", "total", "price", "cost", "sum", "budget", "charge", "spend", "value")
_NUMBER = re.compile(r"[^\d.,-]{0,3}\s*(-?\d[\d,]*(?:\.\d+)?)\s*[^\d.,-]{0,3}")


def _amounts(value, out: List[float], named: bool = False) -> List[float]:
    """The numbers a tool's input carries under a key that names an amount
    (`amount`, `total`, `price` and the like), at any depth. A number written
    as text counts when it is nothing but a number and a currency mark."""
    if isinstance(value, bool):
        return out
    if isinstance(value, (int, float)):
        if named:
            out.append(float(value))
    elif isinstance(value, str):
        found = _NUMBER.fullmatch(value.strip()) if named else None
        if found:
            out.append(float(found.group(1).replace(",", "")))
    elif isinstance(value, dict):
        for key, item in value.items():
            name = re.sub(r"[^a-z]", "", str(key).lower())
            _amounts(item, out, named or any(word in name for word in _AMOUNT_KEYS))
    elif isinstance(value, (list, tuple)):
        for item in value:
            _amounts(item, out, named)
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


def _refused(act: _Action, pointer, auths, ship: bool = False) -> Optional[Decision]:
    """The refusal a never line gives this action, when one does. It has no
    end: neither a date nor a closed goal turns a refusal the owner wrote into
    a pass. And it holds for a read-only call as for any other. With no
    pointer given, any never line whose pattern matches refuses: a connector
    no pointer reaches (a second account of the same service) is still
    something the owner said no to."""
    for a in auths or ():
        if a.kind != "never" or not _matches(a.pattern, act):
            continue
        if pointer is not None and a.pointer != pointer.name:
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
                        ship, pointer.name if pointer is not None else a.pointer, True)
    return None


def _read(act: _Action, pointer, auths) -> Decision:
    """A read-only call passes, unless the owner said never to it."""
    return _refused(act, pointer, auths) or Decision("pass", "", False, pointer.name, False)


def _quiet(act: _Action, pointer, auths) -> Decision:
    """A connector call that risks nothing passes with no authorization,
    unless the owner said never to it. It still carries something out, so it
    is scanned as that."""
    return _refused(act, pointer, auths) or Decision("pass", "", False, pointer.name, True)


def _limited(act: _Action, pointer, auths) -> bool:
    """True when an allow line for this action names a recipient or a limit.
    The owner then meant the action as one that needs permission, whatever
    its name says, so it is weighed against that line and not passed."""
    return any(a.kind == "allow" and a.pointer == pointer.name and (a.to or a.limit is not None)
               and _matches(a.pattern, act) for a in auths or ())


def _what(act: _Action, pointer, kind: str) -> str:
    if act.connector:
        return _plain(act, pointer, kind)
    what = " (%s)" % pointer.what if pointer.what else ""
    if kind == "ship":
        return "This ships through '%s'%s: it publishes, deploys, releases or pays." % (pointer.name, what)
    return "This goes out through '%s'%s." % (pointer.name, what)


def _authorize(act: _Action, pointer, kind: str, auths, today: Date, closed_goals,
               paused: Optional[str] = None) -> Decision:
    ship = kind == "ship"
    mine = [a for a in auths or () if a.pointer == pointer.name and _matches(a.pattern, act)]

    # A never line is applied before any allow.
    refused = _refused(act, pointer, auths, ship)
    if refused is not None:
        return refused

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
        if a.limit is not None:
            # What was spent before is not known here. What this one call says
            # it spends is, when it says so; where it does not, the owner is asked.
            if not act.amounts:
                notes.append("no amount could be read in the call to compare with limit=%g" % a.limit)
                continue
            if max(act.amounts) > a.limit:
                notes.append("%g is over limit=%g" % (max(act.amounts), a.limit))
                continue
            if len(act.amounts) > 1 and sum(act.amounts) > a.limit:
                notes.append("the amounts in this call add up to %g, over limit=%g" % (sum(act.amounts), a.limit))
                continue
        if paused:
            # the line is not applied; everything else about the call stands
            return Decision("ask", PAUSED % (_what(act, pointer, kind), a.sentence or a.pattern, paused),
                            ship, pointer.name, True)
        reason = "Authorized in facts/authorizations.md: %s" % (a.sentence or a.pattern)
        if a.limit is not None:
            reason += (" Its limit=%g was compared with this call's own amount, not with what was "
                       "spent before: the guard does not add that up." % a.limit)
        return Decision("pass", reason, ship, pointer.name, True)

    what = " (%s)" % pointer.what if pointer.what else ""
    if act.connector:
        reason = _plain(act, pointer, kind)
    elif ship:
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


_HOST_LISTS = ("reach", "read_only", "say", "ship")


def _by_host(pointer, act: _Action) -> bool:
    """True when the pointer covers the action through one of its host patterns."""
    return any(p.startswith("host:") and _matches(p, act)
               for name in _HOST_LISTS for p in getattr(pointer, name) or ())


def _stranger(text: str, pointers) -> Optional[str]:
    """The host of the first link in a command that no pointer lists."""
    listed = [p.partition(":")[2].strip() for pointer in pointers for name in _HOST_LISTS
              for p in getattr(pointer, name) or () if p.startswith("host:")]
    for m in _URL.finditer(text):
        host = _URL_HOST.match(m.group(0).lower())
        if host and not any(_host_in(pattern, host.group(1)) for pattern in listed):
            return host.group(1)
    return None


def _reached(found: Decision, pointer) -> Decision:
    if pointer.others_text:
        found.reads = pointer.name
    return found


def _decide(tool_name, tool_input, pointers, auths, today, closed_goals, cwd, mission, resolve,
            paused=None, work=None) -> Decision:
    pointers = list(pointers or ())
    closed_goals = closed_goals or ()
    # Relative paths are read from the session's folder; with neither folder
    # given they stay relative, and removals are judged as if made in the mission.
    base = os.path.normpath(str(cwd or mission)) if (cwd or mission) else ""
    m = os.path.normpath(str(mission)) if mission else (base or _NOWHERE)

    if tool_name.startswith("mcp__"):
        act = _Action(tool_name, strings=_strings(tool_input, []), amounts=_amounts(tool_input, []),
                      tool_input=tool_input)
        found = []
        for p in pointers:
            kind = _kind(p, act)
            if kind == "read":
                found.append(_reached(_read(act, p, auths), p))
            elif kind == "quiet" and not _limited(act, p, auths):
                found.append(_reached(_quiet(act, p, auths), p))
            elif kind:
                kind = "say" if kind == "quiet" else kind
                found.append(_reached(_authorize(act, p, kind, auths, today, closed_goals, paused), p))
        if found:
            return _combine(found)
        refused = _refused(act, None, auths)
        if refused is not None:
            return refused
        # No pointer names this connector. The call is read the same way: what
        # risks something asks, in the owner's words; the rest passes, and a
        # change is scanned as what goes out.
        if act.risk:
            return Decision("ask", _plain(act, None, "say"), False, None, True)
        return Decision("pass", "", False, None, not act.reading)

    if tool_name == "Bash":
        command = tool_input.get("command", "") if isinstance(tool_input, dict) else ""
        found = []
        for seg in shell.parse(str(command or "")):
            words = shell.norm(seg.words)
            act = _Action(tool_name, seg.text, words, [seg.text], local=shell.local(words))
            covered = by_host = False
            for p in pointers:
                kind = _kind(p, act) if words else None
                by_host = by_host or (kind is not None and _by_host(p, act))
                if kind == "read" and shell.changes(words):
                    kind = "say"  # read-only by its first words, not by what it sends
                if kind == "read":
                    covered = True
                    found.append(_reached(_read(act, p, auths), p))
                elif kind:
                    covered = True
                    found.append(_reached(_authorize(act, p, kind, auths, today, closed_goals, paused), p))
            stranger = _stranger(seg.text, pointers) if by_host else None
            if stranger:
                # a listed host written in what is sent does not cover where it is sent
                found.append(Decision(
                    "ask", "This command also names %s, which no pointer lists, so a pointer's host "
                    "in it does not say where it goes. Approving lets this one call through."
                    % stranger, False, None, True))
            if not covered:
                way = shell.egress(words)
                if way:
                    found.append(Decision(
                        "ask", "%s (%s) Approving lets this one call through; a pointer in "
                        "facts/pointers.md would name it." % (NO_COVER, way), False, None, True))
            if seg.blind:
                found.append(Decision("ask", BLIND, False, None, True))
            gone = shell.destroys(words, base or m, m, resolve, work)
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
           cwd=None, mission=None, resolve=None, paused: Optional[str] = None, work=None) -> Decision:
    """What the outward guard answers for one tool call.

    `problems` are the lines of the mission's lists that could not be read.
    While there are any, nothing the lists allow applies and a change outside
    the machine asks, since a list that was read wrongly could let something
    through. Local work and reads go on, a question keeps its own words, and a
    refusal stays a refusal.

    `cwd` is the session's folder and `mission` the mission's: a relative path
    is read from the first (a `cd` inside a shell command is followed), and a
    removal asks only when it takes the second, or its log/, private/, facts/
    or .env. `work` is the work folder tied to the mission, when the session
    is in one: a removal of its private/ or .env asks too, and nothing else of it.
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
                paused, work)
    problems = [str(p) for p in problems or ()]
    if not problems or d.verdict != "pass" or not d.outward:
        return d
    more = " and %d more" % (len(problems) - 1) if len(problems) > 1 else ""
    return Decision("ask", UNREAD % (problems[0], more), d.ship, d.pointer, d.outward, d.edit, d.reads)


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
