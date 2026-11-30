---
name: Narrated Desktop Review
description: Record a user's manual review or bug demonstration in a native Windows app (WinForms, WPF, WinUI or Win32) and turn it into reproducible steps with timestamped evidence.
---

# Narrated Desktop Review

The user drives the app. The agent prepares evidence and replays an agreed scenario only after capture.

## Prepare

1. Read the project's instructions. Identify the build or running test instance, test profile, and disposable dataset. Resolve WinApp CLI in the interactive Windows user session. From WSL, call the Windows executable through interop and convert file paths with `wslpath -w`. Use [WinApp CLI's UI Automation reference](https://github.com/microsoft/WinAppCli/blob/v0.8.0/docs/ui-automation.md) and the installed CLI's `--help`.
2. Use `winapp ui list-windows -a <PID> --json` to verify the process and window handle (HWND). Save `winapp ui inspect -w <HWND> --interactive --json` as the initial snapshot. Keep evidence in a fresh local directory outside the repository.
3. Agree on what to record. For video with typed or separately dictated notes, use `winapp ui record -w <HWND> --cursor --duration-sec <seconds> --output <file.mp4>` or let the user stop an interactive recording with Ctrl+C. For live voice, use [OBS Window Capture](https://obsproject.com/kb/window-capture-sources) and enable only the intended audio sources. Use WinApp CLI for UI snapshots in either case.
4. When the user is ready, make a short test clip. Confirm the target, click visibility when needed, required dialogs, and the mic track if requested. If a modal is missing, select that window separately in OBS or use WinApp CLI's `--capture-screen` only after checking what else is visible inside the target bounds. Use fictitious data and pause recording for confidential content. Fix any capture issue before starting the review.

## Capture

1. Agree how to signal the end and who will stop the recording. Start capture only when the user confirms readiness. Ask them to show what they did, what they expected, and what happened. Note timestamps relative to the video start or use spoken markers. Let the user control the window without agent input during the demonstration.
2. Stop the recorder cleanly when the user finishes or cancels. Verify playback through the last relevant moment and verify audio if requested. Save a final UI snapshot or screenshot and relevant app log excerpts from the same interval. Keep partial evidence and label any gaps.

## Reproduce and report

1. Replay one agreed scenario with the same test setup when there is enough evidence. Prefer a stable `AutomationId` scoped to the verified window. If a visible control lacks the Invoke pattern, use a click on the verified selector. If the control is absent from the UI Automation tree, use a documented keyboard path or screenshot-verified target in the interactive test session. Report any blocker rather than guessing.
2. Save `report.md` in the evidence directory. For each observation, include timestamp, build, setup, actions, expected and actual results, and relative evidence paths. Separate what the user reported, what the capture shows, and what the replay confirmed. Leave credentials and sensitive values out of the report. A completed review is not approval to implement fixes or commit changes.
