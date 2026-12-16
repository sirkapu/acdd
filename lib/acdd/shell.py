"""How the guards read a shell command.

A lexer, the split into simple commands, the unwrapping of words that only
run another command, the short built-in list of ways out of the machine, and
the paths a command writes or removes. Nothing here opens a file, starts a
process or decides anything: guard.py and shipping.py ask, and decide.

This is deliberately not a shell interpreter. It lives apart from the
decisions because the pilot measures it against the harness's sandbox, and it
is the part that may be removed afterwards.
"""
import os
import re
import shlex
from fnmatch import fnmatchcase
from typing import List, Optional, Tuple

URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s'\"<>)]+")

# ---------------------------------------------------------------- the lexer and the segments

_WORD_END = " \t\r\n;|&()<>"
_MAX_DEPTH = 3
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=")
_C_FLAG = re.compile(r"^-[A-Za-z]*c[A-Za-z]*$")
FD = re.compile(r"^(&?\d+|-)$")
_KEYWORDS = frozenset(("{", "}", "!", "if", "then", "else", "elif", "fi", "do", "done", "while", "until"))
_SHELLS = frozenset(("bash", "sh", "zsh", "dash", "ksh"))
# bin/acdd-first-check runs each of its arguments as a shell command, so what it
# is handed is read like the text after `sh -c`: a write or a way out is asked
# about there as it would be typed by itself.
FIRST_CHECK = "acdd-first-check"
# Words that only run the command after them, with their options that take a value.
_WRAPPERS = {
    "sudo": frozenset(("-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U")),
    "env": frozenset(("-u", "-C", "-S")),
    "time": frozenset(),
    "nohup": frozenset(),
    "exec": frozenset(("-a",)),
    "command": frozenset(),
    "builtin": frozenset(),
    "nice": frozenset(("-n",)),
    "timeout": frozenset(("-s", "-k")),
    "xargs": frozenset(("-I", "-n", "-P", "-L", "-d", "-s", "-E")),
    "caffeinate": frozenset(("-t", "-w")),
}
# Commands whose own `--` only ends their options: what follows is paths or text.
_DASH_ENDS_OPTIONS = frozenset((
    "git", "rm", "mv", "cp", "ln", "ls", "cat", "cd", "mkdir", "touch", "chmod", "chown",
    "grep", "rg", "sed", "diff", "head", "tail", "wc", "echo", "printf"))
_FIND_RUNS = frozenset(("-exec", "-execdir", "-ok", "-okdir"))
_ECHO_FLAG = re.compile(r"^-[neE]+$")


class _Tok:
    __slots__ = ("kind", "text", "start", "end")

    def __init__(self, kind, text, start, end):
        self.kind, self.text, self.start, self.end = kind, text, start, end


class Seg:
    """One simple command: its text, its words with quotes removed, the files
    it redirects output into and the files it takes as standard input. `blind`
    marks a shell that takes its commands from standard input when those could
    not be read. `env` holds the (name, value) of each VAR=value written
    before the command: the words leave them out, and some of them (GIT_DIR)
    change what the command acts on."""
    __slots__ = ("text", "words", "outs", "blind", "ins", "env")

    def __init__(self, text, words, outs, blind=False, ins=(), env=()):
        self.text, self.words, self.outs, self.blind = text, words, outs, blind
        self.ins = list(ins)
        self.env = list(env)


def close_paren(s: str, i: int) -> int:
    """Index of the ')' that closes a '$(' whose inside starts at i, or len(s).
    The inside is read as shell, so a quote or a here-document in it (a commit
    message, say) cannot hide where it ends."""
    return _lex(s, i, True)[2]


def _word(s: str, i: int, subs: List[str]) -> Tuple[str, int]:
    """Read one word from i. Returns it with quotes removed and where it ends.
    Commands found inside $(...) or backticks are added to `subs`."""
    out, n = [], len(s)
    while i < n:
        c = s[i]
        if c in _WORD_END:
            break
        if c == "\\":
            if i + 1 < n and s[i + 1] != "\n":
                out.append(s[i + 1])
            i += 2
        elif c == "'":
            j = s.find("'", i + 1)
            j = n if j < 0 else j
            out.append(s[i + 1:j])
            i = j + 1
        elif c == "$" and s[i + 1:i + 2] == "'":
            # $'...': a backslash escapes the next character, a quote included
            i += 2
            while i < n and s[i] != "'":
                if s[i] == "\\" and i + 1 < n:
                    out.append(s[i + 1] if s[i + 1] in "'\"\\" else s[i:i + 2])
                    i += 2
                else:
                    out.append(s[i])
                    i += 1
            i += 1
        elif c == '"':
            i += 1
            while i < n and s[i] != '"':
                d = s[i]
                if d == "\\" and i + 1 < n:
                    nxt = s[i + 1]
                    if nxt in '$`"\\':
                        out.append(nxt)
                    elif nxt != "\n":
                        out.append(d + nxt)
                    i += 2
                elif d == "$" and s[i + 1:i + 2] == "(":
                    j = close_paren(s, i + 2)
                    subs.append(s[i + 2:j])
                    out.append(s[i:j + 1])
                    i = j + 1
                elif d == "`":
                    j = s.find("`", i + 1)
                    j = n if j < 0 else j
                    subs.append(s[i + 1:j])
                    out.append(s[i:j + 1])
                    i = j + 1
                else:
                    out.append(d)
                    i += 1
            i += 1
        elif c == "`":
            j = s.find("`", i + 1)
            j = n if j < 0 else j
            subs.append(s[i + 1:j])
            out.append(s[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out), min(i, n)


def _read_heredocs(s: str, i: int, pending) -> int:
    """i is just after a newline; read the body of each here-document into its
    token and return where the last one ends."""
    n = len(s)
    for delim, strip_tabs, tok in pending:
        body = []
        while i < n:
            j = s.find("\n", i)
            j = n if j < 0 else j
            line = s[i:j]
            i = min(j + 1, n)
            if (line.lstrip("\t") if strip_tabs else line).rstrip("\r") == delim:
                break
            body.append(line)
        tok.text = "\n".join(body)
    return i


def _lex(s: str, i: int = 0, closing: bool = False):
    """(tokens, commands found inside substitutions, where reading stopped).
    With `closing`, reading stops at the ')' that closes the text from i."""
    toks: List[_Tok] = []
    subs: List[str] = []
    pending = []
    depth, n = 0, len(s)
    while i < n:
        c = s[i]
        two = s[i:i + 2]
        if c == "\\" and two == "\\\n":
            i += 2
        elif c in " \t\r":
            i += 1
        elif c == "\n":
            toks.append(_Tok("sep", c, i, i + 1))
            i += 1
            if pending:
                i = _read_heredocs(s, i, pending)
                pending = []
        elif c == "#":
            j = s.find("\n", i)
            i = n if j < 0 else j
        elif two in ("&&", "||", ";;", "|&"):
            toks.append(_Tok("sep", two, i, i + 2))
            i += 2
        elif c in ";|()":
            if c == "(":
                depth += 1
            elif c == ")":
                if closing and depth == 0:
                    return toks, subs, i
                depth = max(0, depth - 1)
            toks.append(_Tok("sep", c, i, i + 1))
            i += 1
        elif c == "&":
            if two == "&>":
                end = i + 3 if s[i:i + 3] == "&>>" else i + 2
                toks.append(_Tok("out", s[i:end], i, end))
                i = end
            else:
                toks.append(_Tok("sep", c, i, i + 1))
                i += 1
        elif c == "<":
            if s[i:i + 3] == "<<<":
                toks.append(_Tok("in", "<<<", i, i + 3))
                i += 3
            elif two == "<<":
                at = i
                i += 2
                strip_tabs = s[i:i + 1] == "-"
                if strip_tabs:
                    i += 1
                while i < n and s[i] in " \t":
                    i += 1
                delim, i = _word(s, i, [])
                if delim:
                    # the token stays with its command; its text is the body, read later
                    toks.append(_Tok("here", "", at, i))
                    pending.append((delim, strip_tabs, toks[-1]))
            elif two == "<(":
                i += 1  # the '(' then separates what runs inside
            else:
                end = i + 2 if two == "<&" else i + 1
                toks.append(_Tok("in", s[i:end], i, end))
                i = end
        elif c == ">":
            if two == ">(":
                i += 1
            else:
                end = i + 2 if two in (">>", ">|", ">&") else i + 1
                toks.append(_Tok("out", s[i:end], i, end))
                i = end
        else:
            text, j = _word(s, i, subs)
            if j == i:  # nothing could be read here; never loop in place
                j = i + 1
            elif not (text.isdigit() and text == s[i:j] and s[j:j + 1] in ("<", ">")):
                toks.append(_Tok("word", text, i, j))  # "2" in "2>file" is not a word
            i = j
    return toks, subs, n


def _strip_leading(command: str, words: List[_Tok]) -> Tuple[List[_Tok], List[Tuple[str, str]]]:
    """(the words from the command's own name on, the assignments before it)."""
    env: List[Tuple[str, str]] = []
    k = 0
    while k < len(words):
        w = words[k]
        if w.text == "function":
            k += 2  # the keyword and the name it defines
            continue
        if _ASSIGN.match(command[w.start:w.end]):
            name, _, value = w.text.partition("=")
            env.append((name.rstrip("+").partition("[")[0], value))
            k += 1
            continue
        if w.text in _KEYWORDS:
            k += 1
            continue
        name = os.path.basename(w.text)
        if name not in _WRAPPERS:
            break
        takes = _WRAPPERS[name]
        k += 1
        while k < len(words) and len(words[k].text) > 1 and words[k].text.startswith("-"):
            flag = words[k].text
            k += 1
            if flag == "--":
                break
            if flag in takes:
                k += 1
        if name == "timeout":
            k += 1  # the duration
    return words[k:], env


def _inner_script(texts: List[str]) -> Optional[str]:
    """The command text a shell or eval would run, when the words say so."""
    name = os.path.basename(texts[0])
    if name == "eval":
        return " ".join(texts[1:]) if len(texts) > 1 else None
    if name == FIRST_CHECK:
        return "\n".join(texts[1:]) if len(texts) > 1 else None
    if name not in _SHELLS:
        return None
    k = 1
    while k < len(texts):
        t = texts[k]
        if t == "-c" or _C_FLAG.match(t):
            return texts[k + 1] if k + 1 < len(texts) else None
        if t in ("-o", "+o", "-O", "+O"):
            k += 2
        elif t.startswith(("-", "+")):
            k += 1
        else:
            return None  # a script file
    return None


def _reads_stdin(texts: List[str]) -> bool:
    """True for a shell given neither `-c` nor a script file: its commands
    come from standard input."""
    if os.path.basename(texts[0]) not in _SHELLS:
        return False
    k = 1
    while k < len(texts):
        t = texts[k]
        if t == "--":
            return k + 1 >= len(texts)
        if t.startswith("-") and not t.startswith("--") and "s" in t[1:]:
            return True  # -s: what follows are arguments, not a script file
        if t == "-c" or _C_FLAG.match(t):
            return False
        if t in ("-o", "+o", "-O", "+O"):
            k += 2
        elif t.startswith(("-", "+")):
            k += 1
        else:
            return False
    return True


def _requote(words: List[str]) -> str:
    return " ".join(shlex.quote(w) for w in words)


def _fed(seg: Seg) -> List[str]:
    """The texts an echo or printf writes, each of which a shell after the pipe
    would read as commands; empty when the segment is something else."""
    if not seg.words:
        return []
    name = os.path.basename(seg.words[0])
    args = list(seg.words[1:])
    if name == "echo":
        while args and _ECHO_FLAG.match(args[0]):
            args.pop(0)
        return [" ".join(args)] if args else []
    if name == "printf":
        return [a.replace("\\n", "\n") for a in args]
    return []


def _under(env, segs: List[Seg]) -> List[Seg]:
    """The commands a command runs start with what was assigned before it."""
    if env:
        for seg in segs:
            seg.env = list(env) + seg.env
    return segs


def _chunk(command: str, chunk: List[_Tok], depth: int) -> List[Seg]:
    words: List[_Tok] = []
    outs: List[str] = []
    ins: List[str] = []    # files given as standard input
    stdin: List[str] = []  # here-document bodies and here-strings
    k = 0
    while k < len(chunk):
        t = chunk[k]
        if t.kind == "word":
            words.append(t)
            k += 1
        elif t.kind == "here":
            stdin.append(t.text)
            k += 1
        elif k + 1 < len(chunk) and chunk[k + 1].kind == "word":
            if t.kind == "out":
                outs.append(chunk[k + 1].text)
            elif t.text == "<<<":
                stdin.append(chunk[k + 1].text)
            elif t.text == "<":
                ins.append(chunk[k + 1].text)
            k += 2
        else:
            k += 1
    words, env = _strip_leading(command, words)
    if not words and not outs and not ins:
        return []
    start = words[0].start if words else chunk[0].start
    shown = [t for t in chunk if t.kind != "here"]
    text = command[start:shown[-1].end].strip()
    texts = [w.text for w in words]
    seg = Seg(text, texts, outs, ins=ins, env=env)
    if not texts or depth >= _MAX_DEPTH:
        return [seg]

    script = _inner_script(texts)
    if script is not None:
        inner = _under(env, parse(script, depth + 1))
        if inner:
            if outs or ins:
                inner.append(Seg(text, [], outs, ins=ins))
            return inner
        return [seg]

    if _reads_stdin(texts):
        if not stdin:
            seg.blind = True  # a pipe may still say what it is fed; see parse
            return [seg]
        inner = []
        for body in stdin:
            inner.extend(_under(env, parse(body, depth + 1)))
        if outs or ins:
            inner.append(Seg(text, [], outs, ins=ins))
        return inner or [seg]

    # A command that runs the words it is given: those words are read as well.
    name = os.path.basename(texts[0])
    more: List[Seg] = []
    if name == "find":
        k = 1
        while k < len(texts):
            if texts[k] in _FIND_RUNS:
                end = k + 1
                while end < len(texts) and texts[end] not in (";", "+"):
                    end += 1
                if end > k + 1:
                    more.extend(parse(_requote(texts[k + 1:end]), depth + 1))
                k = end
            k += 1
    elif "--" in texts[1:] and name not in _DASH_ENDS_OPTIONS:
        after = texts[texts.index("--", 1) + 1:]
        if after:
            more.extend(parse(_requote(after), depth + 1))
    return [seg] + _under(env, more)


def parse(command: str, depth: int = 0) -> List[Seg]:
    toks, subs, _ = _lex(command)
    segs: List[Seg] = []
    chunk: List[_Tok] = []
    piped = False  # the chunk being read takes the output of the one before
    before: List[Seg] = []
    for t in toks + [_Tok("sep", "", len(command), len(command))]:
        if t.kind == "sep":
            if chunk:
                got = _chunk(command, chunk, depth)
                if piped and len(got) == 1 and got[0].blind and len(before) == 1 and depth < _MAX_DEPTH:
                    fed = _fed(before[0])
                    if fed:  # echo "..." | sh: the echoed text is the script
                        outs, env = got[0].outs, got[0].env
                        got = _under(env, [seg for text in fed for seg in parse(text, depth + 1)])
                        if outs:
                            got.append(Seg("", [], outs))
                segs.extend(got)
                before, chunk = got, []
                piped = t.text in ("|", "|&")
            elif t.text != "\n":
                piped = False
        else:
            chunk.append(t)
    if depth < _MAX_DEPTH:
        for sub in subs:
            segs.extend(parse(sub, depth + 1))
    return segs


def segments(command: str) -> List[str]:
    """The simple commands inside a shell command, in the order they are read.

    Split on &&, ||, ;, |, & and newlines outside quotes; leading VAR=value
    assignments and words such as sudo, env and time are removed (parse keeps
    the assignments beside each command, in its `env`); the text given
    to `bash -c` / `sh -c` / eval is read in its place; commands inside $(...)
    and backticks come last. The body of a here-document is read as commands
    only when it is handed to a shell (`bash <<EOF`); so is a here-string, the
    text an echo pipes into a shell, the command after find's -exec, and the
    words after `--` of a command that runs another (`op run -- curl ...`).
    """
    return [seg.text for seg in parse(str(command or ""))]


_GIT_VALUE_FLAGS = frozenset(("-C", "-c", "--git-dir", "--work-tree", "--namespace"))


def norm(words: List[str]) -> List[str]:
    """Words ready to compare: the command without its folder, and git without
    the options that come before its subcommand (git -C x push is git push)."""
    if not words:
        return []
    out = [os.path.basename(words[0]) or words[0]] + list(words[1:])
    if out[0] == "git":
        k = 1
        while k < len(out) and out[k].startswith("-"):
            k += 2 if out[k] in _GIT_VALUE_FLAGS else 1
        out = ["git"] + out[k:]
    return out


# ---------------------------------------------------------------- built-in ways out

_METHODS = frozenset(("POST", "PUT", "PATCH", "DELETE"))
_CURL_VALUE_FLAGS = "oHAebuxmwKEcrCUQPyYz"
_HTTPIE_ITEM = re.compile(r"^[A-Za-z0-9_.\-\[\]]+(:=|=(?!=)|@)")


def _sends(words: List[str]) -> bool:
    """curl, wget or httpie with a body or a method that changes something."""
    cmd, args = words[0], words[1:]
    for k, a in enumerate(args):
        nxt = args[k + 1] if k + 1 < len(args) else ""
        if a.startswith("--"):
            name, eq, value = a[2:].partition("=")
            if name.startswith(("data", "form", "post-", "body-")) or name in ("json", "upload-file"):
                return True
            if name in ("request", "method") and (value if eq else nxt).upper() in _METHODS:
                return True
        elif cmd == "curl" and a.startswith("-") and len(a) > 1:
            cluster = a[1:]
            for pos, ch in enumerate(cluster):
                if ch in "dFT":
                    return True
                if ch == "X":
                    if (cluster[pos + 1:] or nxt).upper() in _METHODS:
                        return True
                    break
                if ch in _CURL_VALUE_FLAGS:
                    break  # the rest of the cluster is this option's value
    if cmd in ("http", "https"):
        plain = [a for a in args if not a.startswith("-")]
        if plain and plain[0].upper() in _METHODS:
            return True
        if plain and plain[0].upper() in ("GET", "HEAD", "OPTIONS"):
            plain = plain[1:]
        return any(_HTTPIE_ITEM.match(a) for a in plain[1:])
    return False


_GH_FIELD_FLAGS = frozenset(("-f", "-F", "--field", "--raw-field"))


def _gh_api_sends(words: List[str]) -> bool:
    """`gh api` with a method that changes something, a request body, or
    fields with no method named (gh then sends them as a POST)."""
    method, fields, body = "", False, False
    args = words[2:]
    for k, a in enumerate(args):
        nxt = args[k + 1] if k + 1 < len(args) else ""
        name, eq, value = a.partition("=")
        if name in ("--method", "-X"):
            method = (value if eq else nxt).upper()
        elif a.startswith("-X") and not a.startswith("--") and len(a) > 2:
            method = a[2:].lstrip("=").upper()
        elif name == "--input":
            body = True
        elif name in _GH_FIELD_FLAGS or (a[:2] in ("-f", "-F") and not a.startswith("--") and len(a) > 2):
            fields = True
    if body or method in _METHODS:
        return True
    return fields and not method


def changes(words: List[str]) -> bool:
    """True when words a pointer lists as read-only carry a body or a changing
    method all the same: a `cmd:` line is a prefix, and `cmd:gh api` or
    `cmd:curl -s https://host/*` says nothing about what follows it."""
    if not words:
        return False
    if words[0] in _HTTP_CLIENTS:
        return _sends(words)
    return words[:2] == ["gh", "api"] and _gh_api_sends(words)


_HTTP_CLIENTS = frozenset(("curl", "wget", "http", "https"))
_RAW_CLIENTS = frozenset(("nc", "ncat", "telnet", "ftp"))
# Commands that can carry text to another machine whatever their arguments say.
NETWORK_CLIENTS = _HTTP_CLIENTS | _RAW_CLIENTS


def network(command: str) -> bool:
    """True when a shell command starts a network client in any of its
    segments or holds a URL: its text can then leave by a plain request, which
    is not an outward call (a GET changes nothing) and still carries whatever
    is written into it."""
    command = str(command or "")
    if URL.search(command):
        return True
    return any(seg.words and norm(seg.words)[0] in NETWORK_CLIENTS for seg in parse(command))


_LOCAL = frozenset((
    "grep", "egrep", "fgrep", "rg", "ag", "cat", "head", "tail", "less", "more", "wc", "sed", "awk",
    "sort", "uniq", "cut", "tr", "echo", "printf", "ls", "find", "diff", "cmp", "test", "[", "file",
    "stat", "basename", "dirname", "jq", "tee", "touch", "mkdir", "cp", "mv", "rm", "chmod", "cd",
    "pwd", "true", "false", "export", "which",
))
_GIT_FAR = frozenset(("push", "fetch", "pull", "clone", "ls-remote", "remote", "submodule", "archive"))


def local(words: List[str]) -> bool:
    """True for a command that works on files of this machine and cannot
    reach a host it names: a search, a print, a copy, and git outside the
    subcommands that talk to a remote. A host written in such a command is
    text, not a destination. Any other program might reach it, so it is not
    local here."""
    if not words:
        return False
    if words[0] == "git":
        return words[1:2] != [] and words[1] not in _GIT_FAR
    return words[0] in _LOCAL


def egress(words: List[str]) -> Optional[str]:
    """The name of a built-in way out of the machine that the words start with."""
    if not words:
        return None
    cmd = words[0]
    if cmd == "git":
        return "git push" if words[1:2] == ["push"] else None
    if cmd in ("gh", "ssh", "scp", "sftp", "mail", "mailx", "sendmail") or cmd in _RAW_CLIENTS:
        return cmd
    if cmd == "rsync":
        far = any(a in ("-e", "--rsh") or a.startswith("--rsh=") or (not a.startswith("-") and ":" in a)
                  for a in words[1:])
        return "rsync to another machine" if far else None
    if cmd in _HTTP_CLIENTS and _sends(words):
        return "%s with a body or a changing method" % cmd
    return None


# ---------------------------------------------------------------- what a removal takes

_ZONES = ("log", "private", "facts")
_SHELL_FOLDERS = (("${PWD}", None), ("$PWD", None), ("${HOME}", "~"), ("$HOME", "~"))


def join_path(base: str, path: str) -> str:
    """`path` as a shell in `base` would read it; stays relative with no base."""
    p = os.path.expanduser(path)
    if os.path.isabs(p) or not base:
        return os.path.normpath(p)
    return os.path.normpath(os.path.join(base, p))


_ENV = ".env"


def _inside(path: str, m: str) -> Optional[str]:
    """"all" when `path` is the mission folder `m` or holds it; "log", "private"
    or "facts" when it is that folder of the mission or inside it; ".env" when
    it is the mission's env file."""
    if path == m or m.startswith(path.rstrip(os.sep) + os.sep):
        return "all"
    if path == os.path.join(m, _ENV):
        return _ENV
    for zone in _ZONES:
        folder = os.path.join(m, zone)
        if path == folder or path.startswith(folder + os.sep):
            return zone
    return None


def _zone(arg: str, base: str, mission: str, resolve=None) -> Optional[str]:
    """What of the mission a removal of `arg` from the folder `base` would
    take: "all" for the mission folder or one that holds it, which of its
    log/, private/, facts/, or ".env". None for anything else, whatever its name.
    `resolve` follows links in a path, when the caller can."""
    resolve = resolve or (lambda path: path)
    if not arg:
        return None
    for name, to in _SHELL_FOLDERS:
        if arg == name or arg.startswith(name + os.sep):
            arg = (to or base or ".") + arg[len(name):]
            break
    path = join_path(base, arg)
    m = mission.lower()
    parts = path.split(os.sep)
    wild = next((k for k, part in enumerate(parts) if any(ch in part for ch in "*?[")), None)
    if wild is None:
        return _inside(str(resolve(path)).lower(), m)
    # a pattern: judged by the folder it is applied in and its first wild part
    folder = str(resolve(os.sep.join(parts[:wild]) or os.sep)).lower()
    parts = [part.lower() for part in parts]
    held = _inside(folder, m)
    if held in _ZONES:
        return held
    if folder == m:
        hit = [zone for zone in _ZONES if fnmatchcase(zone, parts[wild])]
        if not hit and fnmatchcase(_ENV, parts[wild]):
            return _ENV
        return "all" if len(hit) == len(_ZONES) else (hit[0] if hit else None)
    if held == "all":
        below = m[len(folder.rstrip(os.sep)) + 1:].split(os.sep)[0]
        return "all" if fnmatchcase(below, parts[wild]) else None
    return None


_NO_COPY = ("private", _ENV)  # kept out of git, so nothing else holds them


def _taken(zone: str, whole: str = "the mission folder") -> str:
    return whole if zone == "all" else (zone if zone == _ENV else zone + "/")


def destroys(words: List[str], base: str, mission: str, resolve=None, work=None) -> Optional[str]:
    """What a removal would take with it, when that has no copy: the mission
    folder or its log/, private/, facts/ (a file of private/, or .env, counts
    on its own, since git keeps neither). `work` is the work folder tied to
    the mission: there only its private/ and its .env count, and the folder
    whole, because a build folder or a log there is ordinary cleanup."""
    if not words:
        return None
    cmd, args = words[0], words[1:]
    if cmd == "rm":
        recursive = any(a == "--recursive" or (a.startswith("-") and not a.startswith("--") and
                                               ("r" in a or "R" in a)) for a in args)
        for a in args:
            if a.startswith("-"):
                continue
            zone = _zone(a, base, mission, resolve)
            if zone in _NO_COPY or (recursive and zone):
                return _taken(zone)
            zone = _zone(a, base, os.path.normpath(str(work)), resolve) if work else None
            if zone in _NO_COPY or (recursive and zone == "all"):
                return _taken(zone, "the work folder")
        return None
    if cmd == "git" and args[:1] == ["clean"]:
        flags = [a for a in args[1:] if a.startswith("-") and a != "--"]
        short = "".join(a[1:] for a in flags if not a.startswith("--"))
        if "n" in short or "--dry-run" in flags:
            return None
        if not ("f" in short or "--force" in flags) or not ("x" in short or "X" in short):
            return None
        paths = [a for a in args[1:] if not a.startswith("-")]
        if not paths:
            return "untracked folders such as private/"
        for a in paths:
            zone = _zone(a, base, mission, resolve)
            if zone:
                return "the mission folder" if zone == "all" else zone + "/"
    return None


# ---------------------------------------------------------------- files a command writes

_WRITERS = frozenset(("tee", "mv", "cp", "rm", "chmod", "chown", "ln", "truncate", "install", "touch"))
_GIT_WRITERS = frozenset(("checkout", "restore", "rm", "mv", "apply"))


def _in_place(arg: str) -> bool:
    if arg.startswith("--"):
        return arg.startswith("--in-place")
    return arg.startswith("-") and "i" in arg[1:]


_COPIERS = frozenset(("cp", "install", "ln"))


def _copied(args: List[str], plain: List[str]) -> Tuple[List[str], List[str]]:
    """(sources, places written) of a cp, install, ln or mv: the destination
    is the last plain argument or the value of -t, and since it may be a
    folder, so is each source's name inside it."""
    dest, sources = None, list(plain)
    for k, a in enumerate(args):
        if a in ("-t", "--target-directory") and k + 1 < len(args):
            dest = args[k + 1]
        elif a.startswith("--target-directory="):
            dest = a.partition("=")[2]
        elif a.startswith("-t") and not a.startswith("--") and len(a) > 2:
            dest = a[2:]
    if dest is not None:
        sources = [a for a in plain if a != dest]
    elif len(plain) > 1:
        dest, sources = plain[-1], plain[:-1]
    else:
        return [], list(plain)  # one name only: it is what gets written
    written = [dest]
    for source in sources:
        name = os.path.basename(source.rstrip(os.sep))
        if name and name not in (".", ".."):
            written.append(os.path.join(dest, name))
    return sources, written


def write_targets(seg: Seg, words: List[str]) -> List[str]:
    """The paths a segment may write: where it redirects output, and what a
    command that changes files names. A copy writes its destination and not
    what it reads; a move changes both ends."""
    targets = [t for t in seg.outs if not FD.match(t)]
    if not words:
        return targets
    cmd, args = words[0], words[1:]
    plain = [a for a in args if not a.startswith("-")]
    if cmd in _COPIERS or cmd == "mv":
        sources, written = _copied(args, plain)
        targets += (sources if cmd == "mv" else []) + written
    elif cmd in _WRITERS:
        targets += plain
    elif cmd in ("sed", "perl") and any(_in_place(a) for a in args):
        targets += plain
    elif cmd == "dd":
        targets += [a[3:] for a in args if a.startswith("of=")]
    elif cmd == "git" and args and args[0] in _GIT_WRITERS:
        targets += plain[1:]
    return targets
