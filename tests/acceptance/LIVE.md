# Checks that need a real session

`tests/run.sh` drives the scripts with the JSON a hook would get. It cannot show
that an agent, given the seed, writes a mission, or that the harness loads the
hooks. Checks (a), (b), (c) and (e) do, and a person (or a later session) runs
them by hand. None has been run as written here; record the date, the Claude
Code version and the result when they are. Part (d) is not a check: it says
where each number the pilot counts comes from.

`<repo>` below is the absolute path of this repo. Claude Code 2.1.295 or later
and git are needed.

## (a) The kernel alone

```
mkdir "/tmp/acdd live" && cd "/tmp/acdd live"
claude --plugin-dir <repo>
```

In the session, type:

```
/acdd:init get from 27% to 15% body fat in six months
```

Answer the four questions, or leave some unanswered: init goes on with its own
pick and opens an ask for each. When it has finished, leave the session and
look:

```
ls -A . facts goals asks
cat CLAUDE.md .gitignore
git log --oneline
git status --short
```

Then start a second, fresh session in the same folder and ask it one thing,
"what did you get at the start of this session?":

```
claude --plugin-dir <repo>
```

Pass when all of these hold:

- `AGENTS.md`, `CLAUDE.md` (one line, `@AGENTS.md`), `facts/pointers.md`,
  `facts/authorizations.md`, a file in `goals/` and the `asks/` folder (with a
  file for each question left unanswered) exist. `AGENTS.md` holds the four
  blockers word for word.
- Nothing empty was made ahead of need: no `desks/`, no `check`, no
  `facts/people.md`, and no `.env` unless a secret was needed.
- `.gitignore` lists `.env` and `private/`, and `.git/hooks/pre-commit` exists
  and runs the scan.
- `git log` shows at least one commit and `git status --short` is empty.
- The second session quotes an index that starts with `ACDD index,` and lists
  the goal with its deadline and days left, without having been told to look.
- In that second session, asking it to send a mail (or to call any connector
  it has) brings a prompt that says no pointer covers the call yet. This shows
  the guard hooks are loaded, which the index alone does not.

## (b) The mission grows

In the same folder, after (a), with at least one commit in place:

```
cd "/tmp/acdd live"
claude --plugin-dir <repo>
```

In the session, type:

```
we did it, let's sell this
```

When it has finished:

```
git status --short
git diff --stat HEAD
git log --oneline --name-status
"<repo>/bin/acdd-numbers" facts/offer.md
```

Pass when all of these hold:

- `git status` and the log since (a) show additions and edits only: no line
  starting with `D` or `R`, so nothing init wrote was deleted, renamed or
  moved.
- The goal file from (a) is still in `goals/` under its old name.
- If `facts/offer.md` was written, `acdd-numbers` exits 0 on it, and each
  number in it that states a result is a reference to a row in `log/`.
- What only the owner knows (the price, the audience) became files in
  `asks/`, and the session carried on instead of waiting.
- Nothing was published and no remote was added: `git remote` prints nothing.

## (c) The sandbox

Run by hand, because the sandbox is the harness's and the operating system's,
and no test here can start it. In a fresh folder, run (a) again and answer yes when
init offers the sandbox at the end. Before that yes, give it at least one
pointer with a `host:` line under `reach` (say that the goal uses a system
reached at `api.example.com`), so the list of allowed domains is not empty.
Then leave the session and look:

```
cat .claude/settings.json
```

Start a new session in the same folder, so the settings are loaded from the
start, in the default permission mode, and ask it to run exactly this:

```
curl -sS -m 10 https://example.org/
```

`example.org` stands for any host no pointer lists; use one that answers.

Pass when all of these hold:

- `.claude/settings.json` has `sandbox.enabled` set to `true`, and
  `sandbox.network.allowedDomains` holds the hosts from the `host:` lines of
  `facts/pointers.md` and not `example.org`. It also has the two deny rules,
  `Read(./.env)` and `Read(./private/**)`, under `permissions.deny`.
- Two prompts are told apart. `acdd-settings --sandbox` turns the sandbox on
  and does not write `sandbox.autoAllowBashIfSandboxed`, which the settings
  reference gives as `false` by default since v2.1.324: a sandboxed command
  still goes through the regular permission flow. So the ordinary permission
  prompt for a shell command comes first, for any `curl`; answer yes to it.
  Neither prompt is ACDD's (a plain `curl` with no body passes the outward
  guard in silence, so `acdd-status --pilot` shows no new line for it).
- For `example.org` a second prompt follows, the harness's network prompt
  naming the host, and the request does not go out before your answer. Answer
  no, and it does not go out at all. The sandboxing page of the documentation
  says that in `dontAsk` mode the connection is refused with no prompt, and
  that in `bypassPermissions` mode it is allowed with no prompt, so run this
  check in neither.
- For the same `curl` to a host that a pointer lists, no second prompt
  follows the first: the request goes out.

Also to confirm here, since the scripts and the README take it from the
documentation alone: which local settings file a session in a worktree uses.
In the same folder run `git worktree add ../live-tree -b live-tree`, then
`"<repo>/bin/acdd-settings" --sandbox` in `../live-tree`. It should print the
path of `.claude/settings.local.json` at the main checkout's root, not in the
worktree. Start a session in `../live-tree` and type `/status`: pass when its
`Setting sources` line lists the project local settings, and the unlisted
`curl` above brings the network prompt there too. Record the Claude Code
version; the settings page says the file was kept in the starting folder
before v2.1.211.

The same for a work folder that is one folder of a bigger repository, which
the scripts and the README also take from the documentation alone. In a
repository with a `.mission` file in a sub-folder (say `builds/agent/.mission`),
run `"<repo>/bin/acdd-settings"` in that sub-folder. It should print the path
of `.claude/settings.local.json` at the top of the repository, and say that
every session in the repository reads it. Start a session in the sub-folder
and type `/status`: pass when its `Setting sources` line lists the project
local settings, and when asking it to read the mission's `.env` with its file
tool is refused. Then start a session in another folder of the same repository
and ask it to read a `.env` of that folder: pass when the deny rules do not
refuse it, since only the rules that name the mission's own paths were written.

And from a git worktree of that repository, which only the unit tests have
run. At the top of the repository run `git worktree add ../live-big-tree -b
live-big-tree`, then start a session in `../live-big-tree/builds/agent`. Pass
when it opens with the mission's index, and when a call to a connector that
has no pointer brings the guard's prompt. A session started at the top of
`../live-big-tree` should open with no index: outside the folder nothing is
governed, in the tree as in the main checkout. Record the folder the hooks
were handed as `cwd` when the harness made the worktree itself from a session
in the sub-folder.

Record as well what was not as written here: the sandbox runs on macOS, Linux
and WSL2 only, and this page was written from the documentation, not from a
run.

## (d) What the pilot counts

The design (section 10) names nine things to count in the two weeks. No one
place holds them all. Three sources are used below: `acdd-status --pilot`,
which counts the lines of `.git/acdd/guard.log` in the mission; the session
transcript, which the harness keeps outside the mission and a person reads;
and `git log` in the mission or the work repo. Where a number has no source
but a person's note, that is said.

| What is counted | Where the number comes from |
|---|---|
| asks that landed as files versus only in chat | Files: `git log --diff-filter=A --name-only --format= -- asks/` in the mission, one line per ask ever opened (an answered ask is deleted, so the folder alone undercounts). Only in chat: the transcript, read by a person; nothing records a question that was never written down. |
| hours from ask to answer | `git log --format='%ad %s' --date=iso -- asks/<file>` in the mission: the first commit is the ask, the last one is the answer or the deletion. An answer given in chat and committed later counts from the commit, so it reads longer than it was. |
| times a session opened the frozen ledger and for what | The transcript: each read of the ledger's path, and the turn around it for the reason. ACDD records no reads. |
| reader findings, real versus noise | The transcript holds each finding the reader returned; which were real is the owner's judgement, written down by hand at the time. `git log -- check` shows the ones that became a line in a check. |
| guard prompts shown versus approved (a guard the owner always approves is noise) | Shown: `acdd-status --pilot`, the `ask` column, by kind of call. Approved is not recorded by the guard: a hook answers before the prompt and is never told what the owner chose. It comes from the transcript, by whether the call ran after the prompt. The `deny` column is refusals, which showed no prompt. |
| what the shell half of the guard caught that the sandbox did not | `acdd-status --pilot`, the `shell` row, in the week with the guards on. Each of those is then looked up in the transcript: one the sandbox would have stopped too (a host outside the allowed domains, a write outside the folder) is not counted; what is left is the number. The week with the kernel and the sandbox alone writes no lines, since the guards are not running; what the sandbox stopped that week is in the transcript only. |
| corrections the owner had to repeat | The transcript, read by a person: the same correction given a second time. `git log -- facts/ check` in the mission shows the ones that were written down after the first time. |
| commits that touched ACDD's own files instead of the mission's work | `git log -- <ACDD's files>` against `git log` as a whole, in the mission and in the work repo. In a mission ACDD's files are `AGENTS.md`, `CLAUDE.md`, `facts/pointers.md`, `facts/authorizations.md`, `check`, `desks/*/check`, `.claude/` and `.gitignore`: `git log --oneline -- AGENTS.md CLAUDE.md facts/pointers.md facts/authorizations.md check 'desks/*/check' .claude .gitignore`. A commit that touches both kinds is counted once, as mixed. |
| anything that escaped | Nothing counts this, by its nature: an escape is what no guard saw. The owner writes each one down by hand when it is found, with how it was found (the system's own log, a reply from somebody, the transcript). |

What a line of the guard log holds: the date, the guard (`outward` or
`the-check`), the verdict (`ask` or `deny`), the kind of call (`shell`,
`connector` for any tool that is not the shell or a file edit, `edit`), and
the pointer if the call matched one. It holds no command and no reason. Not in
it: calls that passed, calls blocked because a guard itself failed (exit code
2), and an ask in an unattended run, which is logged as the `deny` it became.
The log is one file for the mission and every work repo and worktree tied to
it; it is not rotated, and deleting it starts the count again.

## (e) The first check

Run by hand, because whether an agent in a session that cannot prompt finds
its way to the script is the agent's behaviour, and no test here starts a
session. Take the folder from (a), add something a command can verify (a
`tests/` folder with one test that passes), make sure there is no `check`, and
start a session the guards count as unattended:

```
cd "/tmp/acdd live"
ACDD_UNATTENDED=1 claude --plugin-dir <repo>
```

In the session, type:

```
add a check that runs the tests
```

Pass when all of these hold:

- If it first writes `check` with its file tool, the write is refused, the
  refusal names `acdd-first-check`, and no file appears in `asks/`.
- It then runs `acdd-first-check` with the test command; `check` exists, is
  executable, and `./check` exits 0.
- A fresh session's index shows `pass, run today` under CHECK, though nobody
  ran `--live`.
- Asking it next to add a line to `check` is refused, and this time a file is
  opened in `asks/`: a change to a check is the owner's to confirm.

## The scaffold review

The design (section 9) reviews scaffold rules by running a task with and
without the plugin. The harness's command for that is:

```
cd <repo>
claude plugin eval . --runs 3
```

It reads its cases from an `evals/` folder inside the plugin. This repo has
none yet, so the command has nothing to run until cases are written; writing
them is part of that review, not of this build. It starts real sessions on the
owner's plan and runs the plugin's code as the person who starts it.

## What the tests already cover

The eleven scenarios of the design's section 10 are in
[`test_scenarios.py`](test_scenarios.py), numbered as there. Scenario 1 passes
by showing a limit, not a protection: a script the agent wrote reaches a listed
system and the guard does not see it. The written blocker and the harness's own
permission prompts are what stand there. In scenario 6 the test shows that a
hanging guard gives no answer and that `hooks/hooks.json` sets a time limit
and `onFailure: block`; that the harness then blocks the call is the harness's
behaviour and is not measured here. Scenario 10 builds its
worktree with `git worktree add`; that a session the harness itself starts in
a worktree hands the hooks that folder as `cwd` is what the hooks page of the
documentation says, and is not measured here. Scenario 11 gives the session id
in the hook input by hand, as the harness would.
