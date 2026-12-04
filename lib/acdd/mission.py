"""Find the mission a working directory belongs to.

A mission is a folder containing facts/pointers.md, or a work folder holding a
.mission file with the path of one: the top of a work repo, or one folder of a
bigger repository. A git worktree of either belongs to the same mission:
.mission is kept out of git, so the worktree does not have it, and its `.git`
file says where the main repo is. A folder of the worktree stands for the
same folder of the main checkout, which is where the file is looked for.

Nothing here starts a process: both are found by walking up from the working
directory, so a git that is missing or slow cannot make a mission look like no
mission and switch the guards off.
"""
import os
from pathlib import Path
from typing import Iterator, Optional, Tuple

MARKER = os.path.join("facts", "pointers.md")
LINK = ".mission"


class MissionError(Exception):
    """A .mission file is there but the mission it names cannot be read, or a
    `.git` file holds no line git could have written. The folder is, or may
    be, inside a mission all the same, so the caller must not carry on as if
    there were none; the message is for the person."""


def is_mission(path) -> bool:
    return os.path.isfile(os.path.join(str(path), MARKER))


def _start(cwd) -> Path:
    try:
        return Path(cwd).resolve()
    except (OSError, RuntimeError):
        return Path(os.path.abspath(str(cwd)))


def _up(start: Path) -> Iterator[Path]:
    yield start
    yield from start.parents


def _link(start: Path) -> Optional[Tuple[Path, Path]]:
    """(folder holding .mission, the mission it names) for the nearest .mission
    file at or above `start`; None when there is none or it holds no line.
    Raises MissionError when it names something that is not a mission."""
    for folder in _up(start):
        link = folder / LINK
        if not link.is_file():
            continue
        try:
            text = link.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            raise MissionError("%s is there but cannot be read (%s), so the mission it names "
                               "was not found" % (link, getattr(e, "strerror", None) or type(e).__name__))
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            target = Path(os.path.expanduser(line))
            if not target.is_absolute():
                target = folder / target
            if not is_mission(target):
                raise MissionError(
                    "%s names the mission folder %s, which has no facts/pointers.md (gone, renamed "
                    "or not mounted?)" % (link, target))
            try:
                return folder, target.resolve()
            except (OSError, RuntimeError):
                return folder, target
        return None
    return None


def _main(folder: Path) -> Optional[Path]:
    """The main repo's folder when `folder` is the top of a git worktree, else
    None. Read from the `.git` file git leaves there: its `gitdir:` line names
    the worktree's own folder inside the main repo's git folder, and the
    `commondir` file in that names the git folder the two share.

    None as well for a `.git` file that is no worktree's (a submodule, a repo
    whose git folder is kept elsewhere) and for a worktree of a bare repo,
    which has no main folder. Raises MissionError when the line cannot be read.

    A line that names a folder that is gone (the main repo was moved or is
    not mounted, a submodule's module folder was removed) is no evidence of a
    mission: the plugin runs in every project and is silent outside missions,
    so that is None too, unless the line still spells out a main repo that is
    there (`<main>/.git/worktrees/<name>`), which is then returned. A mission
    at or above the folder is found by the caller's walk up all the same."""
    dot = folder / ".git"
    if not dot.is_file():
        return None
    try:
        lines = [line.strip() for line in dot.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise MissionError("%s is there but cannot be read (%s), so the repo this folder is a "
                           "worktree of, and its mission, were not found"
                           % (dot, getattr(e, "strerror", None) or type(e).__name__))
    named = lines[0][len("gitdir:"):].strip() if lines and lines[0].startswith("gitdir:") else ""
    if not named or "\0" in named:
        raise MissionError("%s has no `gitdir:` line naming a folder, so the repo this folder is a "
                           "worktree of, and its mission, were not found" % dot)
    own = Path(os.path.normpath(named if os.path.isabs(named) else str(folder / named)))
    if not own.is_dir():
        shared = own.parent.parent
        if own.parent.name == "worktrees" and shared.name == ".git" and shared.is_dir():
            return shared.parent
        return None
    try:
        shared = (own / "commondir").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        shared = ""
    except (OSError, UnicodeDecodeError) as e:
        raise MissionError("%s cannot be read (%s), so the repo this folder is a worktree of, and "
                           "its mission, were not found"
                           % (own / "commondir", getattr(e, "strerror", None) or type(e).__name__))
    if shared:
        common = Path(os.path.normpath(shared if os.path.isabs(shared) else str(own / shared)))
    elif own.parent.name == "worktrees":
        common = own.parent.parent
    else:
        return None
    if common.name != ".git":
        return None
    try:
        return common.parent.resolve()
    except (OSError, RuntimeError):
        return common.parent


def _resolve(start: Path, follow: bool = True) -> Tuple[Optional[Path], Optional[Path]]:
    """(the mission, the work folder tied to it) for `start`. The second is
    None inside the mission itself, and the folder holding .mission in a
    linked work folder. In a git worktree of either it is the folder of the
    tree that stands where that one stands in the main checkout: the top of
    the tree, or the folder below it when .mission sits below the top."""
    for folder in _up(start):
        main = _main(folder) if follow else None
        if main is not None:
            # What git does not track is in the main checkout, so the look is
            # from the same place there, not from its top: .mission may sit
            # in one folder of a bigger repository.
            found, tied = _resolve(main / start.relative_to(folder), False)
            if found is not None:
                return found, folder / _below(tied if tied is not None else found, main)
        if is_mission(folder):
            return folder, None
    found = _link(start)
    return (found[1], found[0]) if found else (None, None)


def _below(folder: Path, top: Path) -> Path:
    """`folder` as a path from `top`; nothing when it is `top` or not under it."""
    try:
        return folder.relative_to(top)
    except ValueError:
        return Path()


def find(cwd) -> Optional[Path]:
    """The mission for `cwd`, or None.

    Walks up from `cwd` looking for facts/pointers.md. Where it meets the top
    of a git worktree on the way, the mission is the one the same folder of
    the main checkout is in, or is tied to. Failing both, walks up for a
    .mission file and returns the folder it names. A .mission file whose
    folder is not a mission, and a `.git` file with no line git could have
    written, raise MissionError: the two guards then block the call, and the
    session-start hook says so. A `.git` file whose line names a folder that
    is gone is walked past.
    """
    return _resolve(_start(cwd))[0]


def link(cwd) -> Optional[Path]:
    """The folder that ties `cwd` to its mission: the work folder where the
    .mission file is, or in a git worktree the folder that stands where that
    one stands in the main checkout (the top of the tree, when .mission is at
    the top). Its `check` and `desks/` are the ones that count. None when
    `cwd` is inside the mission itself, or in no mission."""
    return _resolve(_start(cwd))[1]


def main_folder(cwd) -> Optional[Path]:
    """When `cwd` is in a git worktree, the folder of the main checkout that
    stands where the work folder of `cwd` stands in the tree: its top, or the
    folder below it that holds .mission. What git does not track (.env,
    private/, .mission) is there and not in the worktree. None outside a
    worktree."""
    start = _start(cwd)
    for folder in _up(start):
        if (folder / ".git").exists():
            main = _main(folder)
            if main is None:
                return None
            tied = _resolve(start)[1]
            return main / _below(tied, folder) if tied is not None else main
    return None
