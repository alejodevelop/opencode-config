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
