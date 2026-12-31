# For an agent that is not Claude Code

This studio works in Claude Code and nowhere else. The guards that keep its agents to the rules are hooks of Claude Code, and
`/run-studio`, `/new-game` and the others are its commands. In you none of them runs. So the tools of the studio make no game, make
no copy for a ticket and write down no decision when you ask for it, and nobody else would hold you to the rules.

What you can do for the person:

1. Get it running: steps 1 to 4 under "Get it running" in [README.md](README.md). When you work in a sandbox, step 2 needs github.com,
   the first run of step 3 needs nuget.org, and the game and the page have to open on the person's own screen.
2. Then say how it goes on: they start Claude Code in this folder, in the mode Auto, and type `/run-studio`. Claude Code needs a
   plan that is paid for (https://claude.com/claude-code).

Make no game here by hand, and change nothing in `games/`, `log/`, `hooks/` or `.claude/`.
