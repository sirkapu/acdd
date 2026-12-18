# File formats

The index and the guards read these files. A line they cannot read is reported at session start under PROBLEMS, and while one of the first two holds an unreadable line, nothing they allow applies and every change outside the machine asks, until it is fixed. After writing or changing one, run `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-status"` with the shell and fix whatever it lists under PROBLEMS.

An edit to `facts/pointers.md` or `facts/authorizations.md` asks the owner, since the agent being guarded is also the one writing the lists. That is expected: say what the new line is for and let the owner confirm.

**`facts/pointers.md`**: one `## <name>` heading per outside system, then `key: value` lines. A connector needs a pointer only when there is something to say about it: an authorization or a `never:`, a tool the guard should ask about whatever its name, or text from other people coming back. Only `what` is needed on day one; the rest is filled in when it exists. Lists are comma-separated. Unknown keys are kept and ignored.

```
## mail
what: the owner's mailbox, through the mail connector
reach: tool:mcp__mail__*, host:smtp.example.com
read-only: tool:mcp__mail__search*, tool:mcp__mail__get*
say: tool:mcp__mail__send*
ship:
secret: connector sign-in
proof:
run-in-place:
unattended:
others-text: yes
```

- Pattern kinds: `tool:` is a glob on the tool name, `host:` a host name found in a URL or in a shell command that could reach it (a command that only works on local files, such as `grep`, `cat` or `git commit`, does not reach a host it names), `cmd:` the first words of a shell command (`cmd:gh release`).
- `say` is a private message to a named person, or a push to a private branch nobody deploys from. `ship` is anything that publishes to people the owner cannot name, deploys, releases or pays. The split is by where it lands and what it sets off.
- A shell command that matches `reach` and none of `read-only`, `say`, `ship` is treated as `say`.
- A connector call is read by what it risks, with a pointer or with none. It asks when other people will see it (`send`, `reply`, `comment`, `invite`, `share`), when it goes public (`publish`, `deploy`, `release`), when it moves money (`pay`, `buy`, `charge`, `refund`, an ad campaign), when it deletes or cancels, and when it is a shell behind a connector. A call whose name says it only looks passes, and so does any other change, such as creating or updating a page; what it carries is still scanned for secrets, and a `never:` still refuses it.
- That reading goes by the words of the tool's name and a few keys of its input: a recipient, a mark that makes something public or sends it to the trash, an `action:`. Where a name says nothing or the wrong thing (a browser's `computer`, a `sync`, a `write` that spends), list the tool under `say` or `ship` and it asks whatever its name; list one that asks where it need not under `read-only` and it passes. The pointer's own lists always win over the reading.
- An `allow:` line with `to=` or `limit=` for a connector call keeps its hold: the call is weighed against that line even when its name would let it pass.
- A `cmd:` line under `read-only` covers its first words only, so the guard still treats the same command as `say` when it carries a body or a changing method (`curl` with `-d` or `-X DELETE`, `gh api` with `-f`, `--input` or `--method PATCH`): what it sends is then scanned and needs an authorization.
- `secret` says where the secret lives, not what it is. `proof` is a command that shows the system is alive. `run-in-place` and `unattended` are globs of tracked files that act on the system: a script a scheduler runs, a release workflow.
- `others-text` is `yes` when the system returns text written by people the owner cannot name: an inbox, a public issue tracker, a review page. Such text can be written to steer the agent and no hook can tell it from the owner's words, so after a session calls that pointer, or fetches or searches the web, standing authorizations stop applying until a new session, and an action that would have passed on one asks. A change that needs no authorization goes on passing. Leave the line out, or write `no`, for a system only the owner writes to.
- The credential a pointer uses is the narrowest the system issues: read-only where the work only reads, one repo instead of the account, a spending cap set at the provider. A cap the provider enforces beats a limit written here, because it holds even when every guard is wrong.
- A system only the owner operates, such as his banking app, is a fact, not a pointer.

**`facts/authorizations.md`**: entries separated by blank lines. Each is the owner's sentence in quotes with its date, on a line starting with `> `, and under it the lines a guard can match.

```
> "Scheduling replies to recruiters who already wrote to me are fine." (2026-11-25)
allow: mail tool:mcp__mail__send* to=*@recruiter.example goal=2026-11-25-new-job until=2027-02-25
never: mail tool:mcp__mail__send* to=*@current-employer.example
```

- A line is `allow:` or `never:`, then the pointer name, one pattern, and any of `to=`, `limit=`, `until=`, `goal=`.
- A sentence with no `allow:` or `never:` line under it is guidance, and the guard still asks.
- A `never:` line is applied before any `allow:` and does not lapse. It refuses a read-only call too.
- `to=` is compared with the addresses that say where the call goes: every one in it except the sender's and those written in the message's own text (`body`, `subject`, `text` and the like). Each of them has to match, and a call with no address to compare asks.
- `goal=` names the goal file without `.md`; the line lapses when that goal closes. `until=` is a date.
- `limit=` is compared with the amount the call itself carries: a number under a key such as `amount`, `total` or `price`, in the call's own unit. A call over it asks, and so does a call with no amount the guard can read, which is every shell command. It is not a running total: the guard cannot add up what was spent before, so the cap that holds over time is the one set at the provider.
- An `allow:` removes the prompt and nothing else. The secret scan still runs, and so do the checks when the action ships.
- No `allow:` is applied in a session that has read other people's text (a pointer with `others-text: yes`, a web page, a web search). A `never:` still refuses.
- With nothing authorized yet the file holds a title line and nothing else.

**`goals/<date>-<slug>.md`**: `key: value` lines; other lines are left alone as the owner's words. A block between two `---` lines at the very top may hold keys for another reader; those count only where the lines below it do not have them. A `CLAUDE.md`, `AGENTS.md`, `CONTEXT.md`, `README.md`, `index.md` or `log.md` in `goals/`, `asks/` or `facts/` is not read as a goal, an ask or a fact. The two lists above take no such block: a line hidden in one would silently not apply.

```
target: body fat at 15%
deadline: 2027-05-25
know: data log/body.csv bodyfat_pct
```

- `target` is the outcome, not the activity. `deadline` is a date.
- `know` is one of `data <path> <column>` (the file and column that decide it), `cmd <command>` (passes or fails), or `owner` (it closes on the owner's word). If none of the three fits, it is a question and belongs in `asks/`.
- Optional: `stop`, a limit on one approach, set by the owner. Reaching it ends that approach, leaves a `DEBT:` marker where the work stopped, saying what would remove it, and opens an ask; work that is not blocked carries on.
- Optional: `only-i-know`, for decisions already made and what is not to be touched.
- When the goal closes, add `result` and `closed` (a date) and leave the file where it is.
- A data file is a CSV whose first row names the columns. Each row carries its measurement date and how it was measured, since the latest measurement is the one with the latest date, not the last line.

**`asks/<date>-<slug>.md`**: one open question.

```
question: Train at a gym or at home?
options: a gym near work, at home with dumbbells
pick: at home with dumbbells
if-silent: I plan home sessions and we look again at the first weigh-in
answers: owner
goal: 2026-11-25-body-fat-15
date: 2026-11-26
blocker: no
```

- `pick` is the agent's own choice, and work goes on with it. `blocker: yes` is for a question that touches one of the four blockers, which is the one case where work waits.
- `answers` defaults to `owner`. An ask addressed to someone else waits on the owner to send it.

**`check`**: an executable file that exits 0 when everything it verifies holds, and with anything else when something does not. Its name has no ending. It sits at the top of the folder whose work it verifies: the mission, or the work repo tied to it by `.mission`. A desk's own is `desks/<role>/check`.

- It is run from the top of that folder, with no input and its output dropped: only pass or fail is used. A file that is not executable is run with `sh`.
- Before a ship the hook gives all the checks about 45 seconds together. `acdd-status --live` runs the check at the top of a folder, not a desk's, and gives it 120; a check there that is too slow for the hook passes on the result `--live` recorded that day, for the same commits with nothing changed since. A desk's check has no such fallback, so it has to fit in the hook's time.
- The first one is written by `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-first-check" '<command>' ['<command>' ...]`, run with the shell: one argument for each command that has to pass. It writes the file only when the commands pass, and never changes one that is there.
- Every command in it runs each time, so a red check shows everything that is wrong.
- A change to a check asks the owner, because the file decides what may ship. A desk's first check is written by hand and asks as well.

**Intent and receipt** are lines in commit messages. Before an action that cannot be repeated safely, a commit whose message has `Intent: <pointer> <action>` along with the owner's words. After it, a commit with `Receipt-for: <short sha of that commit> <what the outside system returned>`. The index lists an intent with no receipt first, so the next session looks in the outside system before anything is tried again.

**A `DEBT:` marker** is a line or a comment holding `DEBT:`, placed where the shortfall is. It says what would remove it, not why leaving it is fine: a marker that argues is an excuse the next agent copies. The index counts the marked lines in tracked files, and a count that only rises is a finding.
