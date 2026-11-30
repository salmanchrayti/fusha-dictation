"""غلاف توافقي للمؤشر البصري فوق UIManager الموحّد."""
from __future__ import annotations

from .states import State
from .ui import UIManager


class Overlay:
    def __init__(self, controller=None):
        self._ui = UIManager(controller)

    @property
    def enabled(self) -> bool:
        return self._ui.enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._ui.enabled = bool(value)

    def start(self) -> None:
        self._ui.start()

    def show(self, state: State, text: str, autohide: float | None = None) -> None:
        self._ui.show_pill(state, text, autohide)

    def hide(self) -> None:
        self._ui.hide_pill()

    def set_state(self, state: State, text: str = "") -> None:
        self._ui.set_floating_state(state, text)

    def show_history(self, items: list[dict]) -> None:
        self._ui.show_history(items)

    def show_main(self) -> None:
        self._ui.show_main()

    def show_settings(self) -> None:
        self._ui.show_settings()

    def show_wizard(self) -> None:
        self._ui.show_wizard()

    def show_about(self) -> None:
        self._ui.show_about()

    def stop(self) -> None:
        self._ui.stop()
