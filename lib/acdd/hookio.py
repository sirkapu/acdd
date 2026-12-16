"""What the two guard hooks share: reading the hook's input, writing the
answer, telling an unattended run from one with a person at it, opening an
ask when nobody can answer a prompt, the note that a session has read
other people's text, and the log of asks and refusals the pilot counts.

Nothing here decides anything. A hook that cannot read its input raises, and
the entry point turns that into exit code 2, which blocks the call.
"""
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

VERDICTS = ("pass", "ask", "deny")
UNATTENDED_MODES = ("dontAsk", "bypassPermissions")
UNATTENDED = "Unattended run: an ask was opened instead."
HIDDEN = "(not shown: it holds something that looks like a secret)"

_MAX_QUESTION = 600
_MAX_CALL = 240
_MAX_WHY = 300
PATH_KEYS = ("file_path", "notebook_path", "path")
NO_SESSION = "unknown"
NOTES = "acdd"  # inside the git folder, beside the last check result
_MAX_SOURCE = 80
LOG = "guard.log"  # beside the notes
LOGGED = ("ask", "deny")
KINDS = ("shell", "connector", "edit")
_MAX_POINTER = 80


def read() -> dict:
    """The hook's input. Raises ValueError when it is not a JSON object.

    The harness writes it as UTF-8 on every system, so the bytes are read as
    that: on Windows Python would otherwise read them in the machine's own
    code page, which turns an accent into two other letters (a secret is then
    not found) and has no letter at all for some bytes (the guard then fails)."""
    raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8-sig")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("the hook input is not a JSON object")
    return payload


def utf8_out() -> None:
    """Print in UTF-8 whatever the machine's code page is. On Windows a script
    whose output is captured would otherwise print in that code page, and stop
    with an error at the first letter it has no byte for (a goal written in
    Japanese, a file name with an emoji)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass


def cwd(payload: dict) -> str:
    """The session's folder: from the input when it names one that exists."""
    where = payload.get("cwd")
    if isinstance(where, str) and os.path.isdir(where):
        return where
    return os.getcwd()


def call(payload: dict):
    """(tool name, tool input). Raises ValueError when the input has neither
    in a shape a guard can read, so that the call is blocked, not waved on."""
    name = payload.get("tool_name")
    if not isinstance(name, str) or not name:
        raise ValueError("the hook input has no tool_name")
    tool_input = payload.get("tool_input")
    if tool_input is None:
        tool_input = {}
    if not isinstance(tool_input, dict):
        raise ValueError("tool_input is not a JSON object")
    return name, tool_input


def decision(verdict: str, reason: str) -> str:
    """The text a PreToolUse hook prints: nothing for a pass."""
    if verdict not in VERDICTS:
        raise ValueError("unknown verdict %r" % (verdict,))
    if verdict == "pass":
        return ""
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": verdict,
        "permissionDecisionReason": str(reason or ""),
    }})


def emit(verdict: str, reason: str = "") -> None:
    out = decision(verdict, reason)
    if out:
        print(out)


def resolved(tool_input: dict, cwd: str) -> dict:
    """The same edit with its path followed through any link, so that a link
    to a guarded file is seen as that file."""
    out = dict(tool_input)
    for key in PATH_KEYS:
        value = out.get(key)
        if isinstance(value, str) and value.strip():
            path = os.path.expanduser(value.strip())
            out[key] = os.path.realpath(path if os.path.isabs(path) else os.path.join(cwd, path))
    return out


def unattended(payload: dict) -> bool:
    """True when nobody is there to answer a prompt."""
    if os.environ.get("ACDD_UNATTENDED") == "1":
        return True
    return payload.get("permission_mode") in UNATTENDED_MODES


# ---------------------------------------------------------------- what a session has read

def session(payload: dict) -> str:
    """The session's id from the hook input, or "unknown" when it has none."""
    value = payload.get("session_id") if isinstance(payload, dict) else None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return NO_SESSION


def _git_folder(m) -> Optional[Path]:
    """The git folder of the repo `m` is in, found by walking up: a `.git`
    folder, or where a `.git` file is found the folder it names (for a
    worktree, the main repo's git folder that one shares). No git process
    is started; this runs on every call the outward guard sees."""
    here = Path(os.path.abspath(str(m)))
    for folder in [here] + list(here.parents):
        dot = folder / ".git"
        if dot.is_dir():
            return dot
        if dot.is_file():
            first = dot.read_text(encoding="utf-8", errors="replace").strip().splitlines()[:1]
            if not first or not first[0].startswith("gitdir:"):
                raise OSError("%s is not a line git wrote" % dot)
            named = first[0][len("gitdir:"):].strip()
            own = Path(named) if os.path.isabs(named) else folder / named
            if not own.is_dir():
                # nothing is made where a repo used to be
                raise OSError("%s names a git folder that is not there" % dot)
            # A worktree's own folder names the repo's shared one in its
            # `commondir` file. The note goes there: one for the repo and all
            # its worktrees, at .git/acdd where guard-the-check asks before an edit.
            common = own / "commondir"
            if common.is_file():
                shared = common.read_text(encoding="utf-8", errors="replace").strip()
                if shared:
                    return Path(os.path.normpath(shared if os.path.isabs(shared) else str(own / shared)))
            return own
    return None


def _note(m, session_id) -> Optional[Path]:
    """One file per session. The id comes from outside, so only letters,
    digits, '-' and '_' of it reach the file name."""
    folder = _git_folder(m)
    if folder is None:
        return None
    name = session_id.strip() if isinstance(session_id, str) else ""
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-")[:100] or NO_SESSION
    return folder / NOTES / ("read-%s.txt" % name)


def mark_read(m, session_id, source: str) -> None:
    """Note that this session read text written by people the owner cannot
    name, and from where. The first source stays. Raises OSError when the note
    cannot be kept (no git folder, one that cannot be written, a `.git` file
    naming a folder that is gone): the caller then asks before the read,
    since the pause would not hold after it."""
    note = _note(m, session_id)
    if note is None:
        raise OSError("%s is in no git repo, and the note is kept in the git folder" % m)
    if note.is_file() and note.stat().st_size:
        return
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(_one(source, _MAX_SOURCE) + "\n", encoding="utf-8")


def read_from(m, session_id) -> Optional[str]:
    """Where this session read other people's text from, or None when it has
    not. A note that is there and cannot be read still pauses: it is only
    written after such a read."""
    try:
        note = _note(m, session_id)
        if note is None or not note.exists():
            return None
        source = _one(note.read_text(encoding="utf-8"), _MAX_SOURCE)
    except (OSError, UnicodeDecodeError):
        return "a source the note of it does not name"
    return source or "a source the note of it does not name"


# ---------------------------------------------------------------- the log the pilot counts

def kind(tool_name, edit_tools=()) -> str:
    """What sort of call this is, for the log: a shell command, an edit to a
    file, or a call to a tool that reaches outside (a connector, the web)."""
    if tool_name == "Bash":
        return "shell"
    return "edit" if tool_name in edit_tools else "connector"


def log_path(m) -> Optional[Path]:
    """Where the mission's guard log is, or None when it is in no git repo."""
    try:
        folder = _git_folder(m)
    except (OSError, ValueError):
        return None
    return None if folder is None else folder / NOTES / LOG


def log(m, guard_name, verdict, tool_kind, pointer=None, today=None) -> bool:
    """Add one line for an ask or a refusal: the date, the guard, the verdict,
    the kind of call, the pointer or `-`, with a tab between. Neither the
    command nor the reason is written, so no secret can land here.

    True when the line was written. It never raises: the verdict was reached
    before this is called, and a log that cannot be written must not change it."""
    try:
        if verdict not in LOGGED:
            return False
        path = log_path(m)
        if path is None:
            return False
        if today is None:
            from datetime import date
            today = date.today()
        name = _one(pointer, _MAX_POINTER) if isinstance(pointer, str) and pointer.strip() else "-"
        fields = [today.isoformat(), _one(guard_name, 20), verdict,
                  tool_kind if tool_kind in KINDS else "connector", name]
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(path), "a", encoding="utf-8") as handle:
            handle.write("\t".join(fields) + "\n")
        return True
    except Exception:
        return False


def log_counts(m) -> Optional[dict]:
    """The guard log counted, or None when there is none to read:
    `counts[(kind, verdict)]`, `guards[name]`, `lines` read, `unread` lines
    that are not in the form above, the `first` and `last` date, the `path`."""
    path = log_path(m)
    if path is None or not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    out = {"path": path, "lines": 0, "unread": 0, "first": None, "last": None,
           "counts": {}, "guards": {}}
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.split("\t")
        if (len(fields) != 5 or fields[2] not in LOGGED or fields[3] not in KINDS
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields[0])):
            out["unread"] += 1
            continue
        out["lines"] += 1
        out["first"] = min(out["first"] or fields[0], fields[0])
        out["last"] = max(out["last"] or fields[0], fields[0])
        key = (fields[3], fields[2])
        out["counts"][key] = out["counts"].get(key, 0) + 1
        out["guards"][fields[1]] = out["guards"].get(fields[1], 0) + 1
    return out


# ---------------------------------------------------------------- the ask an unattended run leaves

def _one(text, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _whole(tool_name: str, tool_input: dict) -> str:
    """The call in words, not yet cut to length."""
    if tool_name == "Bash":
        return "the shell command `%s`" % tool_input.get("command", "")
    for key in ("file_path", "notebook_path"):
        if isinstance(tool_input.get(key), str):
            return "%s on %s" % (tool_name, tool_input[key])
    return "a call to %s" % tool_name


def describe(tool_name: str, tool_input: dict) -> str:
    """The call in a few words, for the owner who reads the ask later."""
    return _one(_whole(tool_name, tool_input), _MAX_CALL)


def open_ask(m, name, tool_name, tool_input, reason, today, looks_secret=None, standing=True) -> Path:
    """Write asks/<today>-guard-<name>.md with `blocker: yes`, or add this call
    to the one already opened today under that name. Returns the file.

    `standing` is whether the guard that opens it reads facts/authorizations.md.
    The outward guard does, so its ask offers a standing line as an answer.
    guard-the-check reads none: a line written on that answer would change
    nothing, so its ask does not offer one and says where the yes is given.

    `looks_secret(text) -> bool` is asked before anything is written: an ask is
    a tracked file, so it never carries what the scan would stop. It is asked
    about the whole text, before that is cut to length: a secret that the cut
    would split is no longer recognised, and its first part would be written.
    """
    found = looks_secret or (lambda text: False)

    def hide(text) -> bool:
        text = str(text)
        return bool(found(text) or found(" ".join(text.split())))

    whole = _whole(tool_name, tool_input)
    what = "a call to %s %s" % (tool_name, HIDDEN) if hide(whole) else _one(whole, _MAX_CALL)
    why = HIDDEN if hide(reason) else _one(reason, _MAX_WHY)

    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", str(name or "")).strip("-") or "outward"
    folder = Path(m) / "asks"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("%s-guard-%s.md" % (today.isoformat(), slug))

    if target.exists():
        line = "- also refused: %s. %s" % (what, why)
        text = target.read_text(encoding="utf-8", errors="replace")
        if what not in text:
            with open(str(target), "a", encoding="utf-8") as handle:
                handle.write(("" if text.endswith("\n") else "\n") + line + "\n")
        return target

    question = _one("May the agent make %s? The guard stopped it: %s" % (what, why), _MAX_QUESTION)
    target.write_text("\n".join([
        "question: " + question,
        "options: yes for this one call, %sno" % (
            "a standing line in facts/authorizations.md, " if standing else ""),
        "pick: no until you answer",
        "if-silent: the call stays refused and work that does not need it carries on",
        "answers: owner",
        "date: " + today.isoformat(),
        "blocker: yes",
        "",
        "Opened by the guard in an unattended run, where nobody could answer a prompt."
        + ("" if standing else " This guard takes no standing permission, so a yes is given at its "
                               "prompt, in a session that can show one."),
        "",
    ]), encoding="utf-8")
    return target
