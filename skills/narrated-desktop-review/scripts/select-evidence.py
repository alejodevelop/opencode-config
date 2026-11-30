#!/usr/bin/env python3
"""Index visual changes in a WinApp frame bundle or OBS recording without altering it."""

import argparse
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BUCKET_MS = 2000
PIXEL_THRESHOLD = [0] * 32 + [255] * 224
FRAME_NAME = re.compile(r"frames/frame-\d+-t\d+\.jpg")
FRAME_PTS = re.compile(rb"^\[Parsed_showinfo_\d+ @ [^\]]+\] n:\s*\d+\s+pts:\s*(-?\d+)\s")
TIME_BASE = re.compile(rb"^\[Parsed_showinfo_\d+ @ [^\]]+\] config in time_base:\s*(\d+)/(\d+)")
REVIEW_KEYS = frozenset(("Tab", "Shift+Tab", "Enter", "Escape", "Up", "Down", "Left", "Right",
                         "Home", "End", "PageUp", "PageDown", "Backspace", "Delete",
                         "Ctrl+C", "Ctrl+V", "Ctrl+X"))


def reference(sample):
    return {key: sample[key] for key in ("elapsedMs", "mediaTimeMs", "file")}


def read_image(bundle, filename, size):
    if not FRAME_NAME.fullmatch(filename):
        raise ValueError(f"Invalid frame reference: {filename!r}")
    path = (bundle / filename).resolve()
    if path.parent != bundle / "frames":
        raise ValueError(f"Frame reference escapes the bundle: {filename!r}")
    with Image.open(path, formats=["JPEG"]) as image:
        if image.size != size:
            raise ValueError(f"Unexpected image size: {image.size} in {filename!r}")
        return image.convert("RGB")


def visual_change(before, after, cursors=(), click_rings=(), *, small_regions=False):
    diff = ImageChops.difference(before, after)
    if not diff.getbbox():
        return None
    red, green, blue = diff.split()
    mask = ImageChops.lighter(ImageChops.lighter(red, green), blue).point(PIXEL_THRESHOLD)
    draw = ImageDraw.Draw(mask)
    # Ignore the pointer drawn by the recorder, not the whole field under it.
    for cursor in cursors:
        if cursor and cursor.get("visible") and cursor.get("inFrame"):
            x, y = cursor["x"], cursor["y"]
            draw.rectangle((x - 18, y - 18, x + 24, y + 24), fill=0)
    for click in click_rings:
        x, y = click["x"], click["y"]
        draw.rectangle((x - 30, y - 30, x + 30, y + 30), fill=0)

    area = mask.width * mask.height
    count = mask.histogram()[255]
    bounds = mask.getbbox()
    if not bounds:
        return None
    left, top, right, bottom = bounds
    region_area = (right - left) * (bottom - top)
    if count < max(24, area * 0.00018):
        # A small, concentrated change (e.g. one digit at 1080p) need not cover
        # a minimum fraction of the full screen. Reject scattered pixel noise.
        if not (small_regions and count >= 12 and region_area <= 4096 and count >= region_area * 0.15):
            return None
    kind = "local" if region_area <= area * 0.05 else "broad"
    return {"kind": kind, "changedPixels": count, "bounds": [left, top, right, bottom]}


def timeline(bundle):
    with (bundle / "manifest.json").open(encoding="utf-8-sig") as stream:
        manifest = json.load(stream)
    if manifest["schemaVersion"] != 1:
        raise ValueError("Unsupported WinApp frame manifest version")
    width, height = (manifest["frames"][key] for key in ("width", "height"))
    windows = {}

    def at(ms):
        return windows.setdefault(ms // BUCKET_MS * BUCKET_MS, ({}, []))

    previous = image = None
    rings = []
    seen = 0
    with (bundle / "frames.ndjson").open(encoding="utf-8-sig") as stream:
        for line in stream:
            sample = json.loads(line)
            ms = sample["elapsedMs"]
            if sample["sampleIndex"] != seen or (previous and ms < previous["elapsedMs"]):
                raise ValueError("Frame index is out of order or has missing samples")
            seen += 1
            for click in sample.get("clicks", []):
                if 0 <= click["x"] < width and 0 <= click["y"] < height and click["kind"] == "down":
                    _, clicks = at(click["elapsedMs"])
                    clicks.append({key: click[key] for key in ("elapsedMs", "button", "x", "y")})
                    if manifest["requested"].get("clickHighlight"):
                        rings.append(click)
            cutoff = (previous or sample)["elapsedMs"] - 550
            rings = [ring for ring in rings if ring["elapsedMs"] >= cutoff]

            if previous is None or sample["file"] != previous["file"]:
                current = read_image(bundle, sample["file"], (width, height))
                if image is not None:
                    change = visual_change(image, current, (previous.get("cursor"), sample.get("cursor")), rings)
                    if change:
                        candidates, _ = at(ms)
                        kind = change["kind"]
                        if kind not in candidates or change["changedPixels"] > candidates[kind]["changedPixels"]:
                            candidates[kind] = {**change, "before": reference(previous), "after": reference(sample)}
                image = current
            previous = sample
    if not seen or seen != manifest["timing"]["sampleCount"]:
        raise ValueError("Frame index sample count does not match the manifest")
    yield {"type": "capture", "source": "winapp", "status": manifest["status"], "indexedThroughMs": previous["elapsedMs"],
           "samples": seen, "windowMs": BUCKET_MS}
    for start, (candidates, clicks) in sorted(windows.items()):
        yield {"type": "window", "startMs": start, "endMs": start + BUCKET_MS, "clicks": clicks,
               "visual": sorted(candidates.values(), key=lambda event: event["after"]["elapsedMs"])}


def video_frames(video, fps):
    demuxer = {".mkv": "matroska", ".mp4": "mov"}[video.suffix.lower()]
    # Keep the first source frame in each time bin; don't retime it to the bin start.
    select = f"select='isnan(prev_selected_t)+gt(floor(t*{fps}+1e-7),floor(prev_selected_t*{fps}+1e-7))'"
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "debug", "-xerror",
               "-protocol_whitelist", "file,pipe", "-f", demuxer, "-i", str(video),
               "-map", "0:v:0", "-vf", f"{select},showinfo=checksum=0", "-fps_mode", "passthrough", "-c:v", "ppm",
               "-f", "image2pipe", "pipe:1"]
    # showinfo writes each PTS before its pixels. Separate file handles allow
    # reading those records while FFmpeg appends without buffering images on disk.
    with tempfile.TemporaryDirectory() as temp:
        log = Path(temp) / "frames.log"
        with log.open("wb") as writer, log.open("rb") as reader:
            yield from decode_frames(command, reader, writer)


def decode_frames(command, log, diagnostics):
    time_base = None
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=diagnostics) as process:
        try:
            while magic := process.stdout.readline(4):
                # FFmpeg's PPM stream has a three-line header followed by RGB pixels.
                if magic != b"P6\n":
                    raise ValueError("Unexpected FFmpeg frame format")
                width, height = map(int, process.stdout.readline(32).split())
                if not (width > 0 and height > 0 and width * height <= 7680 * 4320
                        and process.stdout.readline(4) == b"255\n"):
                    raise ValueError("Unexpected FFmpeg frame format or resolution")
                image = Image.frombytes("RGB", (width, height), process.stdout.read(width * height * 3))
                for line in log:
                    config = TIME_BASE.match(line)
                    if config:
                        time_base = tuple(map(int, config.groups()))
                    match = FRAME_PTS.search(line)
                    if match:
                        if not time_base or not all(time_base):
                            raise ValueError("Missing FFmpeg time base for source timestamps")
                        numerator, denominator = time_base
                        ms = -(-int(match[1]) * numerator * 1000 // denominator)
                        yield ms, image
                        break
                else:
                    raise ValueError("Missing source timestamp for an FFmpeg frame")
            if process.wait():
                details = b"".join(log).decode(errors="replace").strip().splitlines()
                raise ValueError(f"FFmpeg could not finish decoding: {details[-1] if details else process.returncode}")
        finally:
            if process.poll() is None:
                process.kill()


def obs_timeline(video, stills, fps):
    windows, candidates, saved = [], {}, set()

    def save_window(start):
        events = []
        for event, before, after in candidates.values():
            for frame, pixels in ((event["before"], before), (event["after"], after)):
                if frame["file"] not in saved:
                    pixels.save(stills / frame["file"], compress_level=1)
                    saved.add(frame["file"])
            events.append(event)
        if events:
            windows.append({"type": "window", "startMs": start, "endMs": start + BUCKET_MS, "clicks": [],
                            "visual": sorted(events, key=lambda event: event["after"]["elapsedMs"])})
        candidates.clear()

    previous, old_ref, bucket, samples = None, None, 0, 0
    frames = video_frames(video, fps)
    try:
        for ms, image in frames:
            samples += 1
            current = {"elapsedMs": ms, "mediaTimeMs": ms, "file": f"frame-{ms:012d}.png"}
            start = ms // BUCKET_MS * BUCKET_MS
            if start != bucket:
                save_window(bucket)
                bucket = start
            if previous is not None and (change := visual_change(previous, image, small_regions=True)):
                kind = change["kind"]
                if kind not in candidates or change["changedPixels"] > candidates[kind][0]["changedPixels"]:
                    candidates[kind] = ({**change, "before": old_ref, "after": current}, previous, image)
            previous, old_ref = image, current
    finally:
        frames.close()
    if not samples:
        raise ValueError("Recording yielded no video frames")
    save_window(bucket)
    return [{"type": "capture", "source": "obs", "status": "decoded", "samples": samples,
             "indexedThroughMs": old_ref["elapsedMs"], "analysisFps": fps, "windowMs": BUCKET_MS}, *windows]


def start_epoch_ms(value):
    stamp = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if stamp.utcoffset() is None:
        raise ValueError("Recording start must include a UTC offset")
    delta = stamp - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return delta // datetime.resolution // 1000


def include_keys(entries, path, start_ms, end_ms):
    capture, *windows = entries
    if end_ms <= start_ms:
        capture["keyboardWarning"] = "Invalid take bounds; keyboard evidence not aligned."
        return [capture, *windows]
    by_start = {window["startMs"]: window for window in windows}
    warnings = []
    ignored = 0
    try:
        with path.open("rb") as stream:
            for number, line in enumerate(stream):
                try:
                    row = json.loads(line.decode("utf-8-sig" if number == 0 else "utf-8"))
                    stamp, key = (row.get("utcMs"), row.get("key")) if isinstance(row, dict) else (None, None)
                except (ValueError, RecursionError):
                    stamp, key = None, None
                if type(stamp) is not int or not isinstance(key, str) or key not in REVIEW_KEYS:
                    ignored += 1
                    continue
                if not start_ms <= stamp < end_ms:
                    continue
                ms = stamp - start_ms
                start = ms // BUCKET_MS * BUCKET_MS
                window = by_start.setdefault(start, {"type": "window", "startMs": start,
                                                      "endMs": start + BUCKET_MS, "clicks": [], "visual": []})
                event = {"elapsedMs": ms, "key": key}
                if ms > capture["indexedThroughMs"]:
                    event["outsideVisualCoverage"] = True
                window.setdefault("keys", []).append(event)
    except OSError:
        warnings.append("Could not finish reading the keyboard log.")
    if any("keys" in window for window in by_start.values()):
        capture.update(keyboard="app-received", keyboardAlignment="approximate-utc")
    else:
        warnings.append("No keyboard events were available within the take bounds.")
    if ignored:
        warnings.append(f"Ignored {ignored} invalid or unsupported keyboard rows.")
    if warnings:
        capture["keyboardWarning"] = " ".join(warnings)
    for window in by_start.values():
        if "keys" in window:
            window["keys"].sort(key=lambda event: event["elapsedMs"])
    return [capture, *(by_start[start] for start in sorted(by_start))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="WinApp .frames directory or OBS MKV/MP4; writes NDJSON to stdout")
    parser.add_argument("--stills", type=Path, help="Fresh output directory for selected OBS stills")
    parser.add_argument("--fps", type=int, default=10, help="OBS analysis sampling rate (1–30; default 10)")
    parser.add_argument("--keys", type=Path, help="Completed app-received key log from this take")
    parser.add_argument("--recording-start-utc", help="OBS start time with UTC offset (required with OBS keys)")
    parser.add_argument("--recording-end-utc", help="OBS stop time with UTC offset (required with OBS keys)")
    args = parser.parse_args()
    try:
        source = args.source.resolve()
        if source.is_dir():
            if args.stills or args.recording_start_utc or args.recording_end_utc:
                parser.error("--stills and --recording-*-utc apply only to OBS videos")
            entries = timeline(source)
            if args.keys:
                manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8-sig"))
                entries = list(entries)
                try:
                    start_ms = start_epoch_ms(manifest["startedUtc"])
                    duration_ms = manifest["timing"]["elapsedMs"]
                    if manifest["status"] == "truncated":
                        duration_ms = start_epoch_ms(manifest["completedUtc"]) - start_ms
                    if type(duration_ms) is not int:
                        raise ValueError("Invalid duration")
                except (AttributeError, KeyError, TypeError, ValueError):
                    entries[0]["keyboardWarning"] = "No valid take bounds in the WinApp manifest."
                else:
                    entries = include_keys(entries, args.keys, start_ms, start_ms + duration_ms)
        else:
            if (not source.is_file() or source.suffix.lower() not in {".mp4", ".mkv"} or not args.stills
                    or not 1 <= args.fps <= 30):
                parser.error("OBS needs an existing .mp4/.mkv, --stills and 1–30 FPS")
            if len({bool(args.keys), bool(args.recording_start_utc), bool(args.recording_end_utc)}) != 1:
                parser.error("OBS keyboard evidence requires --keys, --recording-start-utc and --recording-end-utc")
            stills = args.stills.absolute()
            if stills.exists() or stills.is_symlink():
                raise ValueError(f"Stills directory already exists: {stills}")
            with tempfile.TemporaryDirectory(dir=stills.parent) as temp:
                staging = Path(temp) / "stills"
                staging.mkdir()
                entries = obs_timeline(source, staging, args.fps)
                if args.keys:
                    try:
                        start_ms = start_epoch_ms(args.recording_start_utc)
                        end_ms = start_epoch_ms(args.recording_end_utc)
                    except ValueError:
                        entries[0]["keyboardWarning"] = "No valid OBS take bounds."
                    else:
                        entries = include_keys(entries, args.keys, start_ms, end_ms)
                staging.rename(stills)
        for entry in entries:
            print(json.dumps(entry, separators=(",", ":")))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Unable to finish evidence selection: {error}\n")


if __name__ == "__main__":
    try:
        from PIL import Image, ImageChops, ImageDraw
    except ImportError:
        raise SystemExit("Evidence selection requires Pillow (install it in your Python environment).") from None
    main()
