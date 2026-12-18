# ACDD

ACDD is a small set of files and a few guards that let one person run a goal through AI agents across many sessions without the work losing its footing. The goal can be anything: losing body fat, getting a job, finishing a thesis, shipping a product, running a company. A goal that works can grow into a business without its files being rearranged.

It keeps only what no model, however good, can supply by itself:

1. **What only the owner knows**: the owner's decisions, what waits on the owner, what the owner has authorized.
2. **Ground truth a command can produce**: a check that passes or fails, a dated row of what happened.
3. **A stop before actions that cannot be taken back.**

Everything else is the model's job, and a better model does it better. ACDD holds structure, not a playbook for any domain.

A worked example, a body-fat goal on day one:

```
AGENTS.md                          "You are my fat-loss coach." + the four blockers
goals/2026-11-25-body-fat-15.md    target 15%, by 2027-05-25, decided by log/body.csv column bodyfat_pct
log/body.csv                       2026-11-25, 94.0 kg, 27.0 %, scale
facts/knee-no-running.md           "Bad left knee, no running."
facts/pointers.md                  (the outside systems this touches; here, none yet)
```

Four terms: a **mission** is one folder for one goal. An **ask** is one open question to the owner. A **pointer** is one outside system the mission touches. A **desk** is one role inside a mission that has grown several.

## Before you start

You need:

- **An agent with file and shell access.** The files work with any such agent. The guards work only in Claude Code, version **2.1.295** or later: that is the first version with the block-on-failure option for hooks, and without it a guard that crashes or times out lets the call through.
- **git.** The index, the commit-time secret scan and the history all rest on it.
- **Python 3.9 or later**, for the plugin's scripts. The hooks try `python3`, then `python`, then `py`, and take the first that is Python 3.8 or later (3.8 is taken because earlier versions ran there; the tests run on 3.9 and 3.14). They use the standard library only, so there is nothing else to install. Where `python3` does not run, the hooks step aside: you have the files and the written rules, and no index and no guards. The commit-time scan steps aside as well, and says at each commit that it was not scanned.

What it has been tested on: the unit tests pass on macOS with Python 3.9 and 3.14, and the plugin passes `claude plugin validate . --strict` on Claude Code 2.1.333. The tests drive the hooks with the same kind of JSON the harness sends them. Linux has not been run. Windows has not been run either, though the tests read and print text under a Windows code page set by hand: there the harness starts the hooks through Git Bash, so it needs Git for Windows and a Python under one of the three names (the second and third were added for Windows and have been run only on a Mac, with a stand-in), and the harness's sandbox does not exist on Windows. A whole mission run in a live session, from install to a shipped result, has not been measured yet.

Install the plugin:

```
claude plugin install acdd --marketplace sirkapu/acdd
```

From a local copy, `claude --plugin-dir <path to this repo>` loads it for one session.

Then, in the folder that will hold the goal:

```
/acdd:init get from 27% to 15% body fat in six months
```

`init` asks four questions and goes ahead on its own pick wherever you have no answer yet, leaving an ask for you. Later, `/acdd:status` shows the index again and `/acdd:status --live` also runs each pointer's proof and the check.

Without the plugin, or in another agent: paste [SEED.md](SEED.md) followed by one sentence stating the goal. You get the same files and the same written rules, and a commit-time secret scan the agent writes itself, but no guards.

To hear of a newer version, tell your agent to look for ACDD updates, or type `/acdd:update`: it reads [CHANGELOG.md](CHANGELOG.md), tells you what changed, and takes the new version on your yes. When ACDD itself gets in your way (a guard that asks where it should not, a step of these instructions that does not work), `/acdd:report` writes it up and, on your yes, sends it to this project as an issue. The issue is public and is about ACDD only: no name, address, goal, fact or secret of yours goes into it, and you read it before it leaves. The answer comes back through `/acdd:update`.

The plugin installs for all your projects and stays silent outside missions. A mission is a folder that holds `facts/pointers.md`, or a repo with a `.mission` file holding the path of one.

## Where your data goes

ACDD sends nothing anywhere. It has no server and no telemetry, and its scripts make no network calls.

- The agent you run sends what it reads to its provider, on your plan's terms. Check those terms before entering health, money or family data.
- Transcripts of your sessions live outside the mission folder, wherever your agent keeps them. A secret the agent prints through the shell ends up there, which is why a secret's value goes into `.env` by your hand and is not asked for in the conversation. The agent tells you the variable name; the deny rule on `.env` keeps its file tools from writing there as well as reading.
- The mission has no remote unless you add one, and it is meant to stay that way. It holds your exact words, your facts and your deleted asks in its history, so what other people see is new work built from it and placed somewhere else: a site, a product repo, an export.
- `.env` and `private/` are gitignored on day one. `private/` has no history, so back it up the way you back up `.env`.

## What the plugin runs

Three hooks, declared in [hooks/hooks.json](hooks/hooks.json). They run on your machine as you, in every project where the plugin is enabled, so read them first: that file, then the scripts in `bin/` and the modules in `lib/acdd/` they import. It is about five thousand lines of Python with no dependencies.

| Event | On which tools | Runs | Time limit | If it crashes or times out |
|---|---|---|---|---|
| `SessionStart` | every session | `acdd-status` with `--hook` | 20 s | the session goes ahead with no index, and the root file tells the agent to say so |
| `PreToolUse` | `Bash\|Write\|Edit\|NotebookEdit\|WebFetch\|WebSearch\|mcp__.*` | `acdd-outward-guard` | 60 s | the call is blocked |
| `PreToolUse` | `Write\|Edit\|NotebookEdit\|Bash` | `acdd-guard-the-check` | 20 s | the call is blocked |

The files in `bin/`:

| File | What it does |
|---|---|
| `bin/acdd-status` | Prints the index: unsettled intents, open asks, open goals with days left and the latest measurement, the names of the fact files, the last check result, the count of `DEBT:` markers. Under PROBLEMS it lists the lines of your files it could not read, and a `.env` or `private/` that git already tracks, which an ignore line does not hide. Reads the mission's files and runs read-only git commands. With `--live` it also runs each pointer's `proof` command and the `check`. With `--pilot` it prints only the counts of the guard log, by kind of call (shell, connector, edit) and verdict (ask, deny). |
| `bin/acdd-outward-guard` | Reads the tool call and the two lists in `facts/`. Stays silent, asks, or refuses. A connector call is read by what it risks, whether or not a pointer names the connector: it asks when other people will see it, when it goes public, when it moves money, when it deletes or cancels, and when it is a shell behind a connector; a read, and any other change such as creating or updating a page, passes with no question. Its question says what the call does in plain words and names the thing. Before something goes out it scans the text and the files the call names for secrets; it scans a shell command that starts a network client or holds a URL in the same way, whether or not it counts as going out, and the address and prompt of a web fetch, the words of a web search, and what a connector's read-only call carries, since a search is sent to somebody's server. A `to=` is compared with the addresses that say where a call goes, not with those written in its message text (`body`, `subject` and the like), so an address in the text neither covers a recipient nor counts as one. A `never:` line refuses a read-only call as it does any other. It asks before a removal that takes what has no copy: the mission folder, its `log/`, `private/` or `facts/`, its `.env`, and the `private/` or `.env` of a linked work folder. Before a ship it runs the mission's `check` and the `check` of each desk that claims what is going out. A check runs on the files in the folder, so a push is refused when it carries commits the check did not run on: tracked files hold changes that are not committed, or the branch pushed is not the one checked out. In a shell command a pointer's host counts where the command could reach it, not in a local search or print; and when a command a host covers also holds a link to a host no pointer lists, it asks, because a listed host written in what is sent does not say where it is sent. In a run with `ACDD_UNATTENDED=1` set, it refuses where it would ask. When a call reaches a pointer marked `others-text: yes`, or is a web fetch or a web search, it lets the call through, unless the scan stops it, and notes the read for that session; after that no standing authorization is applied in the session. |
| `bin/acdd-guard-the-check` | Asks before an edit to a `check` file, to `facts/pointers.md` or `facts/authorizations.md`, to a `.mission` file, to the harness settings files `.claude/settings.json` and `.claude/settings.local.json` (they hold the deny rules and the sandbox), to the plugin's own files, to `.git/hooks`, to `.git/acdd` (where the last check result, the notes of what a session read and the guard log are kept; a worktree keeps its own result in `.git/worktrees/<name>/acdd`, which asks as well), or to a file a pointer lists as acting unattended. One write has a way that asks nobody: a `Write` of the first `check` of the folder the session is in, where there is none, is what `acdd-first-check` does, so the prompt names that script, and in an unattended run that `Write` is refused with its name and no ask is left. A first check made any other way, through the shell or in another folder, asks as before. |
| `bin/acdd-scan` | The secret scan. Looks for key and token shapes and for the values in your `.env`, except the ones that are plain settings: only words, only a number, one mail address, or anything under a name that ends in `ID`, and in every case under a name that does not say key, token, secret, password or credential (`NODE_ENV=production` is not a secret, and neither is your own address or a `SHEET_ID`). Prints where a hit is and not the secret. `init` copies this one file to where git keeps the repo's hooks, calls it from `pre-commit`, and runs the hook once to see that it works. `--env` names an env file to take values from when it is not where the scan looks, and may be given more than once. |
| `bin/acdd-settings` | Adds two deny rules to the harness settings so the agent's file tools cannot read `.env` or `private/`; with `--sandbox` it also turns the harness's sandbox on and lists the hosts from your pointers as allowed domains. It writes `.claude/settings.json` at the mission root, or `.claude/settings.local.json` from a work folder linked by `.mission`, since the hosts are yours and not your colleagues'. The harness keeps that local file at the top of the git repository, so that is where it goes: from one folder of a bigger repository, every session in that repository reads it, so the two rules that follow the current folder are left out there, and `--sandbox` turns the sandbox on for all of those sessions, which the script says. Run from a git worktree it writes the local file at the main checkout's root, the one the harness uses there. In a local file it names the mission's and the work folder's `.env` and `private/` by full path. Keys already in the file are kept, lists are added to, nothing is removed; a file that is not valid JSON is left as it is. `init` runs it on day one; no hook calls it. `--print` shows the result and writes nothing. A local file that git already tracks is left as it is, because what the script writes there would be committed with the rest; it says how to stop the tracking, which is yours to decide. |
| `bin/acdd-first-check` | Writes the first `check` of a mission from the commands you give it, one argument each: an executable file at the top of the mission, or of the work folder tied to it, that exits 0 when every command passes and 1 when any fails. It runs the commands once and keeps the file only when they pass, since a first check that starts red cannot be told from a mistyped command, and it records that result for the index. It never replaces or changes a check that is there, which is why nobody is asked about it: where there is no check nothing is red before a ship, so a first one adds a gate and takes none away, and every later change asks you. It is no way around the guards: both read each command it is handed as shell text, the way they read what follows `sh -c`. No hook calls it. |
| `bin/acdd-numbers` | Checks that each public number written as a link to its row still matches that row. Run by hand or from your own `check`; no hook calls it. |

What these start in turn: `git` with read-only subcommands (`rev-parse`, `log`, `status`, `diff`, `grep`, `remote`); your own `check` files; and, only with `--live`, the `proof` commands you wrote in `facts/pointers.md`. What they write: the last check result in `.git/acdd/check.json`; one line in `.git/acdd/read-<session id>.txt` once a session has read other people's text, saying from where; in an unattended run, an ask file in `asks/` in place of a prompt nobody could answer; and one line in `.git/acdd/guard.log` for each ask and each refusal of either guard, holding the date, the guard, the verdict, the kind of call and the pointer if there is one. No command text and no reason text is written to it, so no secret can land there. It is there for the pilot's counts; whether you approved an ask is not in it, because the guard is never told. A log that cannot be written changes no verdict. The hooks write nothing else, and nothing is sent. `acdd-settings` is not a hook: it writes the one settings file named in its row, and in a linked work repo one line in `.git/info/exclude`. `acdd-first-check` is not a hook either: it runs the commands you give it, writes the one `check` file, and records that first result in `.git/acdd/check.json`.

### What the guards are, stated plainly

- **A cooperative guard, not a sandbox.** A guard sees the tool call, not its effects. A script the agent writes and then runs, a form submitted through a browser, or a file picked up by a process that is already running can reach a listed system unseen. Those are covered by the written blockers in `AGENTS.md` and by the harness's own permission prompts.
- **The two guards fail closed.** If either crashes, times out or returns nonsense, the call is blocked. `acdd-status` cannot block anything; if it fails, the session has no index and the root file's standing rule applies. One case is not treated as a failure: on a machine where `python3` does not run, each hook line stops before it starts its script, because a hook that cannot start would block every tool call in every project. There is then no index and no guard, and the same standing rule has the agent say so.
- **Unattended runs get a refusal and an ask file** where an attended run would get a prompt, because in a headless or scheduled run nobody is there to answer. A run counts as unattended when the session is in `dontAsk` or `bypassPermissions` mode, or was started with `ACDD_UNATTENDED=1`. Set that variable for any headless or scheduled run in another mode: otherwise the guard's question goes unanswered and no ask file is left. The ask the outward guard leaves offers a standing authorization as one of its answers. The one `guard-the-check` leaves offers a yes for that call only, given at a prompt, because that guard reads no authorizations.
- **A connector call is read by its name.** The guard goes by the words of the tool's name (`send`, `publish`, `pay`, `delete` and their like) and by a few keys of its input: a recipient, a mark that makes something public or sends it to the trash, an `action:`. A name can say nothing or the wrong thing. A browser's `computer` can press Send or Buy; a `sync` or a `write` can publish or spend; media generation spends credits; an `update` can move a page into a space other people read, or overwrite it. None of those asks. What is left for them is the harness's own permission prompt, which a saved "always allow" switches off, and a pointer that lists the tool under `say` or `ship`, which makes it ask whatever its name. In the other direction a name can ask where it need not (`remove_label`); list that tool under `read-only` to let it pass. Until 0.7.0 the guard asked before every call to a connector no pointer named. In a replay of a 20-call session with a notes connector that was 16 questions, about tools its owner had no way to weigh, and a question nobody can weigh protects nothing.
- **The built-in ways out are a short list.** With no pointer naming it, a shell command counts as leaving the machine when it is `git push`, `gh`, `ssh`, `scp`, `sftp`, `rsync` to another machine, `mail`, `mailx`, `sendmail`, `nc`, `ncat`, `telnet`, `ftp`, or `curl`, `wget`, `http` or `https` with a body or a changing method. Anything else that publishes, such as `npm publish`, `docker push` or `git send-email`, passes unless a pointer lists it, so each system the mission publishes to gets its pointer with a `cmd:` line.
- **A plain request is scanned as well.** A shell command that starts `curl`, `wget`, `http`, `https`, `nc`, `ncat`, `telnet` or `ftp`, or that holds a URL, has its text scanned for secrets, along with the files it takes as input and the files named inside a `$(...)` in it, because a secret written into a URL leaves too. A web fetch and a web search are scanned in the same way, the address, the prompt and the words of the search, and a hit refuses the call.
- **The check is run each time, and its cached pass is a fallback.** Before a ship the root check runs if it can finish in the time the hook has. Only when it cannot is the pass that `acdd-status --live` recorded accepted, and then only on the same day, for the same commits of the mission and the work repo, with nothing changed since.
- **A scheduler's own script is not seen.** A job run by cron, launchd or CI is governed by its authorization and its own code; the guard only watches edits to the files those jobs run.
- **An authorization removes the prompt and nothing else.** The secret scan still runs, and so do the checks when the action ships.
- **Nothing here defends against instructions hidden in what the agent reads.** A mail, a web page or an issue can carry text written to steer the agent, and no hook can tell it from your words. The guard does the one thing it can, which is to put your yes on a prompt you can see: once a session has called a pointer marked `others-text: yes`, or fetched or searched the web, nothing `facts/authorizations.md` allows applies for the rest of that session, so an action that would have passed on an `allow:` line asks; a change that needs no authorization, such as a new page in your notes, goes on passing, which means text the agent read can get something written there; unattended, it is refused and an ask is opened. A call the guard refuses is not noted, and that includes the ask nobody could answer in an unattended run. A call it asks about is noted before you answer, because a hook is never told the answer, so a no on that prompt pauses the session all the same. The note is a file in `.git/acdd`, and a command that removes or empties it asks first, with a prompt that says doing so puts standing authorizations back in force. The pause goes by the session id the harness hands the hook, so what counts as a new session is the harness's to say. The hooks documentation says a plugin's hooks also fire for a subagent's tool calls, with `agent_id` and `agent_type` added to the input, and describes `session_id` only as the current session's identifier; it does not say whether a subagent's calls carry the id of the session that started it, and this has not been checked in a live session. If they carry another id, text a subagent read does not pause the session that started it, and nothing here is built around that.
- **Reads through the shell are not counted** unless the command matches a pointer marked that way. A plain `curl` of a page, or a script that fetches one, does not start the pause, which is one more reason for the sandbox.
- **A git worktree belongs to the mission of its main repo.** `.mission` is kept out of git, so a worktree of a linked work repo does not have it; the scripts read the worktree's `.git` file, which names the main repo, and look for `.mission` in the same folder of the main checkout and above it, without starting git. A worktree of the mission repo is found the same way, and the mission is then the main folder, where `.env`, `private/` and the notes are. The `check` and `desks/` that count are those of the tree the session is in; the `.env` values the scan knows are the main repo's. The commit-time scan is the exception: started in a worktree it does not find the env files, so there it knows the key and token shapes only, and the guard's scan of a push is what knows the values. A worktree of the mission kept inside the mission folder is a tree of its own, like one kept beside it: `acdd-status --live` runs its check as well, and the index shows both. A `.git` file whose line cannot be read is treated like a `.mission` line that leads nowhere: the call is blocked, and the session-start text says that calls are blocked and why. One whose line names a folder that is gone (the main repo was moved or is not mounted, a submodule's folder was removed) says nothing about a mission, so no mission is found through it and the plugin stays silent, as in any folder outside a mission; a mission at or above that folder is still found, and so is the main repo when the line still spells out where it is. A worktree of a linked work repo whose main repo was moved is therefore unguarded until `git worktree repair` is run. Two layouts are not followed: a worktree of a bare repo, and a repo whose git folder is kept somewhere else; there a `.mission` file placed in the worktree by hand still works. What git does not track does not come along either, and that includes `.claude/settings.local.json`. The settings page of the documentation says where the harness keeps that file: started in a sub-folder of a repo it reads and writes it at the repo root, and in a worktree it uses the file at the main checkout's root. So `acdd-settings` run from a worktree writes there, and what it writes holds for every session of that repo. The same page says paths in that file do not anchor at the repo root, which is why the script names the main repo's `.env` and `private/` by full path. The shared `.claude/settings.json` is read from the folder the session starts in. None of this has been run in a live session.
- **The work folder may be one folder of a bigger repository.** `.mission` is found from the folder that holds it and from any folder below, so a mission can govern one folder of a company repo and leave the rest alone. That folder's `check`, `desks/` and `.env` are the ones that count, and the index shows its check beside the mission's. The last check result is kept for each folder, in `.git/acdd` of its repository (`check.json` for the top, a file of its own beside it for a folder below), so two folders of one repository tied to missions each keep their own. Two things follow the repository and not the folder: the harness's local settings file, as the row of `acdd-settings` says; and the cached pass of a slow check, which counts only while nothing in the whole repository has changed. A git worktree of such a repository belongs to the mission as well: a folder of the tree stands for the same folder of the main checkout, where `.mission` and `.env` are, and a session started at the top of the tree, or in another of its folders, is outside the mission, as it is in the main checkout; only a tree kept inside the work folder itself counts as part of that folder. The commit-time scan, when you have it installed in that repository, starts from its top, above `.mission`, so the hook line `init` writes there names the env files with `--env`; it runs for every commit in the repository, which is why `init` asks you before installing it there.
- **Outside Claude Code the blockers are written rules only**, except the commit-time secret scan, which is git's and works anywhere.

## The sandbox

Claude Code has its own sandbox, enforced by the operating system. `init` offers it once, at the end, and the mission works the same without it. Three things do three different jobs:

- **The guard reads** a tool call before it runs: connector calls by what they risk, file edits and the text of a shell command, against your pointers and authorizations. It cannot see what a command does once it is running, so a script can reach a host the guard never read.
- **The sandbox stops** what a running command does. It covers shell commands only, and the processes they start; the file tools, connectors and hooks run outside it. A command can write in the folder the session started in and the temp folder, and when it reaches a host that is not in `sandbox.network.allowedDomains` the harness asks you (in `dontAsk` mode it refuses; in `bypassPermissions` mode it lets it through). `acdd-settings --sandbox` fills that list from the `host:` lines under `reach` in your pointers. The setting that refuses in every mode is one the harness reads only from your own user settings, so ACDD does not write it.
- **A narrow credential limits** what a call that got out anyway can do: read-only where the work only reads, one repo instead of the account, a spending cap set at the provider. It holds when the guard and the sandbox are both wrong.

Separately from the sandbox, `init` writes two deny rules on day one, `Read(./.env)` and `Read(./private/**)`. They keep the agent's file tools from reading or writing those paths, and the shell commands the harness recognises as reading a file, such as `cat`. A script that opens the file itself is not stopped by the rule; the harness documentation says such rules are merged into the sandbox when it is on, which has not been checked here.

The shared settings file is read from the folder a session starts in, so start sessions at the mission root or the top of the linked work folder. From one folder of a bigger repository, a yes turns the sandbox on for every session in that repository. The sandbox runs on macOS, Linux and WSL2. With it on, the harness keeps shell commands from writing its settings files, so running `acdd-settings --sandbox` again after a new pointer asks you to let it run outside the sandbox. None of this section has been run in a live session yet; the script's merging is covered by unit tests only.

## Working habits

After correcting the agent twice on the same thing, start a new session with one prompt that holds what you learned, because a conversation full of corrections steers toward more of them.

## The four blockers

Nothing stops the work except these. Everything else goes ahead on the agent's pick and leaves an ask for you.

1. A secret in a tracked file or in anything about to leave.
2. Without the owner's yes or a matching authorization: disclosing or publishing, changing a live system, committing money, or destroying something that has no copy.
3. A red `check`, when the action ships. The root check always runs; desk checks by what is going out.
4. A public claim of fact with no source, when the action ships. Public means shown to people the owner cannot name.

[RULES.md](RULES.md) lists every rule and guard with what it protects and why it exists, and says how a rule gets removed.

## What is in this repo

| Path | What |
|---|---|
| [SEED.md](SEED.md) | The one source for setting up a mission, under 2 KB. The `init` skill reads this same file. |
| `skills/` | `init` and `status`, which are typed commands; `grow`, short recipes for when a mission changes shape; `update`, which looks for a newer version; and `report`, which tells this project what went wrong with ACDD itself. |
| [CHANGELOG.md](CHANGELOG.md) | What each version changed, and what a mission does to take it. |
| `hooks/`, `bin/`, `lib/acdd/` | The three hooks and the code behind them. |
| `agents/reader.md` | One read-only reader, used once on what is about to ship. |
| [optional/autoresearch.md](optional/autoresearch.md) | A one-page recipe for an unattended keep-or-revert loop. Not loaded by the plugin. |
| [RULES.md](RULES.md), [CONTRIBUTING.md](CONTRIBUTING.md) | Every rule with its reason, and what a new one needs. |
| `tests/` | `tests/run.sh` runs all of them. |

## Status

Version 0.7.1, under the MIT licence: see [LICENSE](LICENSE).
