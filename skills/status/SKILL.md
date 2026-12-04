---
name: status
description: Show the ACDD index for this mission. With --live, also run the pointer proofs and the check.
disable-model-invocation: true
argument-hint: "[--live]"
---

!`"${CLAUDE_PLUGIN_ROOT}/bin/acdd-status" $ARGUMENTS`

Show the output above to the owner as is, without summarising or reordering it: it is built from the files and from git, so it is the state and not an account of it.

If nothing appears above, run `"${CLAUDE_PLUGIN_ROOT}/bin/acdd-status" $ARGUMENTS` with the shell and show what it prints. If that fails as well, say so plainly, because with no index the guards may not be running either.
