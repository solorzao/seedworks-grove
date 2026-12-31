---
description: Turn a plain-words request into an approved, verifiable request record (C25, C16; P1, P6)
argument-hint: <what you want in your own words> | <R-0001 to resume>
---
Refine this request: $ARGUMENTS

Use the `refine-request` skill. If the argument is a request id, resume that request.
Otherwise treat the whole argument as the person's own words and keep them unedited. If
there is no argument, ask what they would like to change about the game, in their own words. In a run (`/run-studio`) the questions and the yes
go over the page: see "Instead of asking" there.

Stop at an approved (or rejected) request, or at a draft if the person stops answering. Do
not change code. Approve only after the human's own yes in this conversation; never decide
for them and never infer approval. Approval creates the tickets by itself
(`tools/request.py approve` runs `tickets`); never write tickets by hand here. Tell the
human which tickets were created and that the `tech-lead` agent reviews them and moves them
to ready.
