import json
import shutil
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from engine25d.web import Handler, WebEditor


class WebEditorTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        location = Path(directory.name)
        self.source = location / "scene.json"
        self.source.write_text(json.dumps({
            "width": 90, "height": 70, "duration": 1, "fps": 10,
            "layers": [{"type": "text", "id": "word", "text": "Oi", "size": 22}],
            "clips": {"entrar": {"duration": 0.4, "tracks": {"alvo": {"x": 14}}}},
            "events": [{"frame": 2, "play": {"clip": "entrar", "bind": {"alvo": "word"}}}],
        }), encoding="utf-8")
        self.editor = WebEditor(self.source, location, projects=location / "workspace")
        self.addCleanup(self.editor.executor.shutdown, wait=True, cancel_futures=True)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.editor = self.editor
        self.addCleanup(self.server.server_close)
        worker = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        worker.start()
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def post(self, path, data, headers=None):
        request = Request(self.url + path, method="POST", data=json.dumps(data).encode(), headers={
            "Content-Type": "application/json", "X-Engine25D": "1", **(headers or {}),
        })
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    def test_editor_serves_page_frame_and_validates_mutations(self):
        with urlopen(self.url) as response:
            self.assertIn(b"Visualiza", response.read())
        with urlopen(self.url + "/api/frame?revision=0&frame=2") as response:
            self.assertEqual(response.read(8), b"\x89PNG\r\n\x1a\n")
        with self.assertRaises(HTTPError) as rejected:
            self.post("/api/change", {"revision": 0, "op": "undo"}, {"Origin": "http://outside.example"})
        self.assertEqual(rejected.exception.code, 403)

        changed = self.post("/api/change", {"op": "edit", "revision": 0, "key": "0:|play|0", "frame": 3})
        self.assertTrue(changed["state"]["dirty"])
        self.assertEqual(changed["state"]["items"][0]["time"], 0.3)
        self.assertEqual(json.loads(self.source.read_text())["events"][0]["frame"], 2)
        with self.assertRaises(HTTPError) as stale:
            self.post("/api/change", {"revision": 0, "op": "undo"})
        self.assertEqual(stale.exception.code, 409)
        undone = self.post("/api/change", {"revision": 1, "op": "undo"})
        self.assertFalse(undone["state"]["dirty"])

    def test_optics_changes_are_validated_and_undoable(self):
        data = json.loads(self.source.read_text())
        data["layers"].append({"type": "group", "id": "lamp", "z": -60})
        data["lighting"] = {"lights": [{"at": "lamp", "target": "word", "angle": 22}]}
        self.source.write_text(json.dumps(data), encoding="utf-8")
        self.editor.document.reload()
        angle = self.post("/api/change", {
            "op": "optics", "revision": 0, "frame": 3, "part": "angle", "index": 0, "value": 31,
        })
        self.assertEqual(angle["state"]["optics"]["lights"][0]["angle"], 31)
        self.post("/api/change", {
            "op": "optics", "revision": 1, "frame": 3, "part": "move", "index": 0, "delta": [25, -10],
        })
        offset = self.editor.document.data["lighting"]["lights"][0]["offset"]
        self.assertAlmostEqual(offset[0], 23.5)
        self.assertAlmostEqual(offset[1], -9.4)
        framed = self.post("/api/change", {
            "op": "optics", "revision": 2, "frame": 3, "part": "camera", "index": 0,
            "target": "word", "screen": [12, 7],
        })
        self.assertEqual(framed["state"]["optics"]["frames"], [{"target": "word", "index": 0}])
        undone = self.post("/api/change", {"op": "undo", "revision": 3})
        self.assertFalse(undone["state"]["optics"]["frames"])

    def test_side_view_applies_depth_and_tilt_and_can_undo(self):
        with urlopen(self.url + "/api/side?revision=0&frame=0") as response:
            original = json.load(response)
        self.assertEqual(original["camera"], [-1000, 0])
        self.assertEqual(original["layers"][0]["tilt"], [0, 0])
        response = self.post("/api/change", {"op": "plane", "revision": 0, "frame": 0,
                                             "index": 0, "delta_z": 42, "tilt": [-15, 20]})
        self.assertTrue(response["state"]["dirty"])
        with urlopen(self.url + "/api/side?revision=1&frame=0") as response:
            moved = json.load(response)["layers"][0]
        self.assertEqual(moved["z"], 42)
        self.assertEqual(moved["tilt"], [-15, 20])
        self.assertNotEqual(moved["outline"][0][0], moved["outline"][1][0])
        self.assertFalse(self.post("/api/change", {"op": "undo", "revision": 1})["state"]["dirty"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_playback_job_returns_seekable_mp4(self):
        job = self.post("/api/jobs", {"kind": "preview", "revision": 0})
        deadline = time.monotonic() + 8
        while job["status"] in ("pending", "running") and time.monotonic() < deadline:
            with urlopen(self.url + f"/api/jobs/{job['id']}", timeout=2) as response:
                job = json.load(response)
            if job["status"] in ("pending", "running"):
                time.sleep(0.04)
        self.assertEqual(job["status"], "ready", job)
        request = Request(self.url + job["url"], headers={"Range": "bytes=0-15"})
        with urlopen(request, timeout=2) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.headers["Accept-Ranges"], "bytes")
            self.assertEqual(len(response.read()), 16)
