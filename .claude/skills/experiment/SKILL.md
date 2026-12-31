---
description: Answer "which values are right?" by running a few sets of a game's numbers and letting the human pick (C27, C16; P6)
argument-hint: <the question in your own words> | <E-0001 to resume>
---
Run this experiment: $ARGUMENTS

Use the `run-experiment` skill. If the argument is an experiment id, resume that experiment.
Otherwise treat the whole argument as the person's own words and keep them unedited. If
there is no argument, ask what about the way the game plays they are unsure of, in their
own words. In a run (`/run-studio`) the plan and the pick go over the page: see its items
`experiment` and `try`.

Stop at a decided (or abandoned) experiment, or wherever the person stops answering. Do not
change code, tickets or the game's values. Approve the plan only after the human's own yes
in this conversation, and record a decision only from the human's own pick and reason;
never decide for them and never infer either. A decision for a variant creates the apply
ticket by itself (`tools/experiment.py decide`); never write that ticket by hand. Tell the
human which ticket was created, that the game has not changed yet, and that the `qa` agent
(or the `tech-lead` agent) applies the pick under that ticket.
