# Changelog

Newest first. Each version says what changed for the owner of a mission, in plain words. Under "To take it" it lists what an agent does once the plugin's files are updated, because an update does not do those steps by itself. `/acdd:update` reads this file.

## 0.7.1 (2026-12-18)

Added, after measuring what an agent spends finding its way in a mission (208 fresh sessions on a made-up mission, four ways of routing, two sizes, three models):

- The index ends with a short section, FILES: how an ask is written, and the columns of each log, the ones your open goals name first. With the columns there, recording a measurement took half the tool calls. It is capped at 1,000 characters and is the first thing a full index drops.
- Nothing else was added, on purpose. A map in the root file and a context file in every folder did not make the sessions cheaper or more often right, and a path to the formats page made the strongest model read that page and spend more.

Fixed:

- A `CLAUDE.md`, `AGENTS.md`, `CONTEXT.md`, `README.md`, `index.md` or `log.md` placed in `goals/`, `asks/` or `facts/` was read as a broken goal, a broken ask or a fact. It is now passed over, so a mission may keep a context file at every layer.
- A block between two `---` lines at the top of a goal or an ask could replace the file's own `date` or `deadline` without a word. The lines below it now win.
- An `allow:` line whose `goal=` names no file made the guard ask every time and say the goal was closed. The index now names it under PROBLEMS.
- The hooks looked for Python only as `python3`. They now try `python3`, then `python`, then `py`, and pass over one older than 3.8. The second and third names are what the usual Windows installer gives; they have been run on a Mac with a stand-in, not on Windows.
- `/acdd:init` typed in a folder that is already a mission adds the goal and stops, and a root file that was already there is committed and kept, not written over.
- `/acdd:report` has the agent search the report for the mission's own names, paths and addresses before you read it, since the guard's question now carries them.

To take it:

1. Nothing has to be edited. The new section and the fixes come with the plugin's files.
2. On a machine where Python answers only to `python` or `py`, the commit-time scan of a mission set up before this version still asks for `python3`: in `.git/hooks/pre-commit` replace the two lines that end in `acdd-scan" --staged || exit 1` with the three that `skills/init/SKILL.md` now shows.

## 0.7.0 (2026-12-16)

Changed, after the first report from a mission (a notes connector, and a question on every call):

- The guard no longer asks before every call to a connector. It reads each call by what it risks and asks in four cases: other people will see it (a message, a reply, a comment, an invitation, a share), it goes public, it moves money, it deletes or cancels. It also asks before a shell behind a connector. Everything else through a connector passes with no question: searching, reading, and creating, updating or moving a page. What such a call carries is still scanned for secrets, and a `never:` line still refuses it.
- A connector needs no pointer to be used. Before, one with no pointer asked on every call, reads included, and one whose pointer had only `reach` asked on every call that was not listed.
- The question says what the call does, in words that need no knowledge of ACDD, and names the thing: `Other people will see this, and it cannot be taken back. notes: create comment "Summary".`
- A `never:` line now also refuses a call to a connector no pointer reaches, such as a second account of the same service, when its pattern matches.
- An unreadable line in `facts/pointers.md` or `facts/authorizations.md` no longer makes every command ask. While there is one, nothing the lists allow applies and every change outside the machine asks; local work and reads go on.
- An `allow:` line with `limit=` now adds up several amounts in one call.

What this lets through that asked before, so that you can decide whether to list it:

- A tool whose name does not say what it does. A browser's `computer` can press Send or Buy, a `sync` or a `write` can publish or spend, media generation spends credits. To have such a tool ask, list it under `say` or `ship` in its pointer.
- A change in a place other people read: a page moved into a shared space, a board a team follows. The call does not say who can see the page.
- After the session read other people's text, a change that needs no authorization goes on passing, so that text can get something written to your notes. What an `allow:` line covers still asks, as before.

To take it:

1. Nothing has to be edited. An existing mission's lists are read with the new default: what a pointer lists under `read-only`, `say` and `ship` holds as written, and so does every `allow:` and `never:` line.
2. Lines written only to stop the questions (write tools under `read-only`, an `allow:` for the owner's own notes) are no longer needed. When the agent next edits that list, it is worth taking the write tools out of `read-only`: a call listed there has its own text scanned for secrets, and one that is not listed also has the files it names scanned.

## 0.6.0 (2026-12-15)

Fixed, after an outside review of 0.5.0:

- The commit-time scan could be installed and never run, because git passes over a hook that is not executable. `init` now installs it with lines that run as they are written, where git keeps the repo's hooks, and runs the hook once to see that it works.
- Without Python, the commit hook stopped every commit. It now says the commit was not scanned and lets it through, as the plugin's own hooks step aside.
- A connector's read-only call, such as a search of the mailbox, was not scanned for secrets, and a `never:` line did not stop it. Both hold now.
- A mail address written in the text of a message counted as a recipient. It could cover a recipient the guard could not read, and it could stop a message to somebody else. `to=` now looks at where the call goes and not at what the message says.
- A file sent after a `cd` (`cd out && curl -d @notes.txt ...`) was not scanned.
- Removing the mission's `.env`, or the `private/` or `.env` of a linked work folder, did not ask.
- `acdd-settings` wrote the mission's path into a local settings file that git already tracked. It now leaves that file alone and says why. The index lists a `.env` or `private/` that git already tracks under PROBLEMS.
- The scan stopped on ordinary words: `task-update-...` read as a key, and a plain setting in `.env` (`NODE_ENV=production`, your own mail address, a `SHEET_ID`) as a secret.
- A push went through on a green check that had not run on what was pushed: a fix that was never committed, or another branch checked out. It is refused now, and the refusal says what to do.
- A pointer's host counted wherever it stood in a shell command. A local search for the name asked, and a listed link inside the data sent to some other host let the call through. A host now counts where the command could reach it, and a link to a host no pointer lists asks.
- `limit=` let any amount through in silence. It is now compared with the amount the call itself carries; a call over it asks, and so does one with no amount to read. It is still not a running total.
- On Windows, text with accents or emoji could slip past the scan or stop a guard, and `acdd-status` could stop on text the machine's code page has no letter for. Windows itself has still not been run.

New:

- `/acdd:update` looks for a newer ACDD, says what changed, takes it on the owner's yes, and reads the project's answers to the mission's reports.
- `/acdd:report` writes up a problem the mission had with ACDD itself and, on the owner's yes, sends it to the project as an issue.

To take it:

1. In every repo the mission writes to, run the lines under "The commit-time scan" in `skills/init/SKILL.md` again. They replace the copied scan, make both hook files executable, and run the hook once. Where `python3` does not run, also put the line that starts with `python3 -c` above the scan's line in `pre-commit`, as that page shows it.
2. Run `acdd-status` and look under PROBLEMS.

## 0.5.0 (2026-12-04)

The first public version.
