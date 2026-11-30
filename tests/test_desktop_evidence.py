import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

SELECTOR = (Path(__file__).resolve().parents[1] / "skills" / "narrated-desktop-review"
            / "scripts" / "select-evidence.py")


class WinAppEvidence(unittest.TestCase):
    def test_keeps_key_only_windows_after_truncated_visual_index(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "frames").mkdir()
            jpeg = "frames/frame-0-t0.jpg"
            Image.new("RGB", (40, 40)).save(root / jpeg)
            (root / "frames.ndjson").write_text(json.dumps({
                "sampleIndex": 0, "elapsedMs": 0, "mediaTimeMs": 0, "file": jpeg,
            }) + "\n", encoding="utf-8")
            (root / "manifest.json").write_text(json.dumps({
                "schemaVersion": 1, "status": "truncated", "frames": {"width": 40, "height": 40},
                "startedUtc": "2026-01-01T00:00:00Z", "completedUtc": "2026-01-01T00:00:03Z",
                "timing": {"elapsedMs": 100, "sampleCount": 1},
            }), encoding="utf-8")
            keys = root / "keys.ndjson"
            keys.write_text('{"utcMs":1767225602500,"key":"Tab"}\n'
                            '{"utcMs":1767225603100,"key":"Enter"}\n', encoding="utf-8")
            result = subprocess.run([sys.executable, SELECTOR, root, "--keys", keys],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            capture, window = map(json.loads, result.stdout.splitlines())
            self.assertEqual(capture["keyboard"], "app-received")
            self.assertEqual(window["startMs"], 2000)
            self.assertEqual(window["visual"], [])
            self.assertEqual(window["keys"], [{"elapsedMs": 2500, "key": "Tab", "outsideVisualCoverage": True}])


@unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
class ObsEvidence(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        empty = Image.new("RGB", (320, 240), "white")
        ImageDraw.Draw(empty).rectangle((10, 10, 180, 34), outline="black")
        filled = empty.copy()
        ImageDraw.Draw(filled).text((20, 17), "Colombia", fill="black")
        for i in range(10):
            (empty if i < 5 else filled).save(self.root / f"input-{i}.png")
        self.video = self.root / "test clip.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "10", "-i",
                        str(self.root / "input-%d.png"), "-c:v", "libx264", str(self.video)], check=True)
        self.stills = self.root / "stills"

    def run_selector(self, *args):
        return subprocess.run([sys.executable, SELECTOR, self.video, "--stills", self.stills, *args],
                              capture_output=True, text=True)

    def test_selects_visible_text_change_without_markers_and_preserves_video(self):
        digest = hashlib.sha256(self.video.read_bytes()).digest()
        result = self.run_selector()
        self.assertEqual(result.returncode, 0, result.stderr)
        capture, window = map(json.loads, result.stdout.splitlines())
        self.assertEqual((capture["source"], capture["samples"]), ("obs", 10))
        self.assertEqual(window["clicks"], [])
        before, after = (window["visual"][0][side] for side in ("before", "after"))
        self.assertEqual((before["mediaTimeMs"], after["mediaTimeMs"]), (400, 500))
        for frame in (before, after):
            with Image.open(self.stills / frame["file"]) as image:
                self.assertEqual(image.size, (320, 240))
        self.assertEqual(len(list(self.stills.iterdir())), 2)
        self.assertEqual(hashlib.sha256(self.video.read_bytes()).digest(), digest)

    def test_preserves_small_digit_change_and_its_off_grid_source_time(self):
        empty = Image.new("RGB", (1920, 1080), "white")
        empty.save(self.root / "before.png")
        ImageDraw.Draw(empty).text((100, 100), "7", fill="black")
        empty.save(self.root / "after.png")
        self.video = self.root / "off-grid.mp4"
        subprocess.run(["ffmpeg", "-v", "error",
                        "-loop", "1", "-framerate", "25", "-t", "0.52", "-i", self.root / "before.png",
                        "-loop", "1", "-framerate", "25", "-t", "0.48", "-i", self.root / "after.png",
                        "-filter_complex", "concat=n=2:v=1:a=0", "-c:v", "libx264", self.video], check=True)
        result = self.run_selector()
        self.assertEqual(result.returncode, 0, result.stderr)
        _, window = map(json.loads, result.stdout.splitlines())
        change, = window["visual"]
        self.assertEqual(change["after"]["mediaTimeMs"], 520)
        for side in ("before", "after"):
            frame = change[side]
            seek = self.root / f"seek-{side}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(frame["mediaTimeMs"] / 1000),
                            "-i", self.video, "-frames:v", "1", seek], check=True)
            with Image.open(self.stills / frame["file"]) as still, Image.open(seek) as original:
                box = (100, 100, 116, 116)
                self.assertEqual(still.crop(box).tobytes(), original.crop(box).tobytes())
                self.assertEqual(still.crop(box).convert("L").getextrema()[0] < 128, side == "after")

    def test_invalid_video_leaves_no_stills_or_timeline(self):
        self.video.write_bytes(b"not a video")
        result = self.run_selector()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.stills.exists())

    def test_includes_app_received_keys_independently_of_visual_changes(self):
        (self.root / "keys.ndjson").write_text(
            '{"utcMs":1767225600450,"key":"Tab"}\n'
            '{"utcMs":1767225600470,"key":"Ctrl+V"}\n'
            '{"utcMs":1767225600620,"key":"A","text":"not evidence"}\n'
            'null\n'
            '{"utcMs":1767225600950,"key":"Escape"}\n'
            '{"utcMs":1767225601700,"key":"Enter"}\n'
            '{"utcMs":', encoding="utf-8")
        result = self.run_selector("--keys", self.root / "keys.ndjson",
                                   "--recording-start-utc", "2026-01-01T00:00:00Z",
                                   "--recording-end-utc", "2026-01-01T00:00:01Z")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture, window = map(json.loads, result.stdout.splitlines())
        self.assertEqual(capture["keyboard"], "app-received")
        self.assertIn("keyboardWarning", capture)
        self.assertEqual(window["keys"], [{"elapsedMs": 450, "key": "Tab"},
                                          {"elapsedMs": 470, "key": "Ctrl+V"},
                                          {"elapsedMs": 950, "key": "Escape", "outsideVisualCoverage": True}])
        self.assertEqual(window["visual"][0]["after"]["mediaTimeMs"], 500)

    def test_missing_optional_key_log_does_not_discard_obs_stills(self):
        result = self.run_selector("--keys", self.root / "missing.ndjson",
                                   "--recording-start-utc", "2026-01-01T00:00:00Z",
                                   "--recording-end-utc", "2026-01-01T00:00:01Z")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture, window = map(json.loads, result.stdout.splitlines())
        self.assertIn("keyboardWarning", capture)
        self.assertTrue((self.stills / window["visual"][0]["after"]["file"]).is_file())

    def test_empty_key_log_does_not_claim_keyboard_coverage(self):
        keys = self.root / "keys.ndjson"
        keys.touch()
        result = self.run_selector("--keys", keys, "--recording-start-utc", "2026-01-01T00:00:00Z",
                                   "--recording-end-utc", "2026-01-01T00:00:01Z")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture, window = map(json.loads, result.stdout.splitlines())
        self.assertNotIn("keyboard", capture)
        self.assertIn("No keyboard events", capture["keyboardWarning"])
        self.assertTrue(window["visual"])

    def test_rounds_fractional_source_time_up_after_twenty_minutes(self):
        self.video = self.root / "fractional.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "10", "-start_number", "4",
                        "-i", self.root / "input-%d.png", "-frames:v", "2", "-c:v", "libx264",
                        "-vf", "settb=AVTB,setpts='if(eq(N,0),0,1200200100)'",
                        "-fps_mode", "passthrough", "-enc_time_base", "1:1000000",
                        "-video_track_timescale", "1000000", self.video], check=True)
        result = self.run_selector()
        self.assertEqual(result.returncode, 0, result.stderr)
        _, window = map(json.loads, result.stdout.splitlines())
        self.assertEqual(window["visual"][0]["after"]["mediaTimeMs"], 1200201)
