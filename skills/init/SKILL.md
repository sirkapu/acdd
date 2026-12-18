---
name: init
description: Set up an ACDD mission in this folder from one sentence stating the goal.
disable-model-invocation: true
argument-hint: <your goal in one sentence>
---

Read ${CLAUDE_PLUGIN_ROOT}/SEED.md and follow it. The goal: $ARGUMENTS

The seed is short so that it can be pasted anywhere. The rest of this page is what it had no room for. Where the two differ, the seed is the source.

## Before writing anything

- Git is the one prerequisite. If `git` is missing, say so in one sentence and stop there, since the index, the commit-time scan and the history all rest on it.
- The guards, the index and the scan run on Python 3. The hooks try `python3`, then `python`, then `py`, and take the first that is Python 3.8 or later; try them in that order yourself. If none runs, say so in one sentence and carry on: the mission's files and its rules work without it, and the plugin's hooks step aside. Then leave out the steps below that run a script of the plugin (the settings, the first `check`, the status), and tell the owner that nothing is guarded or scanned until Python 3 is installed. Where Python answers only to `python` or `py`, start each script of the plugin with that name in front (`python "${CLAUDE_PLUGIN_ROOT}/bin/acdd-status"`; with `py`, set `PYLAUNCHER_NO_SEARCH_PATH=1` first), since the scripts' own first line asks for `python3`.
- If the folder already holds `facts/pointers.md` or a `.mission` file, it is a mission: write the new goal as one file in `goals/` and stop. Running the seed again there would rewrite the root file and ask the owner about every list.
- If this folder already holds work, move nothing. A goal is optional for a mission that is already running. Answer question 2 from what exists: pull the owner's standing rulings out of the old notes, each with its source line and date, and have the owner confirm the list. Existing `.env` files stay where running jobs read them. An `AGENTS.md` or `CLAUDE.md` that is already there, in any letter case, is not written over: commit it as it is first (after `git init`, when the folder was not a repo), put what still holds under the seed's lines in `AGENTS.md` or into `facts/` with its source line, and only then make `CLAUDE.md` the one line.
- For question 3, write a pointer for a system only when there is something to say about it: an authorization or a `never:`, a tool whose name does not say that it sends, publishes, spends or deletes (list it under `say` or `ship`), or text written by other people coming back (`others-text: yes`, for an inbox or a public tracker). A connector needs no pointer to be used: the guard reads each call by what it risks. Do not write one pointer per connector.
- For question 4, ask first what must never happen out there (never write to a certain person, never delete, never pay) and write each answer as a `never:` line. Then say what the guard does with no line at all: reads and changes in the owner's own space pass, and it asks before what other people will see, what goes public, what moves money and what deletes.
- The lines for `AGENTS.md` are copied from the seed word for word. The role line states the role and does not restate the goal: goals change and that line would go stale.
- After the seed's lines, also write these five, which the seed had no room for:
  - "A shortfall that is not a blocker gets a `DEBT:` marker where it is, saying what would remove it; the index counts them."
  - "Each commit says why in a `Why:` line."
  - "A correction that will apply again goes into `check` when a command can enforce it, otherwise into `facts/` in the owner's words and no wider than he said it; harness memory is not the record, because it stays on one machine and nobody reviews it."
  - "A confirmed defect a command could have caught is added to `check` in the commit that fixes it."
  - "The agent is not a lawyer: work is built first and whoever reviews it for the owner looks afterwards, so a legal question opens one ask that blocks nothing, no work is refused, delayed or softened on a legal ground of the agent's own, and the owner's own dated statement in `facts/` is a source."

## When someone else can read the folder

If the folder has a remote, or the owner says it is shared, the owner-only half goes in a private mission folder outside it, so that a project never publishes its owner's asks.

1. Create the mission folder elsewhere (its own `git init`), with `facts/`, `goals/`, `asks/` and any `.env`.
2. Add `.mission` to the work repo's `.git/info/exclude`, so that `git add .` cannot pick it up and no tracked `.gitignore` has to mention it.
3. In the work repo, write a `.mission` file whose first line is the absolute path of the mission folder. This comes last, once the mission folder holds its `facts/pointers.md`.

The work folder may be one folder of a bigger repository, such as one desk of a company repo. `.mission` then goes in that folder, the line in `.git/info/exclude` names it by its path from the top of the repository (`builds/agent/.mission`), and sessions start in that folder. What `init` does there reaches no further than the folder, with two exceptions that are the owner's to hear about: the settings file (step 9 below) and the commit-time scan.

`AGENTS.md` and `CLAUDE.md` stay in the work repo, as the seed has it: they hold nothing that is the owner's alone, the harness loads them from there, and an agent without the plugin still reads them. A session started in the work repo then gets the mission's index, and the guards read the mission's lists. Once `.mission` exists, a change to it asks the owner, because it decides which lists the guards read.

## The commit-time scan

Run these lines with the shell, as they are, at the top of every repo the mission writes to: the mission folder, and the work repo when there are two.

```
hooks="$(git rev-parse --git-path hooks)"
mkdir -p "$hooks"
cp "${CLAUDE_PLUGIN_ROOT}/bin/acdd-scan" "$hooks/acdd-scan"
[ -e "$hooks/pre-commit" ] || echo '#!/bin/sh' > "$hooks/pre-commit"
grep -q 'acdd-scan" --staged' "$hooks/pre-commit" || cat >> "$hooks/pre-commit" <<'SCAN'
export PYLAUNCHER_NO_SEARCH_PATH=1; py=; for p in python3 python py; do "$p" -c "import sys; sys.exit(sys.version_info < (3, 8))" >/dev/null 2>&1 && { py=$p; break; }; done
[ -n "$py" ] || { echo "acdd-scan: no Python 3 runs here, so this commit is not scanned for secrets" >&2; exit 0; }
"$py" "$(dirname "$0")/acdd-scan" --staged || exit 1
SCAN
chmod +x "$hooks/acdd-scan" "$hooks/pre-commit"
"$hooks/pre-commit" && echo "commit scan installed in $hooks"
```

They put the scan where git looks for its hooks: `.git/hooks/acdd-scan` and `.git/hooks/pre-commit`, unless the repo keeps its hooks somewhere else. The scan is copied, not linked, because the plugin's folder changes with every update. Both files are made executable, because git passes over a hook that is not and the commit goes through unscanned. A `pre-commit` hook that is already there keeps its lines and gets these two after them; if it ends by leaving (`exit`, `exec`), move the two lines above that. The last line runs the hook once and prints `commit scan installed` when it works; if it does not print that, fix it before going on. The scan prints where a hit is and not the secret itself.

Where no Python 3 runs under any of the three names, the hook says so at each commit and lets the commit through, as the plugin's own hooks step aside there. Tell the owner in one sentence that commits are not scanned for secrets until Python 3 is installed.

When the work folder is one folder of a bigger repository, the hook would run for every commit in that repository and not only for this folder's. That changes how other people's work there is committed, so it is the owner's call: open an ask with your pick and carry on, with the scan installed in the mission folder meanwhile.

On a yes, the hook line there names the two env files, each by its full path. The hook starts at the top of the repository, above `.mission`, so without them the scan would know the key and token shapes and none of the values:

```
"${py:-python3}" "$(dirname "$0")/acdd-scan" --staged --env "<mission folder>/.env" --env "<work folder>/.env" || exit 1
```

## The order of writing

The folder becomes a mission when `facts/pointers.md` appears. From then on both guards are at work, and an edit to a list, to `.git/hooks` or to a `check` asks the owner, which in an unattended run is a refusal. So everything the guards protect is written before that file, in this order:

1. `git init`, if the folder is not a repo yet.
2. `.gitignore` with `.env` and `private/`.
3. The commit-time scan in `.git/hooks`, as described above, in every repo the mission writes to.
4. `AGENTS.md` and `CLAUDE.md`.
5. `goals/`, then `asks/`.
6. `facts/authorizations.md`, written whole.
7. `facts/pointers.md` last, written whole. Each later edit to either list asks the owner, since the agent being guarded is also the one writing them.
8. When the mission folder is separate from the work repo, the `.mission` line after all of that: a `.mission` that names a folder with no `facts/pointers.md` yet makes both guards block every call.
9. The harness settings: run `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-settings"` with the shell, in the folder sessions start in (the work repo when there are two). It adds the deny rules that keep the file tools out of `.env` and `private/`, and keeps whatever the settings file already holds. It comes after the pointers because it finds the mission by that file, and it is the one writer of the settings the guard does not ask about; a later edit to them by hand asks the owner. From one folder of a bigger repository it writes the file the harness keeps at the top of that repository, which every session there reads, and it says so: pass that on to the owner.
10. A first `check`, when the folder already holds something a command can verify, as an adopted repo with tests that pass does: run `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-first-check" '<command>'` with the shell, each command that has to pass as one argument, in the folder whose work they verify. It writes `check` only when the commands pass, and nobody is asked; from then on a change to the file asks the owner. With nothing to verify yet, skip this step.

Then run `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-status"` with the shell and fix whatever it lists under PROBLEMS.

## File formats

The formats of `facts/pointers.md`, `facts/authorizations.md`, goal files, ask files, and the intent and receipt lines are in `${CLAUDE_PLUGIN_ROOT}/skills/grow/formats.md`. Read that file before writing any of them: the index and the guards read these files, and while a line cannot be read, nothing the lists allow applies and every change outside the machine asks. Later sessions find the same page through the `grow` skill.

- The answer to question 4 goes into `facts/authorizations.md` only as far as the owner gave it. With no answer the file holds a title line and nothing else.
- A pointer needs only its `what` line on day one, and `reach` as soon as a tool or command reaches the system.

## When the files are written

- `.env` is needed only when a secret has no better home. The deny rule keeps the agent's file tools from writing there as well as reading, so the owner creates it: say which variable name it needs and let the owner put the line in. A value asked for in the conversation would stay in the transcript.
- Commit once, with a `Why:` line in the message.
- Open one ask per question the owner left unanswered, each with your pick, and carry on.
- Create nothing that has nothing in it yet: no empty `log/`, no `check` with nothing to check, no desk for a single role.

## The sandbox, offered once

As the last step, offer the harness's own sandbox once, in one sentence: it makes the operating system keep what shell commands write inside this folder and has the harness ask before one reaches a host no pointer lists, and the mission works the same without it. It covers shell commands and what they start, not the file tools or connectors.

- On a yes, run `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-settings" --sandbox` with the shell. It turns the sandbox on in the same settings file and lists the hosts from the `host:` reach lines of `facts/pointers.md` as allowed domains. Tell the owner that it is in force from the next session at the latest, and that it runs on macOS, Linux and WSL2.
- On a no, change nothing and do not offer it again; the owner can run the same line whenever he wants it.
- When `acdd-settings` said that every session in a bigger repository reads the file it wrote, say so in the offer: a yes then turns the sandbox on for every session in that repository, not only for this folder's.
