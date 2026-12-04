"""The harness settings a mission needs: deny rules for `.env` and `private/`,
and the sandbox with the pointers' hosts when the owner said yes.

Key names and rule syntax are from the Claude Code documentation (settings,
permissions, sandboxing); the quotes and page addresses are at the top of
tests/unit/test_settings.py. Everything here is pure: bin/acdd-settings does
the reading and writing.
"""
import copy
import re
from typing import Iterable, List

SHARED = ".claude/settings.json"        # everyone working in the folder
LOCAL = ".claude/settings.local.json"   # one person, this project only

# The two forms the permissions page gives for a file and for a folder.
DENY = ("Read(./.env)", "Read(./private/**)")

# What the sandbox page documents for an allowed domain: a host name or an
# address, an optional leading "*.", an optional port.
_HOST = re.compile(r"^(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*(:\d{1,5})?$")


class SettingsError(Exception):
    """The settings cannot be merged without overwriting something the owner
    wrote. The message is for the person."""


def _reach_hosts(pointers) -> List[str]:
    out = []
    for p in pointers or ():
        for pattern in getattr(p, "reach", None) or ():
            kind, colon, rest = str(pattern).partition(":")
            rest = rest.strip().lower()
            if colon and kind.strip() == "host" and rest:
                out.append(rest)
    return sorted(set(out))


def hosts(pointers) -> List[str]:
    """The hosts from every pointer's `host:` reach patterns, sorted, each
    once, in a form the sandbox page documents."""
    return [h for h in _reach_hosts(pointers) if _HOST.match(h)]


def left_out(pointers) -> List[str]:
    """`host:` reach patterns `hosts` does not return, because the sandbox
    page documents no such form (a `*` anywhere but in a leading `*.`, a
    path). The guard still matches them; the sandbox will ask about them."""
    return [h for h in _reach_hosts(pointers) if not _HOST.match(h)]


_DRIVE = re.compile(r"^([A-Za-z]):[\\/]")


def deny_for(folder) -> List[str]:
    """Deny rules naming `.env` and `private/` in another folder by its full
    path: `//` is the form for a path from the filesystem root. A Windows
    path is written the way the harness matches it there, `C:\\Users\\ana` as
    `//c/Users/ana`: the permissions page says paths are put in that form
    before a rule is matched."""
    path = str(folder)
    drive = _DRIVE.match(path)
    if drive:
        path = "/%s/%s" % (drive.group(1).lower(), path[drive.end():].replace("\\", "/"))
    base = "/" + path.rstrip("/")
    return ["Read(%s/.env)" % base, "Read(%s/private/**)" % base]


def _child(parent: dict, key: str, kind, where: str):
    """parent[key], created empty when missing; SettingsError when it is there
    and is not a `kind`."""
    if key not in parent:
        parent[key] = kind()
    value = parent[key]
    if not isinstance(value, kind):
        raise SettingsError("%s is there and is not %s, so nothing was added to it"
                            % (where, "a list" if kind is list else "an object"))
    return value


def _add(target: list, items: Iterable[str]) -> None:
    for item in items:
        if item not in target:
            target.append(item)


def merge(existing, hosts: Iterable[str], sandbox: bool, extra_deny: Iterable[str] = (),
          allow_write: Iterable[str] = (), relative: bool = True) -> dict:
    """`existing` with the deny rules added and, when `sandbox`, the sandbox
    turned on with `hosts` among its allowed domains and `allow_write` among
    the folders its commands may write (a mission folder that is not the
    folder the session starts in).

    `relative` false leaves out the two rules written with `./`: they follow
    the folder a session starts in, so in a file that sessions of other
    folders read as well they would reach paths that are not the mission's.
    The paths that are go in `extra_deny`, by full path.

    Keys already set are kept, lists are added to and nothing is removed. The
    one value replaced is `sandbox.enabled`, and only when `sandbox` is true:
    that is the owner's yes. Without it a sandbox block is left as it is.
    """
    if not isinstance(existing, dict):
        raise SettingsError("the settings are not a JSON object, so nothing was added")
    out = copy.deepcopy(existing)
    permissions = _child(out, "permissions", dict, "permissions")
    _add(_child(permissions, "deny", list, "permissions.deny"),
         (list(DENY) if relative else []) + list(extra_deny))
    if sandbox:
        box = _child(out, "sandbox", dict, "sandbox")
        box["enabled"] = True
        network = _child(box, "network", dict, "sandbox.network")
        _add(_child(network, "allowedDomains", list, "sandbox.network.allowedDomains"), hosts)
        allow_write = list(allow_write)
        if allow_write:
            filesystem = _child(box, "filesystem", dict, "sandbox.filesystem")
            _add(_child(filesystem, "allowWrite", list, "sandbox.filesystem.allowWrite"), allow_write)
    return out
