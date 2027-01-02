"""The studio fetches photographs of real materials, once, and only when the person has switched it on (C19): tools/photos.py.

No test uses the network. A small library on this computer answers in the shape that api.polyhaven.com is documented in, and does everything wrong that a
service, a line or a disk can do.
"""
import contextlib
import errno
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import types
import unittest
import urllib.error
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from unittest import mock

from studio_case import REPO, Base, a_run
from test_b_server import TellBase, server
from test_older import GODOTS, TICKET, write
from test_n_shell_guard import ShellCase
from test_p_page_run import PageCase
import drafts
import factory_common as fc
import godot_run
import older
import photos
import program
import records
import request_schema
import running
import star
import styles

# A true JPEG of one point. A line of text behind its first two bytes makes as many different ones of it as there are photographs.
POINT = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c231c1c2837292c"
    "30313434341f27393d38323c2e333432ffc0000b080001000101011100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffc400b51000020103030204"
    "03050504040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a"
    "535455565758595a636465666768696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7"
    "d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbfcffd9")
CALLED = {"Diffuse": "diff", "nor_gl": "nor_gl", "arm": "arm", "Displacement": "disp", "Rough": "rough"}


# A curl for the tests: it knows who vouches for the library, and asks the pretended one, whatever address it is given.
CURL = """import re, sys, urllib.error, urllib.request
*given, address = sys.argv[1:]
class Stays(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None
asked = urllib.request.Request(re.sub("^https://[a-z.]+", "%s", address), headers={"User-Agent": given[given.index("-A") + 1]})
try:
    with urllib.request.build_opener(Stays, urllib.request.ProxyHandler({})).open(asked) as answer:
        said, code = answer.read(), answer.status
except urllib.error.HTTPError as e:
    said, code = b"", e.code
sys.stdout.buffer.write(said + str(code).encode())
sys.exit(22 if code >= 400 else 0)
"""


def jpeg(text):
    said = text.encode("ascii")
    return POINT[:2] + b"\xff\xfe" + (len(said) + 2).to_bytes(2, "big") + said + POINT[2:]


subprocess_popen = subprocess.Popen  # the true one, for a test that puts another in its place


class Library(http.server.ThreadingHTTPServer):
    """A pretended library. how: {the beginning of a path: what goes wrong there, or a list of it, one for each time it is asked}."""
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Answers)
        self.address, self.how, self.asked, self.heads = "http://127.0.0.1:%d" % self.server_port, {}, [], []
        self.now, self.most, self.gate, self.ends = 0, 0, threading.Lock(), threading.Event()

    def handle_error(self, request, client_address):
        """Whoever hung up is part of the test."""

    def files(self, name):
        its = {}
        for one, short in CALLED.items():
            path = "/file/ph-assets/Textures/jpg/1k/%s/%s_%s_1k.jpg" % (name, name, short)
            data = jpeg(name + short)
            its[one] = {size: {"jpg": {"size": len(data), "md5": hashlib.md5(data).hexdigest(), "url": self.address + path},
                               "png": {"size": 9, "md5": "0" * 32, "url": self.address + path[:-3] + "png"}} for size in ("1k", "2k")}
        return its


class _Answers(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        with self.server.gate:
            self.server.asked.append(self.path)
            self.server.heads.append(dict(self.headers.items()))
            self.server.now += 1
            self.server.most = max(self.server.most, self.server.now)
            how = next((how for path, how in self.server.how.items() if self.path.startswith(path) and not re.match(r"_\d\d", self.path[len(path):])), None)  # rocky_trail is not rocky_trail_02
            if isinstance(how, list):
                how = how.pop(0) if how else None
        self.counts = True
        try:
            time.sleep(0.005)
            self.answers(how)
        finally:
            self.over()

    def over(self):
        """This request is no more under way: whoever has its last byte may ask for the next one before the thread here has ended."""
        with self.server.gate:
            self.server.now -= self.counts
            self.counts = False

    def answers(self, how):
        kind, _, rest = self.path[1:].partition("/")
        if kind == "files":
            data = self.server.files(rest)
            if callable(how):
                how = how(data)
            data = json.dumps(data).encode()
        elif kind == "info":
            data = json.dumps({"name": rest.replace("_", " ").title(), "authors": {"Somebody": "Photography", "Somebody Else": "Processing"}, "type": 1,
                               "dimensions": [2699.9995708465576, 2699.9995708465576]}).encode()
        else:
            data = jpeg(re.search(r"/([^/]+)_1k\.jpg$", self.path).group(1).replace("_nor_gl", "nor_gl").replace("_diff", "diff").replace("_arm", "arm").replace("_disp", "disp"))
        if how == "redirect":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:%d/else" % self.server.elsewhere)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if isinstance(how, int):
            self.send_response(how)
            self.send_header("Retry-After", "0")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if how == "gone":
            return self.connection.shutdown(socket.SHUT_RDWR)
        self.send_response(200)
        self.send_header("Content-Length", str(300_000_000 if how == "huge" else len(data)))
        self.end_headers()
        if how == "endless":
            while not self.server.ends.wait(0.01):
                self.wfile.write(b"x")
        elif how == "cut":
            self.wfile.write(data[:-20])
        elif how == "damaged":
            self.wfile.write(data[:-9] + bytes(9))
        elif how == "huge":
            with contextlib.suppress(OSError):
                while not self.server.ends.is_set():
                    self.wfile.write(bytes(1 << 16))
        else:
            self.wfile.write(data[:-1])
            self.over()
            self.wfile.write(data[-1:])


class Fetching(Base):
    """A studio that has the switch on, and a library that it may ask."""
    on = True

    def setUp(self):
        super().setUp()
        self.events = self.root / "log/events.jsonl"  # the two logs lie where they do in a true studio
        os.environ.pop("STUDIO_EVENTS")
        self.library = Library()
        thread = threading.Thread(target=self.library.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.library.server_close)
        self.addCleanup(self.library.shutdown)
        self.addCleanup(self.library.ends.set)
        os.environ["STUDIO_PHOTOS_FROM"] = self.library.address
        for patched in (mock.patch.object(photos, "PAUSE", 0), mock.patch.object(photos, "WAITS", 5)):
            patched.start()
            self.addCleanup(patched.stop)
        self.names = list(photos.table()["materials"])
        self.ids = {name: list(one["ids"]) for name, one in photos.table()["materials"].items()}
        if self.on:
            self.assertIsNone(running.set_photos(True))

    def fetch(self):
        self.said, self.said_before = [], getattr(self, "said", [])
        return photos.fetch(self.said.append)

    def lies(self):
        """Every file in the store, and nothing beside it that was forgotten."""
        store = self.root / ".studio/photos"
        self.assertEqual(sorted(path.name for path in store.parent.iterdir() if path.name not in ("trace.jsonl", "kept.jsonl", "sessions")), ["photos"])
        return sorted(path.relative_to(store).as_posix() for path in store.rglob("*") if path.is_file())

    def whole(self, *names):
        return sorted(["photos.json"] + [name + "/" + file for name in names for file in photos.FILES])


class WhatIsFetchedTests(Fetching):
    def test_all_of_them_come_once_and_nothing_is_asked_any_more(self):
        self.assertEqual(self.fetch(), "")
        self.assertEqual(self.lies(), self.whole(*self.names))
        its = photos.there()["rock"]
        self.assertEqual((its["id"], its["name"], its["authors"], its["metres"]), ("rock_face_03", "Rock Face 03", ["Somebody", "Somebody Else"], 2.7))
        self.assertEqual((self.root / ".studio/photos/rock/normal.jpg").read_bytes(), jpeg("rock_face_03nor_gl"))
        now = photos.state()
        self.assertEqual((now["on"], now["fetches"], now["there"], now["of"], now["why"], now["missing"]), (True, False, 19, 19, "", []))
        asked = len(self.library.asked)
        self.assertEqual(asked, 19 * 6)
        self.assertEqual((self.fetch(), len(self.library.asked)), ("", asked))

    def test_the_library_hears_the_name_of_the_program_and_of_the_photograph_and_nothing_else(self):
        self.fetch()
        self.assertEqual({tuple(sorted(head.items())) for head in self.library.heads}, {tuple(sorted({
            "Accept-Encoding": "identity", "Host": self.library.address[7:], "User-Agent": photos.table()["program"], "Connection": "close"}.items()))})
        known = "|".join(name for ids in self.ids.values() for name in ids)
        for path in self.library.asked:
            self.assertRegex(path, r"^/(?:files/(?:%s)|info/(?:%s)|file/ph-assets/Textures/jpg/1k/(%s)/\1_(?:diff|nor_gl|arm|disp)_1k\.jpg)$" % ((known,) * 3))

    def test_there_are_never_more_than_three_requests_at_a_time(self):
        self.fetch()
        self.assertEqual(self.library.most, photos.AT_ONCE)
        self.assertEqual(photos.AT_ONCE, 3)

    def test_the_table_names_only_what_the_library_has_and_the_studio_may_ask_for(self):
        its = photos.table()
        self.assertEqual(its["from"], {"name": "Poly Haven", "site": "polyhaven.com", "asks": "https://api.polyhaven.com", "files": "https://dl.polyhaven.org"})
        self.assertRegex(its["program"], r"^[A-Za-z]+/[0-9.]+$")
        self.assertEqual((sorted(its["maps"]), its["most"]["all"], its["size"]), (["arm", "colour", "height", "normal"], 120_000_000, "1k"))
        self.assertLessEqual(its["mb"] * 1e6, its["most"]["all"])
        self.assertEqual(set(self.names), set("grass path soil forest sand pebbles snow rock stone cobbles plaster tiles planks bark brick iron cloth cliffs pasture".split()))
        for name, one in its["materials"].items():
            self.assertRegex(name, r"^[a-z]+$")
            self.assertTrue(0 <= one["counts"] <= 1 and one["ids"], name)
            for photograph, metres in one["ids"].items():
                self.assertTrue(photos._ID.fullmatch(photograph) and 0 < metres <= 100, photograph)
        every = [one for ids in self.ids.values() for one in ids]
        self.assertEqual(len(every), len(set(every)))


class WhatGoesWrongTests(Fetching):
    def test_a_photograph_that_is_gone_is_replaced_by_the_next_one(self):
        self.library.how = {"/files/rock_face_03": 404, "/files/rock_boulder_dry": 400, "/files/aerial_grass_rock": 404}
        self.assertEqual(self.fetch(), "1 of them cannot be had just now: pasture.")
        self.assertEqual((photos.there()["rock"]["id"], photos.there()["rock"]["metres"]), ("mossy_rock", 3.0))
        self.assertEqual([photos.state()[one] for one in ("missing", "there", "why")], [["pasture"], 18, "1 of them cannot be had just now."])
        self.assertEqual(self.lies(), self.whole(*(name for name in self.names if name != "pasture")))
        self.assertEqual(self.library.asked.count("/files/rock_face_03"), 1)  # a no is believed

    def test_one_of_the_four_that_is_missing_or_lies_elsewhere_or_is_far_too_large_is_never_asked_for(self):
        def without(its):
            del its["arm"]
        def elsewhere(its):
            its["Diffuse"]["1k"]["jpg"]["url"] = "https://dl.polyhaven.org@evil.example/x.jpg"
        def huge(its):
            its["Diffuse"]["1k"]["jpg"]["size"] = 300_000_000
        def no_sum(its):
            its["Diffuse"]["1k"]["jpg"]["md5"] = None
        def more(its):
            its["Diffuse"]["1k"]["jpg"]["url"] += "?name=x"
        self.library.how = dict(zip(("/files/" + self.ids[name][0] for name in ("rock", "bark", "stone", "tiles", "forest")), (without, elsewhere, huge, no_sum, more)))
        self.assertEqual(self.fetch(), "")
        for name in ("rock", "bark", "stone", "tiles", "forest"):
            self.assertEqual(photos.there()[name]["id"], self.ids[name][1])
            self.assertFalse([path for path in self.library.asked if path.startswith("/file/") and self.ids[name][0] + "/" in path], name)

    def test_one_without_a_height_is_taken_as_it_is(self):
        self.library.how = {"/files/rock_face_03": lambda its: its.pop("Displacement") and None}
        self.assertEqual(self.fetch(), "")
        self.assertEqual((photos.there()["rock"]["id"], sorted(path.name for path in (photos.store() / "rock").iterdir())), ("rock_face_03", ["arm.jpg", "colour.jpg", "normal.jpg"]))
        (self.game / "Assets/Photos/rock").mkdir(parents=True)
        (self.game / "Assets/Photos/rock/height.jpg").write_bytes(b"of another one")
        photos.lay(self.game, ["rock"])
        self.assertEqual(sorted(path.name for path in (self.game / "Assets/Photos/rock").iterdir()), ["arm.jpg", "colour.jpg", "normal.jpg"])

    def test_a_computer_that_cannot_tell_who_answers_fetches_nothing_and_says_so_once(self):
        """Behind some firms' own gate Python trusts nobody. The Python from python.org trusts nobody on a Mac either, and takes the system's own list there."""
        for curl in (FileNotFoundError(2, "No such file"), lambda words, **how: subprocess_popen([sys.executable, "-c", "import sys; sys.stdout.write('000'); sys.exit(60)"], **how)):  # it trusts nobody either
            self.asked = []
            with self.trusts_nobody(), mock.patch.object(subprocess, "Popen", side_effect=curl):
                self.assertEqual(self.fetch(), "This computer cannot tell whether it is really polyhaven.com that answers.")
            self.assertLessEqual(len(self.asked), photos.AT_ONCE)
            self.assertEqual((photos.state()["why"], self.lies()), ("This computer cannot tell whether it is really polyhaven.com that answers.", ["photos.json"]))
        for knows, loads in ((0, ["/etc/ssl/cert.pem"]), (140, [])):
            took = []
            context = types.SimpleNamespace(cert_store_stats=lambda knows=knows: {"x509_ca": knows}, load_verify_locations=took.append)
            with mock.patch.object(ssl, "create_default_context", lambda context=context: context), mock.patch.object(os.path, "isfile", lambda _: True):
                self.assertIs(photos._trusts(), context)
            self.assertEqual(took, loads)

    def trusts_nobody(self):
        """Python as it is where a program that looks for viruses signs every https page itself. What it was asked for lands in self.asked."""
        def no(request, timeout):
            self.asked.append(request.full_url)
            raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed: Basic Constraints of CA cert not marked critical"))
        return mock.patch.object(photos, "_opener", lambda: types.SimpleNamespace(open=no))

    def test_where_python_knows_nobody_the_computers_own_curl_asks_in_the_same_way(self):
        """It was "polyhaven.com does not answer" for ever there, and Godot itself had come on the same computer, by curl."""
        its, address, self.asked, asked = photos.table(), self.library.address, [], []
        its["materials"] = {name: its["materials"][name] for name in ("rock", "bark", "sand")}
        self.library.address = "https://dl.polyhaven.org"
        self.library.how = {"/files/rock_face_03": 404, "/files/pine_bark": "redirect", "/files/coast_sand_03": [503]}
        self.library.elsewhere = 9

        def curl(words, **how):
            asked.append(words)
            return subprocess_popen([sys.executable, "-c", CURL % address, *words[1:]], **how)
        with self.trusts_nobody(), mock.patch.dict(os.environ), mock.patch.object(photos, "table", return_value=its), mock.patch.object(subprocess, "Popen", curl):
            del os.environ["STUDIO_PHOTOS_FROM"]
            self.assertEqual(self.fetch(), "")
            self.assertEqual({name: one["id"] for name, one in photos.there().items()}, {"rock": "rock_boulder_dry", "bark": "bark_brown_02", "sand": "coast_sand_03"})
        self.assertEqual((photos.store() / "rock/arm.jpg").read_bytes(), jpeg("rock_boulder_dryarm"))
        self.assertEqual({head["User-Agent"] for head in self.library.heads}, {its["program"]})
        self.assertEqual(sorted(self.asked), sorted(words[-1] for words in asked))
        for words in asked:
            self.assertRegex(words[-1], r"^https://(api\.polyhaven\.com|dl\.polyhaven\.org)/")
            self.assertEqual((Path(words[0]).stem, words[1], words[words.index("--proto") + 1]), ("curl", "-q", "=https"))
            self.assertLessEqual(int(words[words.index("--max-filesize") + 1]), its["most"]["one"])
            self.assertFalse({"-L", "--location", "-k", "--insecure", "--ssl-no-revoke"} & set(words) or [one for one in words if re.match(r"-[a-zA-Z]*[Lk]", one)], words)

    def test_one_broken_certificate_in_the_store_of_windows_does_not_end_the_fetch(self):
        """Python 3.11 and 3.12 read none of them then. It came out of every try, and the page said "It was cut off." a minute later."""
        with mock.patch.object(ssl, "create_default_context", side_effect=ssl.SSLError("[ASN1: NOT_ENOUGH_DATA] not enough data")):
            context = photos._trusts()
            self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))
            self.assertEqual((self.fetch(), photos.state()["there"]), ("", 19))

    def test_a_folder_that_another_program_holds_is_waited_for_and_then_left_out_alone(self):
        """One that looks for viruses opens what was just written, and Windows renames no folder in which something is open. That ended the whole fetch."""
        real, until = os.replace, {}

        def held(away, to):
            name, now = Path(to).name, time.monotonic()
            if name in ("rock", photos.FILE) and now < until.setdefault(name, now + 1) or name == "bark" and not lets_go:
                raise PermissionError(13, "Access is denied")
            return real(away, to)
        for lets_go in (False, True):
            with mock.patch.object(os, "replace", held), mock.patch.object(photos, "HELD", 3):
                self.assertEqual(self.fetch(), "" if lets_go else "1 of them cannot be had just now: bark.")
            self.assertEqual([photos.state()[one] for one in ("there", "missing", "why")], [19, [], ""] if lets_go else [18, ["bark"], "1 of them cannot be had just now."])
            self.assertEqual(self.lies(), self.whole(*(name for name in self.names if lets_go or name != "bark")))
        self.assertIn("PROBLEM: bark: it cannot be put into its place (Access is denied)", "\n".join(self.said_before))

    def test_a_slow_answer_is_asked_for_once_more_and_never_leads_to_another_photograph(self):
        """Which photograph a person gets must not hang on how busy their computer is: a late one is missing for now, and "Fetch the rest" brings the same one."""
        self.library.how = {"/files/rocky_trail": "endless", "/files/rock_face_03": ["endless"]}
        with mock.patch.object(photos, "ONE", 2):
            self.assertEqual(self.fetch(), "1 of them cannot be had just now: path.")
        self.assertEqual((self.library.asked.count("/files/rocky_trail"), self.library.asked.count("/files/rocky_trail_02"), photos.there()["rock"]["id"]), (2, 0, "rock_face_03"))
        self.library.how = {}
        self.assertEqual((self.fetch(), photos.there()["path"]["id"]), ("", "rocky_trail"))

    def test_a_redirect_is_not_followed(self):
        other = Library()
        threading.Thread(target=other.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        self.library.elsewhere = other.server_port
        self.library.how = {"/files/rock_face_03": "redirect", "/file/ph-assets/Textures/jpg/1k/pine_bark/": "redirect"}
        self.assertEqual(self.fetch(), "")
        self.assertEqual((photos.there()["rock"]["id"], photos.there()["bark"]["id"], other.asked), ("rock_boulder_dry", "bark_brown_02", []))

    def test_a_picture_that_came_damaged_is_fetched_once_more_and_then_another_one_is_taken(self):
        of = "/file/ph-assets/Textures/jpg/1k/"
        self.library.how = {of + "rock_face_03/rock_face_03_arm": ["damaged"], of + "pine_bark/pine_bark_arm": "damaged", of + "stone_wall/stone_wall_diff": ["cut"],
                            of + "roof_09/roof_09_diff": [500], of + "sparse_grass/sparse_grass_diff": ["gone"], of + "snow_02/snow_02_diff": [429]}
        self.assertEqual(self.fetch(), "")
        self.assertEqual([photos.there()[name]["id"] for name in ("rock", "bark", "stone", "tiles", "grass", "snow")],
                         ["rock_face_03", "bark_brown_02", "stone_wall", "roof_09", "sparse_grass", "snow_02"])
        self.assertEqual(self.library.asked.count(of + "pine_bark/pine_bark_arm_1k.jpg"), 2)

    def test_what_is_far_larger_than_it_should_be_is_not_read_and_what_never_ends_is_left(self):
        of = "/file/ph-assets/Textures/jpg/1k/"
        self.library.how = {of + "rock_face_03/": "huge", "/files/pine_bark": "endless", "/info/stone_wall": "huge"}
        began = time.monotonic()
        with mock.patch.object(photos, "ONE", 2):
            self.assertEqual(self.fetch(), "1 of them cannot be had just now: bark.")
        self.assertLess(time.monotonic() - began, 60)
        self.assertEqual((photos.there()["rock"]["id"], photos.state()["missing"]), ("rock_boulder_dry", ["bark"]))
        self.assertEqual(photos.there()["stone"]["name"], "stone_wall")  # nobody could say its name, and it is as good without

    def test_a_page_in_the_place_of_a_photograph_is_none_even_with_the_right_sum(self):
        page = b"<html>Please log in</html>"

        def a_page(its):
            its["Diffuse"]["1k"]["jpg"].update(size=len(page), md5=hashlib.md5(page).hexdigest())
        self.library.how = {"/files/rock_face_03": a_page}
        with mock.patch(__name__ + ".jpeg", side_effect=lambda text, real=jpeg: page if text == "rock_face_03diff" else real(text)):
            self.assertEqual(self.fetch(), "")
        self.assertEqual(photos.there()["rock"]["id"], "rock_boulder_dry")

    def test_when_nobody_answers_it_stops_after_a_few_and_says_so(self):
        for how in (500, "gone"):
            self.library.how, self.library.asked = {"/": how}, []
            self.assertEqual(self.fetch(), "polyhaven.com does not answer.")
            self.assertLessEqual(len(self.library.asked), 2 * 2 * photos.AT_ONCE)
            self.assertEqual((self.lies(), photos.state()["why"], photos.state()["fetches"]), (["photos.json"], "polyhaven.com does not answer.", False))
        self.library.how = {}
        self.assertEqual((self.fetch(), photos.state()["there"], photos.state()["why"]), ("", 19, ""))

    def test_without_any_network_it_says_the_same(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        os.environ["STUDIO_PHOTOS_FROM"] = "http://127.0.0.1:%d" % port
        self.assertEqual(self.fetch(), "polyhaven.com does not answer.")

    def test_what_was_cut_off_goes_on_where_it_was_and_half_a_material_counts_for_nothing(self):
        self.fetch()
        store = self.root / ".studio/photos"
        (store / "rock/arm.jpg").unlink()
        (store / "bark/arm.jpg").write_bytes(b"\xff\xd8\xff")
        (store / ".new-tiles").mkdir()
        (store / ".new-tiles/colour.jpg").write_bytes(b"half")
        shutil.rmtree(store / "stone")
        notes = json.loads((store / "photos.json").read_text(encoding="utf-8"))
        notes["materials"]["tiles"] = "?"
        (store / "photos.json").write_text(json.dumps(dict(notes, ended="")), encoding="utf-8")
        with mock.patch.object(running, "age", return_value=1e9):
            self.assertEqual((photos.state()["there"], photos.state()["why"]), (15, photos.CUT))
        self.library.asked = []
        self.assertEqual((self.fetch(), self.lies()), ("", self.whole(*self.names)))
        self.assertEqual(sorted(path[7:] for path in self.library.asked if path.startswith("/files/")), ["pine_bark", "rock_face_03", "roof_09", "stone_wall"])
        (store / "photos.json").write_text("{", encoding="utf-8")
        self.assertEqual((photos.state()["there"], self.fetch(), photos.state()["there"]), (0, "", 19))

    def test_a_full_disk_leaves_nothing_half_and_says_so(self):
        real, files = Path.write_bytes, []

        def full(path, data):
            if path.suffix == ".jpg":
                files.append(path)
                if len(files) > 30:
                    real(path, data[:9])
                    raise OSError(errno.ENOSPC, "No space left on device")
            return real(path, data)
        with mock.patch.object(Path, "write_bytes", full):
            self.assertEqual(self.fetch(), "There is no room left on this computer.")
        have = photos.there()
        self.assertTrue(0 < len(have) < 19)
        self.assertEqual(self.lies(), self.whole(*have))
        with mock.patch.object(shutil, "disk_usage", return_value=mock.Mock(free=1e8)):
            self.library.asked = []
            self.assertEqual((self.fetch(), self.library.asked), ("There is not enough room left on this computer.", []))
        self.assertEqual(self.fetch(), "")

    def test_it_is_never_more_than_was_said(self):
        its = photos.table()
        its["most"] = {"all": len(jpeg("x" * 20)) * 4 * 5, "one": 8_000_000}
        with mock.patch.object(photos, "table", return_value=its):
            self.assertRegex(self.fetch(), r"^1\d of them cannot be had just now: ")
        self.assertLessEqual(sum(path.stat().st_size for path in (self.root / ".studio/photos").rglob("*.jpg")), its["most"]["all"])

    def test_two_that_fetch_at_the_same_time_fetch_it_once(self):
        said = []
        two = [threading.Thread(target=lambda: said.append(photos.fetch(lambda _: None))) for _ in range(2)]
        for one in two:
            one.start()
        for one in two:
            one.join()
        self.assertEqual((said, len(self.library.asked), self.lies()), (["", ""], 19 * 6, self.whole(*self.names)))
        with records.locked(photos.store()), mock.patch.object(photos, "TURN", 0.05):
            self.assertEqual(self.fetch(), "They are being fetched already.")


class WhoMayTests(Fetching):
    on = False

    def test_while_it_is_off_nothing_is_asked_and_no_agent_switches_it_on(self):
        for role in ("", "builder", "designer"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role), self.assertRaises(photos.Refused):
                self.fetch()
        with mock.patch.dict(os.environ, STUDIO_ROLE="builder"):
            self.assertIn("for the person alone", running.set_photos(True))
        with a_run():
            self.assertIn("for the person alone", running.set_photos(True))
        fc.emit("photos.set", "x", actor="qa", data={"on": True})
        self.assertEqual((running.photos(), self.library.asked, photos.state()["on"]), (False, [], False))
        self.assertIsNone(running.set_photos(True))
        for role in ("builder", "producer"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                with self.assertRaisesRegex(photos.Refused, "for the person alone"):
                    self.fetch()
                with self.assertRaisesRegex(photos.Refused, "for the person alone"):
                    photos.drop()
        with a_run(), self.assertRaisesRegex(photos.Refused, "for the person alone"):
            self.fetch()
        self.assertEqual(self.library.asked, [])

    def test_only_this_computer_can_be_another_address(self):
        running.set_photos(True)
        for address in ("http://evil.example", "https://127.0.0.1:80", "http://127.0.0.1:80/x", "http://127.0.0.1:80@evil.example", "http://127.0.0.1.evil.example:80", "file:///tmp"):
            os.environ["STUDIO_PHOTOS_FROM"] = address
            with self.assertRaisesRegex(photos.Refused, "only be http://127.0.0.1"):
                self.fetch()

    def test_switched_off_in_the_middle_it_stops_and_what_was_fetched_goes(self):
        running.set_photos(True)
        self.library.how = {"/files/%s" % self.ids["sand"][0]: lambda its: running.set_photos(False) and None}
        began = time.monotonic()
        self.assertEqual(self.fetch(), "")
        self.assertLess(time.monotonic() - began, 40)
        self.assertLess(len(photos.there()), 19)
        self.assertEqual((photos.drop(), (self.root / ".studio/photos").exists()), ("", False))
        running.set_photos(True)
        self.library.how = {}
        self.assertEqual((self.fetch(), photos.state()["there"]), ("", 19))
        with self.assertRaisesRegex(photos.Refused, "switched on"):
            photos.drop()
        self.assertEqual(photos.state()["there"], 19)

    def test_what_another_program_has_open_stays_and_the_page_says_so_until_it_is_gone(self):
        """Windows deletes nothing that is open. It stopped at the first one, the page said "Off", and nobody tried again."""
        running.set_photos(True)
        self.fetch()
        store, real = photos.store(), os.unlink
        mine = (store / "rock/colour.jpg").stat().st_ino

        def unlink(path, *, dir_fd=None):
            if os.stat(path, **({} if dir_fd is None else {"dir_fd": dir_fd})).st_ino == mine:
                raise PermissionError(13, "The process cannot access the file because it is being used by another process")
            return real(path, **({} if dir_fd is None else {"dir_fd": dir_fd}))
        running.set_photos(False)
        with mock.patch.object(os, "unlink", unlink), mock.patch.object(photos, "HELD", 0.5), contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(photos.state()["left"], 0)  # somebody is at it
            self.assertEqual(photos.main(["drop"]), 1)
        self.assertIn("1 of them could not be deleted", said.getvalue())
        self.assertEqual([path.relative_to(store).as_posix() for path in sorted(store.rglob("*.jpg"))], ["rock/colour.jpg"])
        self.assertEqual([photos.state()[one] for one in ("on", "there", "why", "left")], [False, 0, "", 1])
        running.set_photos(True)
        with mock.patch.object(os, "unlink", unlink), mock.patch.object(photos, "HELD", 0.5):
            self.assertEqual(self.fetch(), "1 of them cannot be had just now: rock.")  # the others are not in the way
        self.assertEqual((photos.state()["there"], photos.state()["left"]), (18, 0))
        running.set_photos(False)
        with mock.patch.object(os, "unlink", unlink), mock.patch.object(photos, "HELD", 0.5):
            photos.drop()
        with mock.patch.object(fc, "on_its_own"):
            self.assertEqual((photos.state()["left"], photos.end(), photos.state()["left"]), (1, None, 0))
        self.assertEqual((photos.drop(), store.exists(), photos.state()["left"]), ("", False, 0))

    def test_the_command_says_it_in_one_screen_and_a_proxy_of_this_computer_is_used(self):
        def run(*words, **more):
            return subprocess.run([sys.executable, str(REPO / "tools/photos.py"), *words], env=dict(os.environ, PYTHONIOENCODING="utf-8", **more), capture_output=True, text=True,
                                  encoding="utf-8", timeout=120)
        no = run("fetch")
        self.assertEqual((no.returncode, no.stdout), (1, ""))
        self.assertIn("BLOCKED [C19] the photographs are switched off", no.stderr)
        self.assertIn("No photographs", run("show").stdout)
        running.set_photos(True)
        yes = run("fetch")
        self.assertEqual((yes.returncode, yes.stderr, yes.stdout.splitlines()[-1]), (0, "", "All of them are there."))
        shown = run("show", STUDIO_ROLE="builder").stdout
        self.assertIn("19 of 19", shown)
        self.assertIn("rock     Rock Face 03 (rock_face_03), 2.7 m wide", shown)
        self.assertLess(len(shown.splitlines()), 30)
        shutil.rmtree(self.root / ".studio/photos")
        # the true address, through a proxy that lets nobody through: it is asked for the two addresses, and nobody else ever hears of it
        heard = []
        with socket.create_server(("127.0.0.1", 0)) as proxy:
            def listen():
                with contextlib.suppress(OSError):
                    while True:
                        with proxy.accept()[0] as line:
                            heard.append(line.recv(4096).split(b"\r\n")[0])
                            line.sendall(b"HTTP/1.1 403 No\r\nContent-Length: 0\r\n\r\n")
            threading.Thread(target=listen, daemon=True).start()
            way = "http://127.0.0.1:%d" % proxy.getsockname()[1]
            out = run("fetch", STUDIO_PHOTOS_FROM="", HTTPS_PROXY=way, https_proxy=way, NO_PROXY="", no_proxy="")
        self.assertEqual((out.returncode, {line.rsplit(b" ", 1)[0] for line in heard}), (1, {b"CONNECT api.polyhaven.com:443"}))  # Python 3.11 says HTTP/1.0
        self.assertIn("polyhaven.com does not answer.", out.stderr)


class InAGameTests(Fetching):
    def test_a_game_gets_what_its_world_asks_for_and_a_line_for_each(self):
        self.fetch()
        game = self.game
        self.assertEqual(photos.lay(game, ["rock", "grass", "no such thing"]), ["grass", "rock"])
        self.assertEqual((game / "Assets/Photos/PHOTOS.txt").read_text(encoding="utf-8"), "grass: sparse_grass, 2.0 m, 0.6\nrock: rock_face_03, 2.7 m, 0.95\n")
        self.assertEqual(sorted(path.name for path in (game / "Assets/Photos/rock").iterdir()), sorted(photos.FILES))
        self.assertTrue((game / "Assets/Photos/.gdignore").is_file())
        self.assertEqual((game / "Assets/Photos/rock/colour.jpg").read_bytes(), jpeg("rock_face_03diff"))
        self.assertEqual(photos.lay(game, ["bark"]), ["grass", "rock", "bark"])
        self.assertEqual(len(photos.lay(self.root)), 19)
        shutil.rmtree(photos.store())
        self.assertEqual(photos.lay(game), ["grass", "rock", "bark"])
        empty = self.tmp / "other"
        empty.mkdir()
        self.assertEqual((photos.lay(empty), (empty / "Assets/Photos").exists()), ([], False))

    def real(self, look="real"):
        """The game in this look, with a kit that knows photographs."""
        write(self.game, {"Assets/STYLE.txt": look + "\n", photos.KIT: "// the kit\n", "Game.csproj": "<Project>\n  <PropertyGroup />\n</Project>\n"})
        return self.game

    def test_only_a_look_that_is_as_real_as_it_gets_has_them_and_only_while_they_are_switched_on(self):
        self.fetch()
        self.assertEqual({look: photos.wears(self.real(look)) for look in ("real", "model", "toy", "paper")}, {"real": True, "model": True, "toy": False, "paper": False})
        copy = self.tmp / "copy"
        shutil.copytree(self.game, copy)
        self.assertEqual([photos.dress(copy), photos.dress(copy, "real"), photos.dress(copy, "real")], [False, True, False])  # paper; all of them; it has some already
        self.assertEqual(len(photos._lines(copy / "Assets/Photos")), 19)
        self.assertTrue(photos.sign())
        running.set_photos(False)
        self.assertEqual((photos.wears(self.real()), photos.sign()), (False, ""))
        running.set_photos(True)
        (self.game / photos.KIT).unlink()
        self.assertEqual((photos.wears(self.game), photos.wanted_by(self.game)), (False, True))  # an older kit does not know them, and a piece of work brings the new one

    def test_the_project_builds_them_in_and_the_origins_name_the_library(self):
        self.fetch()
        game = self.real()
        photos.lay(game, ["rock"])
        photos.lay(game, ["bark"])
        project, origins = ((game / name).read_text(encoding="utf-8") for name in ("Game.csproj", "Assets/ORIGINS.txt"))
        self.assertEqual((project.count("Assets/Photos/*/*.jpg"), len(ElementTree.fromstring(project).findall("ItemGroup/EmbeddedResource")), origins.count("Poly Haven, https://polyhaven.com, CC0")), (1, 2, 1))
        self.assertEqual(program._origins(game)[1], [])
        program._strip(game)
        self.assertTrue((game / "Assets/Photos/bark/colour.jpg").is_file())
        words = program.readme(game, "Frog", "linux", "1", "godot/app_userdata/Frog")
        self.assertIn("from Poly Haven, polyhaven.com", " ".join(words.split()))
        shutil.rmtree(game / "Assets/Photos")
        self.assertNotIn("Poly Haven", program.readme(game, "Frog", "linux", "1", "godot/app_userdata/Frog"))

    def test_the_picture_of_a_builder_brings_what_its_surfaces_ask_for(self):
        self.fetch()
        game, said = self.real(), []
        godot_run._photographs(game, "Godot\n[photos] grass rock\n[photos] grass rock path nothing\nmore\n", said.append)
        self.assertEqual(list(photos._lines(game / "Assets/Photos")), ["grass", "path", "rock"])
        godot_run._photographs(game, "[photos] grass rock path\n", said.append)
        godot_run._photographs(game, "[photos] bark\r\n", said.append)
        self.assertEqual(len(said), 2)
        self.assertIn("photographs of real grass, path, rock (Assets/Photos)", said[0])
        self.assertEqual(["once more shows them" in line for line in said], [False, True])

    def test_what_a_picture_wore_goes_into_the_sketch_and_into_the_game(self):
        self.fetch()
        game, copy = self.real(), self.tmp / "sketch"
        shutil.copytree(game, copy)
        photos.note(game / ".studio/styles/scene-real-whole.webp", ["rock", "bark"])
        self.assertEqual((photos.noted(game, "scene", "real"), photos.noted(game, "scene", "model"), photos.noted(copy, "scene", "real")), (["rock", "bark"], [], []))
        with mock.patch.multiple(drafts, style_of=lambda _: ("real", True), clicked=lambda _: (Path("docs/drafts/scene.cs"), None, None), font_of=lambda *_: None):
            self.assertRegex("".join(drafts.dress(game, copy)), r"photographs that the picture wears .*: rock, bark\.")
            self.assertEqual(drafts.dress(game, copy), [])
        self.assertIn(game / "Assets/Photos/bark/arm.jpg", star._photographs(game, "scene", "real"))
        self.assertEqual((star._photographs(game, "scene", "real"), star._photographs(game, "scene", "toy")), ([], []))

    def test_a_scene_is_drawn_with_all_of_them_and_the_studios_own_examples_with_none(self):
        self.fetch()
        with mock.patch.object(photos, "KIT", "Assets/Game/Kit/Style.cs"):
            styles._lay(self.tmp / "scene", b"class Scene { }", True)
            styles._lay(self.tmp / "example", b"class Scene { }")
        self.assertEqual(len((self.tmp / "scene/Assets/Photos/PHOTOS.txt").read_text(encoding="utf-8").splitlines()), 19)
        self.assertFalse((self.tmp / "example/Assets/Photos").exists())

    def test_an_agent_puts_them_into_the_copy_of_its_ticket_alone(self):
        self.fetch()
        copy = self.root / "games/.worktrees/demo-T-0001/games/demo"
        (copy / "Assets").mkdir(parents=True)
        (self.game / "Assets").mkdir(exist_ok=True)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
            for role, ticket, game, comes in (("builder", "T-0001", self.game, 1), ("builder", "T-0002", copy, 1), ("designer", "", self.game, 1), ("builder", "T-0001", copy, 0)):
                with mock.patch.dict(os.environ, {"STUDIO_ROLE": role, "STUDIO_TICKET": ticket}):
                    self.assertEqual(photos.main(["lay", str(game), "rock"]), comes, (role, ticket, said.getvalue()))
        self.assertIn("into the copy of its ticket and nowhere else", said.getvalue())
        self.assertFalse((self.game / "Assets/Photos").exists())

    def test_only_the_builders_own_picture_brings_any_and_none_for_a_new_version_of_a_model(self):
        copy, takes = self.root / "games/.worktrees/demo-T-0001/games/demo", []
        for role, game, kind in (("builder", copy, "code"), ("builder", copy, "look"), ("qa", copy, "code"), ("human", self.game, "code"), ("builder", self.game, "code")):
            write(copy, {"tickets/T-0001.md": TICKET % ("T-0001", "building", kind, "")})
            with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}):
                takes.append(godot_run._takes_photographs(game))
        self.assertEqual(takes, [True, False, False, False, False])

    def test_another_photograph_leads_to_a_new_build_and_to_no_new_import(self):
        made = self.tmp / "made"
        write(made, {"Game.csproj": (godot_run.TEMPLATE / "Game.csproj").read_text(encoding="utf-8"), "Assets/Photos/.gdignore": "", "Assets/Photos/rock/colour.jpg": "one",
                     "Assets/Art/.gdignore": "", "Assets/Art/words.ttf": "one", "Assets/Game/a.png": "one"})
        with mock.patch.multiple(godot_run, dotnet_here=lambda _: [], _program=lambda _: []):
            def both():
                return godot_run._built_from(made), godot_run._imported_from("godot", made)
            first, new = both(), {}
            for name in ("Assets/Photos/rock/colour.jpg", "Assets/Art/words.ttf", "Assets/Game/a.png"):
                write(made, {name: "another"})
                new[name] = [a != b for a, b in zip(both(), first)]
                write(made, {name: "one"})
        self.assertEqual(list(new.values()), [[True, False], [True, True], [False, True]])

    def test_a_game_that_is_there_already_is_asked_about_them_once_and_gets_them_with_its_next_piece(self):
        self.fetch()
        game = self.real()
        write(self.root / older.TEMPLATE, {photos.KIT: "// the kit\n"})
        write(game, {"game.json": json.dumps({"slug": "demo", "title": "The lake", "engine": "godot"}),
                     **{name: (REPO / older.TEMPLATE / name).read_text(encoding="utf-8") for name in GODOTS}})
        write(self.root, {"studio.json": json.dumps({**fc.load_studio_json(), "projects": [{"slug": "demo", "path": game.as_posix()}]})})
        write(game, {"tickets/T-0001.md": TICKET % ("T-0001", "ready", "code", "")})
        with contextlib.redirect_stdout(io.StringIO()) as said:
            photos.offer()
            self.assertEqual(request_schema.load_all(game)[0], {}, "nothing was built yet, and the first piece brings them")
            write(game, {"tickets/T-0001.md": TICKET % ("T-0001", "done", "code", "")})
            photos.offer()
            photos.offer()
        asked = list(request_schema.load_all(game)[0].values())
        self.assertTrue(asked, said.getvalue())
        self.assertEqual((len(asked), asked[0]["status"], asked[0]["gives"]), (1, "draft", [photos.KIT]))
        self.assertIn("stone, wood and ground from photographs", asked[0]["goal"])
        self.assertRegex(photos.for_ticket(game, "games/x")[0], "^- builder: this game wears photographs")
        photos.lay(game, ["rock"])
        self.assertEqual((photos.for_ticket(game, "games/x"), older.WORN in older.lacks(game)), ([], False))


class TheServerTests(TellBase):
    def test_only_the_persons_click_switches_it_on_and_a_program_of_its_own_fetches(self):
        started = []
        with mock.patch.object(fc, "on_its_own", side_effect=lambda words, said, **_: started.append([str(one) for one in words][-2:])):
            self.assertEqual({k: v for k, v in self.studio()["photos"].items() if k in ("on", "fetches", "there", "of")}, {"on": False, "fetches": False, "there": 0, "of": 19})
            for headers in ({"Origin": None}, {"Origin": "http://evil.example"}):
                self.assertEqual((self.tell("run", {"do": "photos-on"}, **headers)[0], running.photos(), started), (403, False, []))
            self.assertEqual(self.tell("run", {"do": "photos-on"}), (200, {"ok": True}))
            self.assertEqual((self.studio()["photos"]["on"], self.studio()["photos"]["fetches"]), (True, True))
            self.assertEqual(self.tell("run", {"do": "photos-on"}), (200, {"ok": True}))  # "Try again"
            self.assertEqual(self.tell("run", {"do": "photos-off"}), (200, {"ok": True}))
            self.assertIs(self.studio()["photos"]["on"], False)
        tool = str(REPO / "tools/photos.py")
        self.assertEqual(started, [[tool, "fetch"], [tool, "fetch"], [tool, "drop"]])
        self.assertEqual([(e["actor"], e["control"], e["data"]) for e in fc.read_log()[0] if e["type"] == "photos.set"], [("human", "C19", {"on": True}), ("human", "C19", {"on": False})])

    def test_a_server_asks_the_library_that_the_page_names_whatever_its_starter_has_set(self):
        """STUDIO_PHOTOS_FROM is for these tests. In a server it would let any program on this computer answer in the name of Poly Haven."""
        with mock.patch.dict(os.environ, STUDIO_PHOTOS_FROM="http://127.0.0.1:99"):
            server.main(["--try"])
            self.assertNotIn("STUDIO_PHOTOS_FROM", os.environ)


class TheGuardTests(ShellCase):
    def test_no_agent_fetches_or_deletes_any_or_says_where_they_come_from(self):
        for command in ("python tools/photos.py fetch", "python tools/photos.py drop", "curl -d '{\"do\": \"photos-on\"}' http://127.0.0.1:8788/api/run",
                        "STUDIO_PHOTOS_FROM=http://127.0.0.1:99 python dashboard/server.py", "export STUDIO_PHOTOS_FROM=http://127.0.0.1:99; python tools/photos.py show",
                        "python -c \"import os, subprocess; os.environ['STUDIO_PHOTOS_FROM'] = 'http://127.0.0.1:99'; subprocess.run(['python', 'dashboard/server.py'])\""):
            for who in ("builder", "designer", "helper"):
                with self.subTest(command=command, who=who):
                    self.assertEqual(self.run_it(who, "studio", command)[0], "C19")
        self.assertEqual(self.run_it("reviewer", "studio", "grep -rn \"STUDIO_PHOTOS_FROM\" tools docs | head")[0], "through")
        for command in ("show", "lay games/pong rock", "fetch --help"):
            self.assertEqual(self.run_it("designer", "studio", "python tools/photos.py " + command)[0], "python tools/photos.py --as designer " + command)


class ThePageTests(PageCase):
    def ask(self, studios, code):
        return super().ask(studios, """for (const [one, gives] of [["getBoundingClientRect", { top: 0, bottom: 0 }], ["scrollIntoView", null]])
            if (!{}[one]) Object.defineProperty(Object.prototype, one, { value: () => gives, configurable: true, writable: true }); """ + code)

    def view(self, **its):
        return self.studio(plans={"at_once": False, "begun": []}, photos=dict({"on": False, "fetches": False, "there": 0, "of": 19, "mb": 0, "about": 50, "why": "", "missing": []}, **its))

    def test_the_line_says_how_it_stands_and_its_buttons_do_what_they_say(self):
        code = """letPhotos = { of: '' }; sent.length = 0; const d = drawn('plans'), line = find(d, 'photos/line').kids.map((k) => said([k])).join('|'), buttons = ['left', 'set', 'again', 'off'].filter((k) => find(d, 'photos/' + k)), words = said(d);
            for (const k of ['left', 'set', 'again']) if (find(d, 'photos/' + k)) find(d, 'photos/' + k).on.click({ detail: 0 });
            if (find(d, 'photos/off')) { find(d, 'photos/off').on.click({ detail: 0 }); find(d, 'photos/sure').on.click({ detail: 0 }); }
            return [line, words, buttons, sent.map(([, body]) => body.do)];"""
        off, begins, half, whole, silent, rest, more, left = self.ask([self.view(), self.view(on=True, fetches=True), self.view(on=True, fetches=True, there=7, mb=20), self.view(on=True, there=19, mb=51),
            self.view(on=True, why="polyhaven.com does not answer."), self.view(on=True, there=7, mb=20, why="There is no room left on this computer."), self.view(on=True, there=18, mb=49), self.view(left=3)], code)
        for (line, _, buttons, does), (says, has, do) in zip((off, begins, half, whole, silent, rest, more, left), (
                ("Off", ["set"], ["photos-on"]), ("Fetching: 0 of 19", ["off"], ["photos-off"]), ("Fetching: 7 of 19", ["off"], ["photos-off"]),
                ("19 photographs, 51 MB", ["off"], ["photos-off"]), ("polyhaven.com does not answer", ["again", "off"], ["photos-on", "photos-off"]),
                ("There is no room left on this computer", ["again", "off"], ["photos-on", "photos-off"]), ("18 photographs, 49 MB", ["again", "off"], ["photos-on", "photos-off"]),
                ("3 photographs could not be deleted", ["left", "set"], ["photos-off", "photos-on"]))):
            with self.subTest(says=says):
                self.assertEqual((line.split("|")[1], buttons, does), (says, has, do))
        for words in ("about 50 MB", "every game, also in one that you sell", "From Poly Haven, polyhaven.com.", "Nothing about you, your games or this computer", "your Internet address", "Fetch them"):
            self.assertIn(words, off[1])
        self.assertIn("Fetch the rest", more[1])
        self.assertIn("Try again", silent[1])
        self.assertIn("another program has them open, such as one that shows pictures. Close that program, and then delete them here.", left[1])
        old = self.studio(plans={"at_once": False, "begun": []})
        old.pop("photos", None)
        self.assertNotIn("hotograph", self.ask([old], "return said(drawn('plans'));")[0], "an older server knows nothing of it")

    def test_what_was_fetched_is_deleted_after_one_question_which_stays_while_the_page_looks_again(self):
        code = """const d = drawn('plans'); sent.length = 0; find(d, 'photos/off').on.click({ detail: 0 }); studio.awake = { how: 'off', state: '' };
            const again = drawn('plans'), words = said(again); find(again, 'photos/no').on.click({ detail: 0 }); return [words, said(drawn('plans')), sent.length];"""
        asks, back, sent = self.ask([self.view(on=True, there=19, mb=51)], code)[0]
        self.assertIn("Delete the photographs of the studio? Games that wear them keep theirs.", asks)
        self.assertIn("Switch it off", back)
        self.assertNotIn("Yes, delete them", back)
        self.assertEqual(sent, 0)

    def test_under_the_look_as_real_as_it_gets_a_line_says_how_it_stands_with_them(self):
        fields = [{"id": "look", "label": "Which one?", "help": "", "must": True, "words": "may", "now": "", "suggest": "scene", "choices": [
            {"id": "scene", "label": "The lake", "means": "A lake", "picture": "docs/drafts/scene.cs", "styles": ["toy", "real"]}]}]
        code = """post = async (route, body) => { sent.push([route, body]); return { good: true, status: 200, answer: { ok: true } }; }; sent.length = 0;
            const f = form('wait/question/demo/Q-1', %s, () => true, 'demo', null), all = [f.node], b = () => find(all, 'easel/look/photos'), shown = () => { const at = [all].flat(9).map(function go(one) {
              return one && one.kids ? /(^| )wears( |$)/.test(one.cls) ? one : one.kids.flat(9).map(go) : null; }).flat(9).filter(Boolean); return at.filter((one) => !one.hidden).map((one) => said([one])); };
            const before = shown(); find(all, 'easel/look/style-real').on.click({}); const at = shown();
            if (at.length) { b().on.click({ detail: 0 }); await new Promise((done) => setTimeout(done, 5)); } const now = () => [...shown(), b().hidden], after = now();
            const easel = (function go(one) { return !one || !one.kids ? null : one.comes ? one : one.kids.flat(9).map(go).find(Boolean); })(f.node), looks = (its) => { studio.photos = { ...studio.photos, ...its }; easel.comes(); return now(); };
            const later = [{ on: true, fetches: true, why: '' }, { fetches: false, why: 'There is no room left on this computer.' }, { on: false, why: '' }, { on: true, there: 19 }].map(looks);
            find(all, 'easel/look/style-toy').on.click({}); return [before, at, sent.map(([, body]) => body.do), after, later, shown()];""" % json.dumps(fields)
        before, at, sent, after, later, other = self.ask([self.view()], code)[0]
        self.assertEqual((before, len(at), sent, other), ([], 1, ["photos-on"], []))
        self.assertIn("more real still", at[0])
        self.assertIn("about 50 MB from polyhaven.com", at[0])
        fetches, failed, off, here = later
        self.assertEqual([hidden for _, hidden in (after, *later)], [True, True, False, False, True], "the button")
        self.assertIn("fetches them now", after[0])
        self.assertEqual((fetches, off[0]), (after, at[0]))
        self.assertTrue(failed[0].startswith("They have not come: there is no room left on this computer.Try again"), failed)
        self.assertTrue(here[0].startswith("They are here, and"), here)
        whole, silent, part = (self.ask([self.view(**its)], code)[0][1] for its in (
            dict(on=True, there=19, mb=51), dict(on=True, why="polyhaven.com does not answer."), dict(on=True, there=18, mb=49, why="1 of them cannot be had just now.")))
        self.assertEqual((whole, part), ([], []), "games wear those that are here")
        self.assertIn("They have not come: polyhaven.com does not answer.Try again", silent[0])


if __name__ == "__main__":
    unittest.main()
