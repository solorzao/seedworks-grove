"""Concurrent appends through factory_common's fallback writer (C16, P5).

The fallback runs when tools/studio_events.py cannot be imported. It must not
lose or interleave lines either. Uses temp dirs only.
"""
import json
import multiprocessing
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))


def _worker(path, n, tag):
    os.environ["STUDIO_EVENTS"] = path
    sys.modules["studio_events"] = None  # makes the import in emit() fail
    import factory_common as fc
    for i in range(n):
        fc.emit("note", "x" * 300 + " %s-%d" % (tag, i), actor="builder",
                data={"tag": tag, "i": i, "pad": "y" * 500})


class TestFallbackAppend(unittest.TestCase):
    def test_concurrent_appends(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = str(Path(tmp.name) / "sub" / "c.jsonl")
        procs = [multiprocessing.Process(target=_worker, args=(path, 60, "p%d" % i))
                 for i in range(6)]
        for p in procs:
            p.start()
        for p in procs:
            p.join(60)
            self.assertEqual(p.exitcode, 0)
        raw = Path(path).read_bytes().split(b"\n")
        self.assertEqual(raw[-1], b"")
        lines = [l for l in raw if l]
        self.assertEqual(len(lines), 360)
        seen = {(e["data"]["tag"], e["data"]["i"])
                for e in (json.loads(l.decode("utf-8")) for l in lines)}
        self.assertEqual(len(seen), 360)

    def test_an_event_after_a_torn_line_is_not_lost(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "torn.jsonl"
        path.write_bytes(b'{"ts": "2030-01-01T00:00:00Z", "type": "no')
        p = multiprocessing.Process(target=_worker, args=(str(path), 2, "p"))
        p.start()
        p.join(60)
        self.assertEqual(p.exitcode, 0)
        raw = path.read_bytes().split(b"\n")
        self.assertEqual((raw[0], raw[-1], len(raw)), (b'{"ts": "2030-01-01T00:00:00Z", "type": "no', b"", 4))
        self.assertEqual([json.loads(line)["data"]["i"] for line in raw[1:3]], [0, 1])

    def test_a_log_that_another_program_has_open_for_a_moment_still_gets_its_line(self):
        import factory_common as fc
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "held.jsonl"
        real, refused = fc._open_append, []

        def twice_refused(p):
            if len(refused) < 2:
                refused.append(p)
                raise PermissionError(13, "The process cannot access the file")
            return real(p)

        with mock.patch.object(fc, "_open_append", twice_refused), mock.patch.object(fc.time, "sleep"):
            fc._append_line(path, b"{}\n")
        self.assertEqual(path.read_bytes(), b"{}\n")


if __name__ == "__main__":
    unittest.main()
