# Linux port status — Fusha Dictation

**Status: planned / not yet supported.** This repository snapshot is not a Linux-ready release and must not be advertised as such.

The UI is based on Tkinter and the local Moonshine path can use `sounddevice`, but several platform integrations in this codebase are Windows-specific:

- `audio.py`: the fallback recorder and device enumeration use WinMM / Kernel32; Linux needs a tested PortAudio (`sounddevice`) capture path and device selection.
- `injector.py`: text insertion currently relies on Win32 `SendInput` / clipboard APIs. Linux needs a documented backend (for example, Wayland portal/desktop-specific support and an X11 implementation where appropriate). Wayland global input injection is restricted and cannot be promised generically.
- `hotkeys.py`: global shortcuts use Win32 `RegisterHotKey`; Linux requires desktop-environment-aware shortcut registration or a supported library, with explicit X11/Wayland limitations.
- `tray.py`: a `pystray` backend exists, but its behavior must be tested across supported Linux desktop environments and packaged with the required indicator/AppIndicator support.
- `autostart.py`: Linux should use XDG autostart desktop entries rather than the Windows Run registry.
- `app.py` and startup paths must avoid direct Win32 foreground-window calls outside a platform adapter.

## Proposed first Linux target

Start with Ubuntu LTS on X11 and one explicitly tested desktop environment. Then assess Wayland separately. Do not claim universal Linux support until microphone capture, text insertion, hotkeys, tray menu, autostart, model download, and clean shutdown have integration tests on real Linux sessions.

## Future build and user documentation

Once the platform adapters pass tests, add a Linux build workflow and publish a tested AppImage or `.deb` (not merely a Python source archive). The README should then include end-user installation instructions and a separate developer section for creating a virtual environment, installing dependencies, running `python -m fusha_dictation`, and building the package.
