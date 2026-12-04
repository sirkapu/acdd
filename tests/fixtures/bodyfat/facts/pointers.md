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
