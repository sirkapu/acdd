"""Result references: a public number tied to the row it came from.

A reference is a markdown link whose text is the number and whose target names
a data file, a row and a column:

    [15.6](log/body.csv#date=2027-05-20&col=bodyfat_pct)

`check_file` reads every reference in one file and reports each one that does
not resolve or does not match its row. It checks arithmetic and provenance
only; whether the claim is fair is for a person to judge.
"""
import csv
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
from urllib.parse import unquote

REFERENCE = re.compile(
    r"\[([^\]]+)\]\(([^)#\s]+\.csv)#([A-Za-z_]+)=([^&)]+)&col=([A-Za-z_]+)\)")

# Any link that points into a data file. One that is not a whole reference is
# reported: left alone, a slip in the target would turn a checked number into
# an unchecked one without anyone seeing it.
_LINK = re.compile(r"\[[^\]]*\]\([^)#\s]*\.csv#[^)]*\)", re.IGNORECASE)
_LOOSE = re.compile(r"[^\s()\[\]<>\"']*\.csv#[^\s)\]>\"']*", re.IGNORECASE)

# One number: digits, optional thousands groups, optional decimals. A digit
# that is part of a word (the 2 in m2) is not a number.
_NUMBER = re.compile(
    r"(?<![\w.,])[-+]?(?:\d{1,3}(?:[,   ]\d{3})+|\d+)(?:\.\d+)?(?![\w]|[.,]\d)")
_MARKS = re.compile(r"[*_~`]")
_SEPARATORS = re.compile(r"[,   ]")

MAX_LINE = 400

PathLike = Union[str, Path]
Table = Tuple[Optional[List[str]], List[List[str]], str]  # header, rows, problem


def number(text: str) -> Optional[Decimal]:
    """The one number in `text`, with %, units, thousands separators and
    markdown emphasis left out. None when there is no number or more than one."""
    text = _MARKS.sub("", text).replace("−", "-")
    found = _NUMBER.findall(text)
    if len(found) != 1:
        return None
    try:
        return Decimal(_SEPARATORS.sub("", found[0]))
    except InvalidOperation:
        return None


def _flat(text) -> str:
    return " ".join(str(text).split())


def _line(name: str, lineno: Optional[int], text: str) -> str:
    head = "%s:%d: " % (name, lineno) if lineno else "%s: " % name
    out = _flat(head + text)
    return out if len(out) <= MAX_LINE else out[:MAX_LINE - 3] + "..."


def _inside(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:
        return False


def _table(rel: str, root: str) -> Table:
    """The header and rows of the data file `rel` under `root`, or a problem."""
    if os.path.isabs(rel) or os.path.isabs(os.path.expanduser(rel)):
        return None, [], "%s is outside %s; a reference names rows inside the mission" % (rel, root)
    full = os.path.realpath(os.path.join(root, rel))
    if not _inside(full, root):
        return None, [], "%s is outside %s; a reference names rows inside the mission" % (rel, root)
    if not os.path.isfile(full):
        return None, [], "%s is not there (looked in %s)" % (rel, root)
    try:
        with open(full, "r", encoding="utf-8-sig", newline="") as f:
            rows = [[cell.strip() for cell in row] for row in csv.reader(f)]
    except (OSError, UnicodeError, csv.Error) as e:
        return None, [], "%s cannot be read (%s)" % (rel, e)
    rows = [row for row in rows if any(row)]
    if not rows:
        return None, [], "%s is empty" % rel
    return rows[0], rows[1:], ""


def _check(match, root: str, tables: Dict[str, Table]) -> str:
    """The problem with one reference, or ''."""
    text, rel, keycol, key, col = match.groups()
    rel, key = unquote(rel), unquote(key).strip()
    if rel not in tables:
        tables[rel] = _table(rel, root)
    header, rows, problem = tables[rel]
    if problem:
        return problem
    for name in (keycol, col):
        if name not in header:
            return "no column %s in %s" % (name, rel)
    k, c = header.index(keycol), header.index(col)
    hits = [row for row in rows if len(row) > k and row[k] == key]
    where = "%s=%s in %s" % (keycol, key, rel)
    if not hits:
        return "no row with %s" % where
    cells = [row[c] if len(row) > c else "" for row in hits]
    values = [number(cell) for cell in cells]
    for cell, value in zip(cells, values):
        if value is None:
            return "the row %s has %s %r, which is not a number" % (where, col, cell)
    if any(value != values[0] for value in values):
        return "%d rows with %s and they differ in %s (%s); correct the row in place" % (
            len(hits), where, col, ", ".join(cells))
    said = number(text)
    if said is None:
        return "the text %r is not one number" % text
    if said != values[0]:
        return ("the text says %s, the row %s has %s %s; a rounded number is a mismatch, "
                "write the row's value" % (_flat(text), where, col, cells[0]))
    return ""


def check_file(path: PathLike, root: PathLike, name: Optional[str] = None) -> List[str]:
    """Problems with the result references in the file `path`, one line each.

    Data files are looked up under `root` (the mission). `name` is how the
    file is called in the problem lines; by default the path as given.
    """
    name = str(path) if name is None else name
    root = os.path.realpath(str(root))
    try:
        with open(str(path), "r", encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except (OSError, UnicodeError) as e:
        return [_line(name, None, "cannot be read (%s)" % e)]
    problems = []  # type: List[str]
    tables = {}  # type: Dict[str, Table]
    for lineno, line in enumerate(lines, 1):
        if ".csv#" not in line.lower():
            continue
        spans = []
        for link in _LINK.finditer(line):
            spans.append(link.span())
            ref = REFERENCE.fullmatch(link.group(0))
            if ref is None:
                problem = ("cannot be read as a result reference; the form is "
                           "[number](path.csv#key_column=key&col=column)")
            else:
                problem = _check(ref, root, tables)
            if problem:
                problems.append(_line(name, lineno, "%s: %s" % (link.group(0), problem)))
        for loose in _LOOSE.finditer(line):
            if any(a <= loose.start() and loose.end() <= b for a, b in spans):
                continue
            problems.append(_line(name, lineno, (
                "%s: points into a data file but is not written as a link "
                "[number](path.csv#key_column=key&col=column), so it cannot be checked"
                % loose.group(0))))
    return problems
