#!/usr/bin/env python3
"""Write a realistic sample event history for the dashboard.

Implements control C16 (event log) and principle P5 (Everything leaves
evidence) as demo data. --out is required so the real log is never touched by
accident.

Usage: python tools/demo_events.py --out /tmp/demo-events.jsonl
It is a log and nothing else, for the tests. To look at the dashboard, use
tools/demo_studio.py. A server started with this log shows the real games of studio.json
with a made-up history, and a yes given there is missing from the studio's own log.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402,F401  (it takes the `--as <role>` that a hook puts into an agent's command)

P = "pong-zero"


def build(now=None):
    now = now or datetime.now(timezone.utc)
    events = []
    t = [now - timedelta(minutes=95)]

    def ev(type, actor, summary, ticket=None, control=None, status="info",
           data=None, project=P, step=2):
        t[0] += timedelta(minutes=step, seconds=7)
        events.append({
            "ts": t[0].strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "project": project,
            "actor": actor, "type": type, "ticket": ticket, "control": control,
            "status": status, "summary": summary, "data": data or {}})

    def create(tid, title):
        ev("ticket.created", "tech-lead", "Created %s: %s" % (tid, title),
           ticket=tid, data={"title": title})

    def move(tid, actor, a, b, control=None):
        ev("ticket.moved", actor, "%s %s -> %s" % (tid, a, b), ticket=tid,
           control=control, data={"from": a, "to": b})

    ev("project.created", "system", "Project pong-zero scaffolded from godot template")
    ev("agent.started", "designer", "Drafting concept for pong-zero")
    ev("note", "designer", "Concept: deterministic two-player pong, 3 minute matches")
    ev("agent.stopped", "designer", "Concept draft finished")
    ev("gate.requested", "producer", "Concept gate: approve the pong-zero concept?",
       control="C19", status="waiting", data={"gate": "concept"})
    ev("gate.decided", "human", "Human approved: concept gate", control="C19",
       data={"gate": "concept", "decision": "approve", "note": "looks good"})
    ev("agent.started", "tech-lead", "Splitting spec into tickets")
    create("T-0001", "Paddle movement from commands")
    create("T-0002", "Ball physics in fixed-point")
    create("T-0003", "Score and match end")
    create("T-0004", "Debug overlay")
    for tid in ("T-0001", "T-0002", "T-0003"):
        move(tid, "tech-lead", "backlog", "ready", control="C1")
    ev("agent.stopped", "tech-lead", "Tickets ready")
    ev("agent.started", "builder", "Building paddle movement", ticket="T-0001")
    move("T-0001", "builder", "ready", "building")
    ev("tool.used", "builder", "Edit Assets/Sim/Pong/Paddle.cs", ticket="T-0001")
    ev("control.blocked", "builder", "Blocked edit to SimTests/PaddleTests.cs (tests are protected)",
       ticket="T-0001", control="C5", status="blocked")
    ev("tool.used", "builder", "Edit Assets/Sim/Pong/Paddle.cs", ticket="T-0001")
    ev("check.run", "builder", "Static gate: build clean, no forbidden APIs", control="C7", status="pass")
    ev("check.run", "builder", "Boot smoke: 600 ticks ok", control="C8", status="pass")
    ev("check.run", "builder", "Determinism: state hashes differ between runs", control="C9", status="fail")
    ev("note", "builder", "Found unordered iteration in state hash; fixing", ticket="T-0001")
    ev("check.run", "builder", "Determinism: identical hash x2", control="C9", status="pass")
    move("T-0001", "builder", "building", "review")
    ev("agent.stopped", "builder", "T-0001 ready for review", ticket="T-0001")
    ev("agent.started", "reviewer", "Reviewing T-0001", ticket="T-0001")
    move("T-0001", "reviewer", "review", "qa")
    ev("agent.stopped", "reviewer", "T-0001 approved")
    ev("agent.started", "qa", "Playtesting T-0001", ticket="T-0001")
    ev("bug.reported", "qa", "Paddle sticks at top wall", ticket="T-0001", status="fail",
       data={"bundle": "20261220-101500"})
    ev("bug.reproduced", "qa", "Bug reproduced by replay tape", ticket="T-0001")
    ev("bug.fixed", "builder", "Paddle clamp fixed, regression tape added", ticket="T-0001", status="pass")
    move("T-0001", "qa", "qa", "done")
    ev("agent.stopped", "qa", "T-0001 passed QA", ticket="T-0001")
    ev("agent.started", "builder", "Building ball physics", ticket="T-0002")
    move("T-0002", "builder", "ready", "building")
    move("T-0002", "builder", "building", "review")
    ev("check.run", "builder", "Static gate: build clean, no forbidden APIs", control="C7", status="pass")
    ev("check.run", "builder", "Boot smoke: 600 ticks ok", control="C8", status="pass")
    move("T-0003", "tech-lead", "ready", "blocked")
    ev("gate.requested", "producer", "Slice gate: playable slice ready for your review",
       control="C19", status="waiting", data={"gate": "slice"})
    ev("agent.started", "producer", "Preparing slice gate brief")
    return events


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write demo events to --out")
    ap.add_argument("--out", required=True, help="output JSONL path (overwritten)")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    events = build()
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("wrote %d events to %s" % (len(events), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
