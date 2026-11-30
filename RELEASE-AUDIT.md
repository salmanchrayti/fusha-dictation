# Fusha Dictation 1.1.0 — Repair and Release Audit

Audit date: 2026-11-30

## Environment used

- OS: Linux container (not Windows)
- Python: 3.13.5
- `pytest`: available
- `ruff`: not installed; package installation was attempted but the environment had no network/DNS access
- PyInstaller: not installed
- Windows PowerShell / PowerShell 7: unavailable
- Inno Setup 6 (`ISCC.exe`): unavailable
- `moonshine-voice`, `sounddevice`: not installed in this environment

The project documentation continues to target Windows 10/11 and Python 3.10–3.12. This audit environment is not a substitute for the project's Windows 3.11 release environment.

## Changes made

- `src/fusha_dictation/hotkeys.py`: marked the imported `test_hotkey_available` helper with `__test__ = False`, preventing pytest from collecting the helper as a test while preserving its public name, signature, and behavior.
- `src/fusha_dictation/history.py`: renamed the ambiguous comprehension variable `l` to `line`.
- `src/fusha_dictation/injector.py`: removed only the unused local `win32clipboard` import in `_set_text`; clipboard access remains through `_open_clipboard`, and imports used by `_paste` and `_open_clipboard` remain intact.
- `src/fusha_dictation/asr/moonshine.py`: added a local Moonshine Tiny Arabic engine using the official Moonshine Voice runtime, CPU inference, explicit first-download consent, local model caching, Arabic token-rate configuration, and hotword/context support.
- `src/fusha_dictation/asr/local_whisper.py`: removed from the active engine path; local recognition now uses Moonshine rather than Whisper.
- `tests/test_hotkey_parse.py`: added a regression test for pytest collection behavior.
- `tests/test_asr_and_flow.py`: added tests for cached offline model loading and refusal to download without explicit consent.
- `build/build_exe.ps1`: made the build script compatible with Windows PowerShell 5.1 as well as PowerShell 7+, with explicit external-command exit-code checks and robust Inno Setup path discovery.
- `build/fusha_dictation.spec`: corrected the bundled edition marker filename/location and made missing Offline collection dependencies fail the build rather than being silently skipped.
- `build/installer.iss`: replaced invalid non-hexadecimal AppId suffixes with distinct valid GUIDs for Lite and Offline.
- `requirements-offline.txt` and `pyproject.toml`: replaced the old faster-whisper stack with the pinned `moonshine-voice==0.1.6` runtime; retained NumPy and sounddevice for audio capture/conversion.
- `README.md`: documented Moonshine Tiny Arabic provisioning, its compact model download, an independent WAV smoke-test command, and offline operation; updated build commands for Windows PowerShell 5.1.
- `tools/test_moonshine.py`: added a standalone WAV transcription check to verify the real runtime and model on the target Windows machine.
- `build/fusha_dictation.spec`: changed Offline packaging collection to include Moonshine Voice and its native runtime.
- `src/fusha_dictation/ui/wizard.py`: replaced the fixed, non-resizable setup dialog body with a vertically scrollable Canvas/Scrollbar viewport; added mouse-wheel support, responsive sizing, and kept the navigation footer visible. The wizard can now be resized and its content can be scrolled instead of being clipped below the fold.
- `tests/test_wizard_and_ui.py`: added UI regression assertions for the scroll canvas, scrollbar, and resizable wizard window (these assertions run when a Tk display is available).

## Executed checks

| Check | Result |
|---|---|
| Baseline `pytest -q` before repair | 38 passed, 3 skipped, 1 collection error, 5 subtests passed |
| Final `pytest -q` after Moonshine integration | **42 passed, 3 skipped, 5 subtests passed** |
| `PYTHONPATH=src python -m unittest discover -s tests -v` | **45 tests OK, 3 skipped** |
| `python -m compileall -q src tests tools` | **Passed** |
| Compile PyInstaller spec as Python source | **Passed syntax compilation** |
| CLI `--version` and `--edition` with `PYTHONPATH=src` | **Passed** |

Skipped pytest checks:

- Windows Credential Manager/DPAPI integration (Windows-only).
- Real Windows clipboard integration (Windows-only).
- Tk UI integration (no graphical display available in the container).

## Checks not executable here

- `ruff check src tests`: not run; Ruff is absent and could not be installed because network access/DNS was unavailable. The two specifically reported Ruff findings were corrected by inspection, but a full Ruff pass is **not claimed**.
- Lite and Offline PyInstaller builds: not run; PyInstaller is absent, and this environment is not Windows.
- Inno Setup installer builds: not run; Inno Setup 6 is absent.
- PowerShell 5.1 script execution: not run; neither Windows PowerShell nor PowerShell 7 is available in this container.
- Real microphone capture, Windows global hotkey registration, Clipboard paste/restore, GUI interaction, and EXE launch on a clean Windows machine: not run.
- Tk GUI regression assertions, including actual scrollbar and mouse-wheel interaction: not run because the container has no graphical display (`couldn't connect to display :0`). The source compiles and the UI test is collected, but its Tk integration case is skipped in this environment.
- Actual Arabic speech-recognition accuracy and speed: not measured; the Moonshine package/model could not be downloaded in this network-isolated environment, and no user audio sample was supplied.
- The Moonshine adapter was tested with mocked runtime objects; real native runtime execution still needs a Windows smoke test.

## Release status

The source tree and tests have been repaired and packaged. The ZIP is a source/rebuild deliverable, **not a verified Windows binary release**. EXE and installer artifacts were not produced, and Windows production readiness still requires the Windows build and hardware checks listed above.
