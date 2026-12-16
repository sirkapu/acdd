# Changelog

Newest first. Each version says what changed for the owner of a mission, in plain words. Under "To take it" it lists what an agent does once the plugin's files are updated, because an update does not do those steps by itself. `/acdd:update` reads this file.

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
