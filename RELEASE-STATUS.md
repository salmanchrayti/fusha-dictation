# Release status — v1.1.0

## Verified in the current Linux workspace

- `pytest -q`: 47 passed, 3 skipped, 5 subtests passed (verified during release-source review).
- `python -m compileall -q src tools build`: passed.
- GitHub Actions workflow YAML: parsed successfully.
- The source includes the Moonshine Offline engine, application icon, PyInstaller spec, Windows build script, Inno Setup installer script, and GitHub Actions workflow.

## Build safeguards added

- The Windows build script removes stale output folders/installers before rebuilding, checks that each expected EXE/installer exists and is not empty/tiny, and runs a silent frozen-app smoke test.
- The silent smoke test checks the packaged Offline runtime imports (`moonshine_voice`, `numpy`, and `sounddevice`) without requiring a console window.
- GitHub Actions verifies all four release deliverables before uploading artifacts or creating a GitHub Release.

## Floating dictation update in this source package

- Added a persistent, draggable microphone control. It is configured as a no-activate topmost window so it can receive clicks without taking keyboard focus from the target text field.
- Clicking the floating microphone toggles recording; the control changes color for listening/processing states.
- The foreground target window is captured again at stop time and restored before text injection, allowing the user to choose the destination field while recording.
- Replaced the generated application icon with the emerald/ivory/gold microphone design in multi-size ICO format.
- Reused the same branded icon in the floating microphone control, with a small state dot for listening/processing/error.
- Refined the main window palette, header branding, spacing, and usage guidance.
- Improved the native Win32 tray icon loader using multi-size ICO resources, checked Shell_NotifyIcon registration, and re-registers the icon after Explorer broadcasts `TaskbarCreated`. Added documentation for the Windows setting that keeps the icon outside the hidden-icons flyout.


## Additional UI/model-management work in this source update

- Settings window is resizable and each settings tab has a vertical scroll area.
- Offline settings provide an explicit, confirmation-gated button to download and prepare the approximately 29 MB Moonshine Tiny Arabic model. The model is downloaded through the existing Moonshine Voice runtime; no separate Python/pip installation is required for end users of the Offline package.
- Main-window footer and About dialog display the developer credit: سلمان شرايطي / Salman Chrayti.
- Windows window icon setup now assigns a stable AppUserModelID and supplies high-resolution iconphoto images as well as the multi-size ICO.
- README and changelog describe the model-download flow and distinguish bundled runtime dependencies from separately downloaded model weights.

## Not yet verified — requires Windows/GitHub

- Ruff lint: not run here because Ruff is unavailable in this workspace.
- Native Windows EXE build, installer build, tray icon visibility/recovery, floating-button click behavior, focus preservation, and actual GUI/audio operation: not run here; this workspace is Linux and has no Windows runner.
- GitHub publication and Actions execution: not performed; no authenticated GitHub remote is connected to this workspace.

**Do not describe the Windows EXEs or installers as built until the Windows GitHub Actions run succeeds.** A successful smoke test checks the frozen executable startup and packaged imports; it does not replace a manual test of the GUI, microphone, model download, and real Arabic transcription on Windows.
