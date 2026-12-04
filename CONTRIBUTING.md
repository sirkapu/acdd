# Contributing

ACDD is kept small on purpose. An earlier version grew to a 45 KB seed that sessions did not read, and the brake on that happening again is this page.

## A new rule needs a reason

A rule, a guard or a line in the seed is added only with one of these:

- **a dated incident**: something that went wrong in real use, or
- **a failure anyone can reproduce**: the steps, and what happens without the rule.

"It seems safer" is not a reason, because every rule costs context on every turn and some of the older ones were measured doing harm.

An incident is written as one line: the date, the failure class, one sentence. It carries no name of a person, product, repo or company, and no number that could identify one, so that a public page never points at anybody.

```
2026-11-23, stale state: a hand-written status header was out of date in 3 of 3 repos.
```

A proposal for a rule then has four parts, which become its row in [RULES.md](RULES.md):

1. The rule, in one short sentence that carries its reason. Plain wording works better than capitals; something with no exception belongs in a guard, not in prose.
2. What it protects.
3. The reason, in the format above.
4. Its class. `boundary` is for the four blockers and the hooks that carry them; anything else is `scaffold` and is expected to be removed once it stops earning its place.

Removing a rule is as welcome as adding one. RULES.md says how: the situation the rule guards came up without it, and nothing went wrong. Scaffold lines are run with and without when the model or the harness changes. A boundary is not retired by a clean streak: no incident for a year says either that the guard worked or that the situation never arose, and the two cannot be told apart.

## What stays out

- Playbooks for a domain. ACDD holds structure; how to lose weight or write a thesis is the model's job.
- State written by hand: a phase, a stage, a status line.
- A ritual with no executor, such as a review nobody is made to run.
- Structure before it is needed: an empty folder, a check with nothing to check.
- Legal or compliance work by agents.
- Names of model versions. Models change faster than this repo should.
- Anything private. `tests/fixtures/private-names.txt` is a local, untracked list, one name per line; the tests fail when a shipped file holds any of them, so put your own names there before you commit.

## Code

- Python 3.9 or later, standard library only, in code and in tests. The plugin is installed by people who then read what it runs, and a dependency is more for them to read.
- `tests/run.sh` runs every test and has to pass. A change in behaviour starts with a test that fails.
- `claude plugin validate . --strict` has to pass.
- Paths may hold spaces; scripts and tests are written for a mission at such a path.
- The two guards fail closed and `acdd-status` never blocks. A change that weakens either needs its own reason.
- `SEED.md` stays at or under 2,048 bytes and the index under 10,000 characters. Both are tested.
- `bin/acdd-scan` imports nothing from `lib/`, since `init` copies that one file into missions.
- A new file in `bin/` or a new hook gets its line in the README under "What the plugin runs". That is tested too, because people are told to read that list before installing.
