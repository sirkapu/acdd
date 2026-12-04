# Autoresearch: an unattended keep-or-revert loop

A recipe, not a plugin. Nothing here is loaded by ACDD. It uses the harness's own goal and loop commands (`/goal` and `/loop` in Claude Code when this was written; `/help` lists the current ones), so there is no custom runner to maintain.

Use it when a goal has a number a command can produce and many small things to try: a prompt that scores better on a test set, a page that loads faster, a model fit with a lower error.

## The five parts

1. **One editable surface.** One file or folder the loop may change. Everything else, the metric command above all, is off limits: a loop that can edit its own judge will improve the judge.
2. **A fixed budget** per try: a time limit or a number of steps, the same every time, so that tries can be compared.
3. **One metric**: one command that prints one number. Run it by hand before the first try and record that number as the baseline.
4. **Keep or revert.** After each try, run the metric. Better than the best so far: commit. Otherwise: `git reset --hard`. The branch then only ever holds improvements.
5. **A results log**: one dated row per try, kept or not, with the number and what was tried. Write the row before the reset, in an untracked file outside the editable surface (`log/tries.csv`).

## Where it runs

In a disposable copy, so that a wrong try costs nothing outside it. The copy has to be a mission for the guards to work there. The steps are written for a clone, which is a repo and a mission of its own.

**A copy.** `git clone "<mission folder>" ../tries`, then `git remote remove origin` there, so nothing in it can push into the mission. Gitignored files do not come along, so the copy has no `.env`. Start the run with no credential that can ship in its environment either: no token that can push, publish or pay.

A worktree (`git worktree add ../tries -b tries`) differs in three ways. The harness uses the `.claude/settings.local.json` at the main checkout's root there, so the sandbox and the stop hook go in that file and hold for every session of that repo until you take them out. What the guard refuses lands in the mission's own `asks/`. And it shares the mission's git folder.

**The sandbox on.** In an attended session in the copy, ask for `acdd-settings --sandbox` (the plugin's `bin/` is on the shell tool's path); from your own terminal it is `<plugin folder>/bin/acdd-settings --sandbox`. Then commit that change in the copy before the first try, or the first `git reset --hard` undoes it. Shell commands then write inside the copy, and one that reaches a host no pointer lists is refused, not asked about, in the run below.

**`check` as a stop hook**, so the loop cannot call itself finished on red. Put this in the copy's `.claude/settings.local.json` yourself and add that path to its `.git/info/exclude`; an edit to that file by the agent asks, which unattended is a refusal.

```
{"hooks": {"Stop": [{"hooks": [
  {"type": "command", "command": "\"${CLAUDE_PROJECT_DIR}\"/check >&2 || exit 2"}
]}]}}
```

A stop hook ending in exit code 2 keeps the agent working and hands it what the check printed. After eight such blocks in a row with no tool call between them, the harness lets the turn end.

**A cap, and only the calls the loop needs.** A `claude -p` run with no permission mode set refuses every call that needs approval. `--permission-mode dontAsk` does the same except for what `--allowedTools` lists: here file edits, the metric and the three git commands. Keep the shell as a whole, and anything that pushes, off that list. `--max-turns` and `--max-budget-usd` work in print mode only; the second stops at an estimated spend, the harness's estimate and not your bill.

```
ACDD_UNATTENDED=1 claude -p --max-turns 200 --permission-mode dontAsk --allowedTools "Edit,Bash(<metric command>),Bash(git add *),Bash(git commit *),Bash(git reset --hard)" "/goal <metric command> prints under <target>, or stop after 40 tries"
```

**Results are brought back by you or by an attended session**: read the log and the kept commits, `git fetch ../tries` from the mission, merge what you want, delete the copy.

## Setting it up

- State the goal as the goal command takes it: the metric command, the direction, and when to stop (a target, a number of tries, or no gain in the last N).
- Put the five parts in the prompt, in your own words. One try per turn keeps each one inside its budget.
- In the mission, the goal file's `know:` line names the same command or the log's column, so the index shows the latest number.

## What ACDD does during the run

- The outward guard treats a session in `dontAsk` or `bypassPermissions` mode, or one started with `ACDD_UNATTENDED=1`, as unattended: where it would ask, it refuses and opens an ask file, found in the copy's `asks/` afterwards (in a worktree, the mission's).
- If the metric command is the mission's `check`, an edit to it is refused in the same way.

## Limits

- The settings block, the flags, the permission mode and where the local settings file is kept are as the harness documentation gives them; this recipe has not been run end to end here. `/status` in the copy lists the settings files a session loaded.
- Plan limits interrupt long runs. The log and the commits let the next session carry on from the best try so far.
- Whether your provider's terms allow unattended use on a subscription is yours to check before the first run.
- One metric is easy to overfit. Read the kept changes before relying on them; the reader agent can take one pass over the final diff.
- A noisy metric keeps lucky tries. If two runs of the same code differ by more than the gains you see, average several runs or raise the bar for keeping.
