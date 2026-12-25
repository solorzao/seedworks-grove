# Principles

Seven principles. Every control in CONTROLS.md names the principle it implements, and every
hook, tool, agent file and template names its control IDs and principles in its header.

## P1 Spec before code
Write down what is wanted, precisely enough to test, before anyone builds it. Tickets carry
acceptance criteria and an out-of-scope list; specs have numbered sections. Without a spec an
agent builds what it guesses, and nobody can say it is wrong.

## P2 Verification is independent
The party that builds a thing does not grade it. The builder cannot edit tests, the simulation
tests, or the docs. QA owns them. A fresh-context reviewer is the next step up.

## P3 Enforce, don't ask
A rule written in a prompt is a request. A rule written in a hook, a check or CI is a fact.
Where a rule matters, put it where it runs without anyone remembering it.

## P4 Small, reversible steps
One ticket, one branch, one worktree, a bounded number of tool calls. If a step goes wrong you
throw the branch away. Big steps hide mistakes.

## P5 Everything leaves evidence
Actions, checks and decisions are written to an append-only event log. A claim without a
trace is not accepted. The gate briefs, and what the dashboard says of gates, checks and
activity, are built from the log.

## P6 Humans judge what machines can't
Fun, direction, taste and whether to continue are human decisions, made at four gates:
concept, vertical slice, milestone, release. Machines can check that the game boots and is
deterministic. They cannot check that it is fun.

## P7 Failures improve the factory
Every bug becomes a failing replay test before it is fixed. Every lesson goes into PLAYBOOK.md.
Fixing a symptom without changing the system that let it through is half a fix.
