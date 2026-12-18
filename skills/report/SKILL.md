---
name: report
description: "Write up a problem this mission had with ACDD itself and, on the owner's yes, send it to the ACDD project as an issue. Use when a guard asked or refused where it should not have, a hook of ACDD failed, or a step of ACDD's own instructions did not work."
---

A report tells the people who keep ACDD what went wrong with ACDD, so that it gets fixed for everybody who uses it. It is about the tool. It is never about the owner's work, and the issue it becomes is public.

Carry on with whatever the problem does not block. The report waits for the owner; the work does not.

## Write it as an ask first

The owner reads exactly what will leave before it leaves. Write `asks/<date>-acdd-report-<slug>.md`: the ask's keys, a blank line, then the report.

```
question: Send this report to the ACDD project? It becomes a public issue.
options: send it, do not send it
pick: do not send it until you answer
if-silent: the report waits here and the work carries on
answers: owner
date: 2026-12-15
blocker: no

Title: The outward guard asks on a local search that names a listed host
What happened: A shell command that only searched a local file asked for approval, because the text it searched for is a host one of the pointers lists.
What I expected: No prompt. Nothing left the machine.
ACDD's own words: "This goes out through '<pointer>' and no authorization covers it."
Where: outward guard
How to see it again: a pointer with `reach: host:docs.example`, then `grep docs.example README.md`.
Version: plugin 0.7.1, Claude Code 2.1.334, macOS
```

- `Where` is one of: outward guard, guard-the-check, index, scan, init, grow, status, settings, update, report, other.
- `Version` is the plugin's (`"version"` in `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`), or `seed only` for a mission with no plugin; then the harness and its version; then the system, and on Windows the shell.
- `How to see it again` uses made-up names: `pat@gym.example`, `reports.example`, `notes.txt`.
- When the problem is a guard that asks too often, add the lines `acdd-status --pilot` prints. They are counts by kind of call and hold nothing of the calls.

## What stays out

No name of the owner or of anybody else. No mail address, host, link or account that is real. No path that shows a name. Nothing of the goal, of `facts/`, of `private/` or of the owner's words. No content of the owner's files. No secret, and no part of one.

Put a word in angle brackets where one of these stood (`<a recipient>`, `<the mission folder>`), or a made-up `.example` name. If the problem cannot be told without them, tell less.

ACDD's own messages carry such words: the guard's question names the thing and who receives it, and a problem line names a path. So before the owner reads it, search the report by command for the name of the home folder, the mission's path, every address and host in `facts/pointers.md` and `facts/authorizations.md`, and each pointer's name, and replace what is found:

```
grep -n -i -F -e "<the home folder's name>" -e "<the mission's path>" -e "<an address>" "asks/<the file>"
```

## Send it on the owner's yes

With `gh` installed and signed in, run this with the title in its place and the file named:

```
gh issue create --repo sirkapu/acdd --title "<the title>" --body "$(sed '1,/^$/d' "asks/<the file>")"
```

The body is the file from its first blank line on, so the ask's keys stay behind. The outward guard asks before this leaves and scans the text for secrets: that prompt is where the owner says yes.

Without `gh`: give the owner the link `https://github.com/sirkapu/acdd/issues/new` with the title and the report to paste, or fill the form in a browser the owner has open and let them read it and press the button. It needs a GitHub account.

With no GitHub account: the owner passes the report to whoever gave them ACDD.

Then, in one commit: delete the ask, and add a line to `facts/acdd-reports.md` with the date, the issue's address and the title. That file is what tells a later session a report is out; `/acdd:update` reads the answers.

```
2026-12-15 https://github.com/sirkapu/acdd/issues/12 The outward guard asks on a local search that names a listed host
```

## A pointer, so that reading the answers does not ask each time

`gh` reaches GitHub, so without a pointer every call of it asks. This one names the three calls a report needs. Adding it to `facts/pointers.md` asks the owner, like any change to that list.

```
## acdd-project
what: the ACDD project's public issue tracker, for reports about ACDD itself
reach: cmd:gh issue create --repo sirkapu/acdd, cmd:gh issue view --repo sirkapu/acdd, cmd:gh issue list --repo sirkapu/acdd
read-only: cmd:gh issue view --repo sirkapu/acdd, cmd:gh issue list --repo sirkapu/acdd
ship: cmd:gh issue create --repo sirkapu/acdd
others-text: yes
```

Creating an issue publishes, so it is a `ship` and still asks unless the owner writes an authorization for it. Anybody can write on a public tracker, which is what `others-text: yes` says: after a session reads it, standing authorizations wait for a new session.
