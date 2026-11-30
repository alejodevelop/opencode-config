---
name: Narrated Desktop Review
description: Use when a user wants to drive, review, narrate, or demonstrate a problem in a native Windows app (WinForms, WPF, WinUI or Win32). Record the session and turn it into reproducible steps with timestamped evidence. Use narrated-browser-review for web apps instead.
---

# Narrated Desktop Review

The user drives the app. The agent prepares evidence and replays an agreed scenario only after capture.

## Prepare

1. Read the project's instructions. Identify the build or running test instance, test profile, and disposable dataset. Resolve WinApp CLI in the interactive Windows user session. From WSL, call the Windows executable through interop and convert file paths with `wslpath -w`. Use [WinApp CLI's UI Automation reference](https://github.com/microsoft/WinAppCli/blob/v0.8.0/docs/ui-automation.md) and the installed CLI's `--help`.
2. Use `winapp ui list-windows -a <PID> --json` to verify the process and window handle (HWND). Save `winapp ui inspect -w <HWND> --interactive --json` as the initial snapshot. Keep evidence in a fresh local directory outside the repository.
3. Agree on what to record:
   - **Typed or separately dictated notes:** use `winapp ui record -w <HWND> --frames --cursor --fps 10 --duration-sec <seconds> --output review.mp4`. For an interactive recording with no duration, stop with Ctrl+C. Use 15–30 FPS when the issue depends on motion or short-lived states. Increase `--max-edge` if text is unreadable in the JPEGs.
   - **Live voice:** use [OBS Window Capture](https://obsproject.com/kb/window-capture-sources), enable only the intended audio sources, and save MKV or MP4. Use WinApp CLI for snapshots, not a second recording. OBS does not produce a click index.
4. When the user is ready, make a short test clip in a separate evidence directory. Verify the target, required dialogs, and text legibility. For WinApp CLI, confirm a test click in `frames.ndjson` and open its JPEG. For OBS, verify the mic track. If a modal is missing, select that window separately in OBS or use WinApp CLI's `--capture-screen` only after checking what else is visible inside the target bounds. Use fictitious data. Stop recording before displaying confidential content. Fix capture issues or agree with the user on any missing evidence before starting the review.

## Capture

1. Agree how to signal the end and who will stop the recording. Start capture only when the user confirms readiness (for example, «listo»). Tell them to begin only after confirming the recorder is active. Notes and spoken markers are optional; let the user control the window.
   - **Direct key capture:** when the app is an instrumented WinForms test build and the WinApp take has a fixed duration, tell the user which shortcuts are recorded. Run `scripts/Record-WinAppReview.ps1` in a dedicated Windows PowerShell process with `-WinAppExe <native-exe> -Hwnd <verified-HWND> -EvidenceDirectory <native-dir> -DurationSec <seconds>`. From WSL, copy the wrapper to the local Windows evidence directory and run that copy. Use the same evidence directory configured in the app and verify `Tab` in the test clip's `keys.ndjson`. The wrapper manages the recording marker; do not create it manually.
   - **Without direct key capture:** for OBS, untimed takes, or builds without the integration, continue with visual evidence and report the gap.
2. Stop the recorder cleanly. On early stop, the keyboard lease can still be active while WinApp finalizes the video. Revoke it by removing `recording.active` if the take ends early; confirm it is absent before resuming sensitive work. Verify playback through the last relevant moment and verify audio if requested. Save a final UI snapshot or screenshot and relevant app log excerpts from the same interval. For WinApp CLI, check `review.frames/manifest.json` for a partial or truncated index even if the MP4 plays through. Keep partial evidence and label any gaps.

## Select evidence for the agent

After capture, run the selector with Python 3.10+ and Pillow from the evidence directory:

- **WinApp CLI:** `python <skill-dir>/scripts/select-evidence.py review.frames > timeline.ndjson`. Resolve image references inside `review.frames`. `elapsedMs` is capture time; use `mediaTimeMs` to seek in the MP4. An in-frame click gives coordinates and time, not the receiving control.
- **OBS:** `python <skill-dir>/scripts/select-evidence.py review.mkv --stills stills > timeline.ndjson` (MP4 also works; FFmpeg 5.1+ must be on PATH). Resolve references inside the new `stills` directory. `mediaTimeMs` is the sampled frame's playback time rounded up to the nearest millisecond. The default 10 FPS is for analysis only; try `--fps 30` with a fresh stills directory if short states matter. If mouse movement dominates, check whether OBS can omit its cursor in the test clip; OBS has no cursor coordinates to mask.
- **App key evidence:** for a wrapped WinApp take, add `--keys keys.ndjson`; the selector uses the frame manifest's timing. For OBS, only import an existing app-side log if the same unpaused take has verified `--recording-start-utc` and `--recording-end-utc` with offsets. This does not enable keyboard capture in OBS. `keyboardWarning` identifies missing or rejected evidence; `outsideVisualCoverage` means there is no corresponding sampled frame. A `keys` entry means the app received a key-down message, not that it handled the action. Its alignment to playback is approximate.

Check the `capture` row for coverage. Read the timeline first; `window` rows contain the strongest local and broad candidates per two seconds, plus available key evidence even when nothing visibly changed. Compare the referenced `before` and `after` images. For text entry, use an image-capable model to compare visible field values, widening the interval or extracting a full-resolution still if needed. The key integration does not record typed characters or read the clipboard. A value appearing is not proof of paste. Mark clipped, masked or unreadable text as unknown. Do not copy sensitive text into the report.

If the timeline fails, is sparse, or misses a short or subtle change, inspect the relevant video segment or raw WinApp index. Keep recordings and raw evidence local. Send only the legible JPEG/PNG and sanitized excerpts needed for each observation; OpenCode V2 does not pass attached video or audio to the model.

## Reproduce and report

1. Replay one agreed scenario with the same test setup when there is enough evidence. Prefer a stable `AutomationId` scoped to the verified window. If a visible control lacks the Invoke pattern, use a click on the verified selector. If the control is absent from the UI Automation tree, use a documented keyboard path or screenshot-verified target in the interactive test session. Report any blocker rather than guessing.
2. Save `report.md` in the evidence directory. For each observation, include timestamp, build, setup, actions, expected and actual results, and relative paths to the selected evidence. Separate what the user reported, what the evidence directly shows, what is inferred or missing, and what the replay confirmed. Leave credentials and sensitive values out of the report. A completed review is not approval to implement fixes or commit changes.
