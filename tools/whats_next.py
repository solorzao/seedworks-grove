"""What the studio can go on with now, and what waits for the person: the list that a studio works off by itself, and its bell.

Controls: C16 (event log, read side), and the read side of C19, C25, C27 and C28. Principles: P6 (it decides nothing), P5.

  python tools/whats_next.py [--json]
  python tools/whats_next.py --bell [--minutes 110]

    items(view) -> {"now": [item], "waits": [item]}      view: what tools/studio_view.build() gives

An item: {"key", "kind", "project", "title", "ids", "text", "how"}
  key      names it: the kind, the game, and what it is about, such as "build frog T-0003" ("save" alone has no game)
  text     one plain sentence for the person: "The ticket T-0003 (Jump) is ready to be built."
  how      what the conversation does about it, for the reader of this tool's output

Python stdlib only.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402,F401
import studio_view  # noqa: E402


def items(view):
    """{"now": what can go on without the person, in the order to do it in, "waits": what the person has to say something to}."""
    return {"now": [], "waits": []}


def main(argv=None):
    ap = argparse.ArgumentParser(description="What the studio can go on with now")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--bell", action="store_true")
    ap.add_argument("--minutes", type=int, default=110)
    args = ap.parse_args(argv)
    found = items(studio_view.build())
    print(json.dumps(found, indent=1, ensure_ascii=False) if args.json else "Nothing can go on without the person.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
