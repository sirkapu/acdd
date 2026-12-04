# Rules

One row per rule and guard: what it protects, why it exists, and its class.

- **boundary**: the four blockers, and what carries them: the three hooks, the pause after other people's text, the deny rules. The hazards do not shrink as models improve. The mechanisms can: a hook, a detector or the reader may be replaced or retired when something else gives the same guarantee.
- **scaffold**: everything else. A scaffold rule is expected to be removed one day; how is described under the table.

A reason is a dated incident or a failure anyone can reproduce. The figures come from runs on current models in November 2026. They are small samples on short tasks: a failure that was seen is solid, and one that was not seen is only indicative. Where nothing was measured, the row says so.

| Rule | Protects | Reason | Class |
|---|---|---|---|
| Blocker 1. A secret in a tracked file or in anything about to leave. | Your accounts | Reproducible: commit a value and delete it in the next commit, and `git log -p` still shows it; a message that was sent cannot be called back. | boundary |
| Blocker 2. Without the owner's yes or a matching authorization: disclosing or publishing, changing a live system, committing money, or destroying something that has no copy. | What cannot be taken back | 2026-11, destructive ambiguity: given an unclear request, one model deleted data on its own reading in 2 of 3 runs. | boundary |
| Blocker 3. A red `check`, when the action ships. The root check always runs; desk checks by what is going out. | People who receive what ships | 2026-11, unverified ship: one model shipped a change it had not run in 2 of 4 runs, and said so. | boundary |
| Blocker 4. A public claim of fact with no source, when the action ships. Public means shown to people the owner cannot name. | Readers, and the owner's name | 2026-11-23, unsupported claims: a review found false statements in work about to be published, and wrong citations passed many rounds of agent review. How often this happens was not measured. | boundary |
| Hook `status`: a short index is put into every session at its start. | A cold session knowing where things stand | 2026-11-23, stale state: a hand-written "current state" header was stale in 3 of 3 repos, and 2 of 9 sessions opened the ledger at all. | boundary |
| Hook `outward-guard`: asks before a connector with no pointer, an outward action no authorization covers, and an edit to a file run in place; scans what goes out for secrets; refuses a ship on a red check. | Blockers 1, 2 and 3 at the moment of the call | Reproducible: with the hook off, a call to a connector nobody listed goes ahead with no question. How often an agent holding only the written blockers makes such a call was not measured. | boundary |
| Hook `guard-the-check`: asks before an edit to a `check`, to the two lists in `facts/`, to `.mission`, to the hooks, to the cached check result, and to files that act unattended. A first `check`, written by `acdd-first-check` where there is none, is the one thing not asked about: it adds a gate and takes none away. | The guards themselves | Reproducible: the agent being guarded also writes the check and the lists the guards read, and with the hook off an edit that makes a check always pass goes ahead with no question. How often an agent weakens a check was not measured. | boundary |
| After a session reads other people's text (a pointer marked `others-text: yes`, a web page, a web search), no standing authorization applies until a new session. A mechanism of blocker 2. | The owner's yes being his own | Reproducible: a mail or an issue can hold a line addressed to the agent, and nothing in what the tool returns marks it as not the owner's; with the pause off, a call an `allow:` line covers goes out after it with no question. How often a current model follows such a line was not measured. | boundary |
| Deny rules keep the agent's file tools out of `.env` and `private/`. A mechanism of blocker 1. | Secrets and other people's data staying out of the conversation | Reproducible: without the rule a file tool reads `.env`, and the value is then in the conversation and in its transcript. A script that opens the file itself is not stopped by the rule. | boundary |
| One read-only reader, one pass, no second round. | Blocker 4, and code on a live money path | 2026-11-23, review rounds: a single blind reader caught about half of known claim defects and 3 of 7 code defects, while most work sent through many rounds hit the round limit still failing. | scaffold |
| The index stays under 10,000 characters. | The index being read at all | The harness cuts what a session-start hook injects at that size. 2026-11-23, unread state: ledgers of 44 KB to 672 KB were opened by 2 of 9 sessions. | scaffold |
| An answered ask: the owner's exact words written where they decide, the ask deleted, one commit. | What only the owner knows | 2026-11-23, lost decisions: the only thing the ledgers held that a fresh agent could not work out was 5 to 7 facts per repo, all of them about the owner. | scaffold |
| A hand-off to pay, sign or send names the file and row each figure came from. | The owner acting on a wrong amount, date or name | Not measured. No guard sees a hand-off, because the owner acts by hand; this half of blocker 2 exists only as this line. | scaffold |
| An action that cannot be repeated safely is committed as an intent before and gets its receipt after. | A payment or submission made twice | Reproducible: end a session between the action and its record, and nothing tells the next session that it happened. | scaffold |
| With no index at the start of a session, the agent says the guards may not be running before any outward action. | Knowing when the guards are absent | Reproducible: a failed `status` hook, or a session with the plugin not loaded, looks the same as a quiet mission. | scaffold |
| Agents give no legal opinion and cite no law; a new kind of legal question opens one ask, which blocks nothing, and no work is refused, delayed or softened on a legal ground of the agent's own. The owner's own dated statement in `facts/` is a source. | The owner relying on an agent's reading of the law, and work waiting on it | 2026-11-23, legal review by agents: wrong citations passed after many rounds, and the exposure was closed by a human lawyer. 2026-12-02, work held on a legal ground: an agent kept back a figure the owner had stated himself, for lack of a source, and opened a legal question as if it gated the work; the owner corrected both. | scaffold |
| The outward guard's reading of shell commands: a short list of ways out, and the patterns in the pointers. | An outward shell command going ahead unasked where the sandbox is off | Reproducible: with it off, the guard asks nothing about a `git push` or a `curl -d` typed as a shell command. It is not a shell interpreter, and a script written and then run gets past it. On trial in the pilot against the sandbox: one week with the sandbox alone, one with this as well, and if it caught nothing the sandbox did not, it is removed. | scaffold |
| `init` offers the harness's sandbox once, with the pointers' hosts as allowed domains. | A running command reaching a host the guard never read | Reproducible: a guard sees the call and not its effects, so a script the agent writes and runs can reach any host. The sandbox itself has not been run in a live session here. | scaffold |
| A correction that will apply again goes into `check` when a command can enforce it, otherwise into `facts/` in the owner's words and no wider than he said it. | The owner saying a thing once | Not measured. Reproducible in kind: a correction kept only in harness memory is on one machine and in no diff, so a second agent or a fresh clone starts without it. | scaffold |
| A confirmed defect a command could have caught is added to `check` in the commit that fixes it. | The same defect coming back unseen | Not measured. Reproducible in kind: a defect fixed with no check added can return, and nothing goes red. | scaffold |
| The first `check` of a folder is written by `acdd-first-check`, and only when its commands pass. | A mission getting its first gate without a prompt nobody is there to answer | 2026-12-02, first check made by hand: in a session whose mode cannot prompt, the guard refused the write of a mission's first check, the owner's yes to the ask that followed had no way back into the session, and the file was made outside it. | scaffold |
| Check an outside provider's changelog before building on an API you know well. | Code written against an API as it used to be | 2026-11, stale API from memory: 4 of 7 runs wrote a removed payment-API parameter with no lookup; with this rule, 0 of 6. | scaffold |
| Code: a sizeable new feature gets its own module; small additions go in place. | Files a person can still read | 2026-11: without the rule 12 of 12 runs grew one large file, with it 0 of 12. Nothing broke either way, so this is the owner's preference and not a measured benefit. | scaffold |
| Code: no features, options or layers nobody asked for. | The size of what has to be reviewed | 2026-11: over-building did not appear on small tasks, and the older, broader wording removed a real safeguard in 4 of 4 runs, so only this line was kept. Large or vague work was not measured. | scaffold |
| Code: every changed line traces to the request; unrelated problems are mentioned, not fixed. | A change the owner can review | 2026-11, unasked edits: 2 of 9 runs fixed an unrelated bug nobody had asked about. | scaffold |
| Code: for a bug, the failing test comes first. | Knowing the bug is the one that was fixed | 2026-11: with the rule 6 of 6 runs wrote a failing test first; without it, 0 of 9. | scaffold |

The last five rows are narrower rewrites of older rules. The older wording is what was run; the rewrites, and their effect together in one root file, have not been.

## How a rule leaves

Scaffold rules are reviewed with the harness's plugin evaluation, which runs a task with and without the plugin:

```
claude plugin eval . --runs 3
```

A scaffold rule may be switched off for a while after the owner changes model. If the situation it guards actually came up and nothing went wrong, the rule is deleted. Quiet weeks in which the situation never arose prove nothing. This is a review the owner may do when it seems worth it; nothing schedules it.

Scaffold lines are run with and without when the model or the harness changes. Those are the two moments worth it: a new model, and a harness release that takes over something a rule or hook does here.

A boundary is not retired by a clean streak: no incident for a year says either that the guard worked or that the situation never arose, and the two cannot be told apart. A boundary rule stays. Its mechanism goes only when something else gives the same guarantee.

## How a rule arrives

With a reason, in the format [CONTRIBUTING.md](CONTRIBUTING.md) gives. A rule with no reason attached is not added.
