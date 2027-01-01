"""Camera distance and photo labs through the offline generation API."""
from http.client import HTTPConnection
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from PIL import Image

import pipeline
import studio


class PhotoGenerationOptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = cls.enterClassContext(studio.LocalApp(0))
        thread = threading.Thread(target=cls.app.serve_forever, args=(.01,), daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 3)
        cls.addClassCleanup(cls.app.shutdown)
        image = BytesIO()
        Image.new("RGB", (256, 256), color=(118, 78, 69)).save(image, format="PNG")
        cls.photo = image.getvalue()

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        jobs = root / "jobs"
        jobs.mkdir()
        models = root / "models"
        models.mkdir()
        body, head = models / "body.pkl", models / "head.pkl"
        body.touch()
        head.touch()
        for name in ("edge_xxs", "vit_large", "gmr"):
            directory = models / name
            directory.mkdir()
            for file in ("metadata.json", "model.tflite"):
                (directory / file).touch()
        self.enterContext(patch.multiple(pipeline, ROOT=root, JOBS=jobs, records={},
                                         active=None, BODY=body, HEAD=head, GLR=models, GMR=models / "gmr"))

    def create(self, mode="portrait", *, headers=(), status=202):
        views = {"portrait": 3, "combined": 11}.get(mode, 0)
        data = self.photo * (1 + views)
        standard = {
            "Origin": self.app.origin,
            "Cookie": f"{self.app.name}={self.app.cookie}",
            "X-Studio-Key": self.app.key,
            "Content-Type": "application/octet-stream",
            "Content-Length": str(len(data)),
            "X-Studio-Mode": mode,
            "X-Front-Size": str(len(self.photo)),
        }
        if views:
            standard["X-Studio-Views"] = ",".join([str(len(self.photo))] * views)
        conn = HTTPConnection("127.0.0.1", self.app.server_port, timeout=5)
        try:
            conn.putrequest("POST", "/api/jobs")
            for key, value in [*standard.items(), *headers]:
                conn.putheader(key, value)
            # Only skip geometry inference. Keep request and storage paths active.
            with patch.object(pipeline, "run"):
                conn.endheaders(data)
                response = conn.getresponse()
                payload = json.loads(response.read())
            self.assertEqual(response.status, status, payload)
            if status == 202:
                pipeline.active = None
            return payload
        finally:
            conn.close()

    def test_texture_projection_is_combined_only_and_saved_separately(self):
        key = "X-Studio-Texture-Projection"
        for value in ("39,8", "501,8", "200,101", "200,3", "0", "", "100,8.5"):
            self.create("combined", headers=[(key, value)], status=400)
        self.create("portrait", headers=[(key, "remove")], status=400)
        self.create("combined", headers=[(key, "remove"), (key, "200,8")], status=400)
        for value in (None, "40,4", "500,100", "remove", None):
            record = self.create("combined", headers=[] if value is None else [(key, value)])
            saved = json.loads((pipeline.JOBS / record["id"] / "portrait.json").read_bytes())
            for item in (record, saved):
                self.assertEqual(item.get("textureMode"), None if value is None else
                                 "remove" if value == "remove" else "project")
                if value and value != "remove":
                    self.assertEqual([item["textureDistance"], item["textureFov"]], list(map(int, value.split(","))))
                else:
                    self.assertNotIn("textureDistance", item)
                    self.assertNotIn("textureFov", item)

    def test_distance_validates_without_coercion(self):
        header = "X-Studio-Distance"
        for mode in ("portrait", "combined"):
            for distance in ("0", "19", "220.5", "1001", "1e2", ""):
                with self.subTest(mode=mode, distance=distance):
                    self.create(mode, headers=[(header, distance)], status=400)
        self.create(headers=[(header, "155"), (header, "200")], status=400)
        for mode in ("face", "body"):
            self.create(mode, headers=[(header, "155")], status=400)
        self.assertEqual(pipeline.records, {})
        for mode, distance in (("portrait", 20), ("combined", 1000)):
            with self.subTest(mode=mode, distance=distance):
                record = self.create(mode, headers=[(header, str(distance))])
                settings = pipeline.JOBS / record["id"] / "portrait.json"
                self.assertEqual(json.loads(settings.read_bytes())["distance"], distance)
                self.assertEqual(record["portraitLab"], {"cameraDistance": True})

    def test_default_and_explicit_distance_have_separate_caches(self):
        first = self.create(headers=[("X-Studio-Distance", "155")])
        folder = pipeline.JOBS / first["id"]
        pipeline.records[first["id"]]["status"] = "done"
        fit = folder / "fit"
        fit.mkdir()
        manifest = fit / "manifest.json"
        manifest.write_text("[]", encoding="utf-8")
        for name in ("fit.json", "source.png", "geometry.npz"):
            (fit / name).write_bytes(b"fixture")
        header = "X-Studio-Distance"
        self.assertFalse(self.create(headers=[(header, "155")]).get("reused"))
        metadata = {"version": pipeline.PORTRAIT_CACHE_VERSION, "distance": 155, "cameraDistance": True}
        manifest.write_text(json.dumps(metadata), encoding="utf-8")
        self.assertTrue(self.create(headers=[(header, "155")]).get("reused"))
        self.assertFalse(self.create(headers=[(header, "200")]).get("reused"))
        metadata["distance"] = 200
        manifest.write_text(json.dumps(metadata), encoding="utf-8")
        default = self.create()
        self.assertEqual(default["distance"], 200)
        self.assertNotIn("portraitLab", default)
        self.assertFalse(default.get("reused"))
        manifest.write_text(json.dumps({"distance": 200, "version": "GNM-Head-v4-portrait-2"}), encoding="utf-8")
        self.assertFalse(self.create().get("reused"))
        del metadata["cameraDistance"]
        manifest.write_text(json.dumps(metadata), encoding="utf-8")
        self.assertTrue(self.create().get("reused"))
        self.assertFalse(self.create(headers=[(header, "200")]).get("reused"))

    def test_lab_headers_are_scoped_and_recorded_only_when_enabled(self):
        flags = {
            "X-Studio-View-Shape": "viewShape",
            "X-Studio-Photo-Blend": "photoBlend",
            "X-Studio-Neck-Tilt": "neckTilt",
            "X-Studio-Clear-Cornea": "clearCornea",
        }
        for header in flags:
            self.create(headers=[(header, "true")], status=400)
            self.create(headers=[(header, "1"), (header, "0")], status=400)
            self.create("combined", headers=[(header, "1")], status=400)
            self.create("face", headers=[(header, "1")], status=400)
            if header != "X-Studio-Clear-Cornea":
                self.create("body", headers=[(header, "1")], status=400)
        before = self.create()
        enabled = self.create(headers=[(header, "1") for header in flags])
        after = self.create(headers=[(header, "0") for header in flags])
        for record, expected in [(before, None), (enabled, dict.fromkeys(flags.values(), True)), (after, None)]:
            folder = pipeline.JOBS / record["id"]
            self.assertEqual(record.get("portraitLab"), expected)
            self.assertEqual(json.loads((folder / "portrait.json").read_bytes()).get("portraitLab"), expected)
        body = self.create("body", headers=[("X-Studio-Clear-Cornea", "1")])
        folder = pipeline.JOBS / body["id"]
        self.assertEqual(json.loads((folder / "lab-cornea.json").read_bytes()), {"enabled": True})
        self.assertEqual(body["portraitLab"], {"clearCornea": True})
