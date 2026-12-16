"""Tests for OS adapters. AI and network access are not required."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
from windows import app, brain, hardware, pipeline as p


class Devices(unittest.TestCase):
    def test_profiles(self):
        for ram, vram, cuda, standard, ai in [
                (64, 24576, False, False, False), (32, 12288, True, True, True),
                (16, 6144, True, False, True), (16, 4096, True, False, False),
                (8, 12288, True, False, False), (0, 0, False, False, False)]:
            hw = hardware.choose(ram, "Test", vram, cuda)
            self.assertEqual(hw["profile"], "standard" if standard else "lite")
            self.assertEqual(hw["brain_model"], "gemma3:12b" if standard else "gemma3:4b")
            self.assertEqual(hw["motion_mode"], "ai" if ai else "fast")
            self.assertEqual(hw["video_ai"], ai)

    def test_kernel_failure(self):
        torch = Mock()
        torch.cuda.is_available.return_value = True
        torch.ones.side_effect = RuntimeError("unsupported")
        with patch.dict(sys.modules, torch=torch), patch.object(hardware, "memory_gib", return_value=32), \
             patch("shutil.which", return_value="test"), patch("subprocess.check_output", return_value="RTX, 12288\n"):
            hw = hardware.detect()
            self.assertFalse(hw["cuda"])
            self.assertEqual(hw["profile"], "lite")
            self.assertEqual(hw["gpu"], "RTX")

    def test_existing_model_does_not_download(self):
        with patch("urllib.request.urlopen", return_value=io.BytesIO(b'{"models":[{"name":"gemma3:4b"}]}')) as call:
            brain.ensure_model("gemma3:4b", "http://127.0.0.1:11434")
            call.assert_called_once()

    def test_model_download(self):
        results = [io.BytesIO(b'{"models":[]}'), io.BytesIO(b'{"status":"success"}'),
                   io.BytesIO(b'{"models":[{"name":"gemma3:4b"}]}')]
        with patch("urllib.request.urlopen", side_effect=results) as call:
            brain.ensure_model("gemma3:4b", "http://127.0.0.1:11434")
            self.assertEqual(call.call_args_list[1].args[0].full_url, "http://127.0.0.1:11434/api/pull")


class Local(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "Studio Bima's · RIXSUN"
        self.root.mkdir()
        self.hw = hardware.choose(16, "", 0, False)
        paths = patch.multiple(app, CONFIG=self.root/"config.json", APPDATA=self.root, DEFAULT_OUTPUT=self.root)
        paths.start()
        self.addCleanup(paths.stop)
        self.library = app.Library()
        self.studio = app.Studio(self.library, self.hw)

    def test_old_settings(self):
        old = {"profile":"standard", "output_root":str(self.root), "voice_profile":"abc", "custom":34}
        app.CONFIG.write_text(json.dumps(old), encoding="utf-8-sig")
        studio = app.Studio(self.library, self.hw)
        self.assertEqual(studio.info()["effective"]["profile"], "lite")
        studio.save({"lang":"en"})
        self.assertEqual({k:p.read(app.CONFIG)[k] for k in old}, old)
        with self.assertRaises(ValueError):
            studio.save({"tts_base_url":"https://example.org"})

    def test_gallery(self):
        for name in ["film/test/adegan/s01.png", "film/test/film.mp4", "series/B/Part_02/film.mp4",
                     "film/test/_rakit/final.mp4", "video/show/a.pending.mp4", "film/B/_ref/yt_aud.webm"]:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"test")
        items = self.studio.gallery()
        self.assertEqual(len(items), 3)
        self.assertEqual(len({it["group"] for it in items}), 2)
        self.assertEqual(sum(it["final"] for it in items), 2)
        self.assertFalse(any("Studio Bima" in it["src"] for it in items))

    def test_preview_converts_without_touching_original(self):
        self.addCleanup(self.studio._cleanup)
        photo = self.root / "foto lama.tiff"
        p.Image.new("RGB", (80,120), "orange").save(photo)
        clip = self.root / "video lama.avi"
        p.run(["ffmpeg","-v","error","-y","-loop","1","-i",photo,"-t","1","-c:v","mpeg4",clip])
        for src in (photo,clip):
            key = self.library.register(src)
            original = src.read_bytes()
            preview = self.studio.preview(key)
            self.assertEqual(preview,self.studio.preview(key))
            file = self.library.paths[preview.split("/")[-1]]
            self.assertEqual(src.read_bytes(),original)
            self.assertNotEqual(src.parent,file.parent)
            if src == photo:
                self.assertTrue(p.valid_image(file))
            else:
                p.validate_movie(file,duration=1)

    def test_browser_range_and_access(self):
        file = self.root / "sample.mp4"
        file.write_bytes(b"123456789")
        key = self.library.register(file)
        server = SimpleNamespace(server_port=4555, library=self.library, prefix="/test/")
        def request(route, byte_range, host="127.0.0.1:4555"):
            handler = app.Files.__new__(app.Files)
            handler.server, handler.command, handler.path = server, "GET", route
            handler.headers = {"Host":host,"Range":byte_range}
            handler.wfile = io.BytesIO()
            handler.requestline = "GET " + route + " HTTP/1.1"
            handler.request_version = "HTTP/1.1"
            handler.do_GET()
            return handler.wfile.getvalue()
        path = "/test/media/" + key
        response = request(path,"bytes=1-3")
        self.assertIn(b"206 Partial Content", response)
        self.assertTrue(response.endswith(b"234"))
        self.assertTrue(request(path,"bytes=-4").endswith(b"6789"))
        self.assertIn(b"416 ", request(path,"bytes=90-"))
        self.assertIn(b"403 ", request(path,"bytes=0-", "untrusted"))
        self.assertIn(b"404 ", request("/test/../app.py",""))
        self.assertIn(b"404 ", request("/media/" + key, ""))

    @unittest.skipUnless(os.name == "nt", "Actual socket test runs on Windows")
    def test_server(self):
        import urllib.request
        server = app.serve(self.library)
        try:
            address = f"http://127.0.0.1:{server.server_port}{server.prefix}"
            with urllib.request.urlopen(address, timeout=5) as reply:
                self.assertIn(b'id="movie"', reply.read())
        finally:
            server.shutdown()
            server.server_close()

    def test_identity(self):
        one = p.project_dir(self.root,"film",'CON: <a> /"film"*? ',dict(seconds=30))
        two = p.project_dir(self.root,"film",'CON: <a> /"film"*? ',dict(seconds=55))
        self.assertNotRegex(one.name, r'[\\/:*?"<>|]')
        self.assertNotEqual(one,two)
        self.assertIsNone(p.complete(one))

    def test_ui_bindings(self):
        html = (app.UI / "index.html").read_text()
        js = (app.UI / "studio.js").read_text()
        self.assertFalse(set(re.findall(r"\$\('(\w+)'\)",js)) - set(re.findall(r'id="(\w+)"',html)))
        self.assertNotIn("controls", re.search("<video[^>]+>",html).group(0))
        for name in re.findall(r'\bapi\.(\w+)\(',js):
            self.assertTrue(callable(getattr(self.studio,name)))

    def test_worker_and_zoom(self):
        src = self.root / "Matahari.png"
        p.Image.new("RGB",(64,96),"orange").save(src)
        for mode in ("perbesar","video"):
            self.studio._selected[mode] = [str(src)]
            self.assertTrue(self.studio.start(dict(mode=mode, seconds=3)))
            limit = time.monotonic() + 60
            while self.studio.status()["busy"] and time.monotonic() < limit:
                time.sleep(.1)
            state = self.studio.status()
            self.assertIn("result", state, str(state))
            path = self.library.paths[state["result"]["key"]]
            if mode == "video":
                p.validate_movie(path,duration=3)
            else:
                with p.Image.open(path) as image:
                    self.assertEqual(image.size,(128,192))

    def test_reverse_and_resume(self):
        with patch.dict(sys.modules, {"otak":brain}), patch.object(sys, "argv", ["runner",str(self.root),"2d","fast","test"]), \
             patch.object(sys, "path", [str(p.CONTENT_DIR)]+sys.path), patch.dict(os.environ):
            import reverse_runner as runner
            with patch.object(runner,"ambil_transkrip",return_value=("Test",45,"cerita " * 50)), \
                 patch.object(runner,"Otak") as mock, patch.object(runner.nk,"periksa",return_value={"adegan":[]}):
                mock.return_value.tanya.return_value = "{}"
                self.assertEqual(runner.main(render=lambda path,sec: sec), 45)
                mock.return_value.unload.assert_called_once()
            import series_runner as series
            os.environ["TOTAL_PART"] = "5"
            sys.argv[4] = "cerita " * 20
            p.write(self.root / "master_blueprint.json", {"daftar_part":[dict(part=k) for k in range(1,6)]})
            for k in range(1,6):
                part = self.root/f"Part_{k:02}"
                part.mkdir()
                p.write(part/"naskah.json", dict(adegan=[dict(narasi="hi")]))
                (part / "movie.mp4").write_bytes(b"bad")
            render = Mock()
            with patch.object(series,"Otak"), contextlib.redirect_stdout(io.StringIO()):
                series.main(render=render,completed=lambda path: path.endswith("02"))
            self.assertEqual(render.call_count,4)
            self.assertTrue(all(call.args[1] == 60 for call in render.call_args_list))


if __name__ == "__main__":
    unittest.main()
