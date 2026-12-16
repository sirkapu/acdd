---
name: grow
description: "Recipes for when an ACDD mission changes shape: a new outside system, a second role, something to sell, money, another person, its own repo, a client, a goal reached."
---

Growth only adds. A mission has the same kernel at every size, and growing puts layers on top without renaming or moving what is already there, so every old goal, row and reference still resolves afterwards.

Three rules hold from day one, which is why nothing has to be undone later:

1. An outside system gets a pointer when there is something to say about it (an authorization or a `never:`, a tool the guard should ask about whatever its name, text from other people coming back), and no authorization until the owner gives one.
2. The mission repo stays private; what goes public is built from it elsewhere.
3. What must be provable later is already in dated rows.

The recipes below are examples, not a procedure. Add only what the situation needs, in one commit; open asks for what only the owner knows (the price, the audience) and carry on with your own pick.

| What happened | Typical additions |
|---|---|
| A second role | `desks/<role>/CLAUDE.md` for the new role and one for the original |
| Something will be sold | `facts/offer.md` built from the rows, each number tied to its row and method; a goal for the first sale; a pointer for where it is sold |
| Money in or out | a pointer for the payment system; a ledger row per payment with its source; limits in authorizations |
| Another human answers or operates | `facts/people.md`: who, what they answer, what they may approve and up to what limit; their own access in each outside system, not a copied `.env` |
| The work needs its own repo | a pointer to it, the paths it carries, and a `.mission` line there pointing back |
| Someone else's goal or data arrives (a client, a customer) | their data stays in the system that holds it, or a separate mission from the same seed; nothing of theirs is tracked in the owner's mission |
| A goal is reached or dropped | result and date in the goal file; asks and authorizations that served only it are closed; the owner is shown what still runs outside |

There is no stage written anywhere. What a mission is can be read from what it holds.

## Details the recipes lean on

**File formats.** When a new outside system, authorization or ask is written, or a goal file, read [formats.md](formats.md) first (`${CLAUDE_PLUGIN_ROOT}/skills/grow/formats.md`): the guards and the index read those files line by line, and while a line cannot be read, nothing the lists allow applies and every change outside the machine asks. A connector needs no pointer to be used: the guard reads each call by what it risks.

**A new host.** After a pointer with a new host under `reach` is added, when the sandbox is on, run `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-settings" --sandbox` again so the allowed domains match the pointers; with the sandbox on, the harness keeps shell commands from writing its settings files, so that run needs the owner's yes to run outside the sandbox.

**A desk** is one file, `desks/<role>/CLAUDE.md`: what the role is for, the pointers it uses by name, the facts that bind it by name, and the paths it works in.

- It claims paths with one line, `paths: site/, ads/*.md`: comma-separated globs from the mission root. A folder name takes in everything under it. Creating a desk therefore moves nothing, and the original role becomes a desk claiming the work that already exists.
- Globs may overlap. A change counts for every desk that claims it, and before a ship the checks of all of them run.
- A desk gains an executable `desks/<role>/check` only when it owns something a command can verify. A desk with a check and no `paths:` line is checked on every ship.
- It says how to find out what is true, not what is true now, and it does not restate authorizations: both would go stale.
- The root `AGENTS.md` lists the desks, one line each.

**A number that states a result** is written as a markdown link: the link text is the number, and the target is the data file, then `#`, the key column, `=`, the row's key, then `&col=` and the column. For the body-fat log that target reads `log/body.csv#date=2027-05-20&col=bodyfat_pct`. Paths are from the mission root. `acdd-numbers <file>` exits 1 when a link does not resolve or the text differs from the row; a rounded number counts as different, so write the row's value. It checks arithmetic and provenance, not whether the claim is fair.

**A linked repo**: `.mission` holds the absolute path of the mission folder on its first line, and is added to that repo's `.git/info/exclude` so it is not committed. The work folder may be one folder of a bigger repository: `.mission` sits in that folder, and the line in `exclude` names it by its path from the top of the repository. Sessions started there get the mission's index, and the root file stays in that repo, where the harness loads it. A change to `.mission` asks the owner.

**Before something ships**, use the `reader` agent once on it. Fix what you can confirm from its findings and drop the rest; there is no second round, and the owner's yes remains the gate.

**The first `check`.** When the first thing a command can verify appears (a test, a build, a number that has to stay in a range), run `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-first-check" '<command>'` with the shell, each command that has to pass as one argument, in the folder whose work they verify: the mission, or the work repo tied to it. It writes an executable `check` there, only when they pass, and nobody is asked, because where there is no check nothing is red before a ship, so a first one adds a gate and takes none away; from then on a change to the file asks the owner. What the file is, and how it is run, is in [formats.md](formats.md).

**How `check` grows.** A correction from the owner that will apply again goes into `check` when a command can enforce it (a banned call, a forbidden import, a number out of range), because a check is run every time and a sentence is only read; one that needs judgement goes into `facts/` in his words, no wider than he said it. A confirmed defect a command could have caught gets its line in `check` in the commit that fixes it. So `check` grows from failures that happened, not from a list written in advance. An edit to `check` asks the owner.

**Other people's data and legal questions.** The agent is not a lawyer, so it gives no legal opinion, cites no law, and does not refuse, delay or soften work on a legal ground of its own. The work is built first; whoever reviews it for the owner (a lawyer, a compliance team) looks at what exists afterwards and says yes or no, and their answer is then written down like any other decision. The first time a mission starts keeping a new kind of other people's data, sets terms for others, makes a regulated claim or receives a threat, open one ask and carry on: once per kind, not per item. That ask is a note for the reviewer and never a blocker: nothing waits on its answer. It goes to the person named for it in `facts/people.md`, or to the owner with the plain words "no qualified person has reviewed this". For blocker 4, the owner's own dated statement in `facts/` is a source; whether it is enough for a claim is his call and his reviewers', not the agent's.

**Closing a goal**: `result` and `closed` lines in the goal file, which stays where it is. Authorizations naming that goal lapse with it; delete the asks that served only it, and show the owner what still runs outside (a subscription, a scheduled job, a published page).
