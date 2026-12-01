"""سجل النصوص المُدخلة (نص فقط، بلا صوت) في ملف JSONL محلي."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime
from pathlib import Path


class History:
    def __init__(self, path: Path, cfg: dict):
        self.path = path
        self.enabled = bool(cfg.get("enabled", True))
        try:
            self.max_entries = max(0, int(cfg.get("max_entries", 200)))
        except (TypeError, ValueError):
            self.max_entries = 200
        self._lock = threading.Lock()

    @staticmethod
    def _legacy_id(line: str, index: int) -> str:
        """Stable ID for a pre-ID JSONL entry, based on its stored line and position."""
        return uuid.uuid5(uuid.NAMESPACE_URL, f"fusha-history-legacy:{index}:{line}").hex

    @classmethod
    def _entry_id(cls, entry: dict, line: str, index: int) -> str:
        value = entry.get("id")
        return value if isinstance(value, str) and value else cls._legacy_id(line, index)

    def _atomic_write(self, lines: list[str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        content = "\n".join(lines)
        if content:
            content += "\n"
        fd, temp_name = tempfile.mkstemp(prefix=f".{self.path.name}.", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass

    def add(self, text: str, engine: str, seconds: float) -> None:
        if not self.enabled or not text:
            return
        entry = {
            "id": uuid.uuid4().hex,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "text": text,
            "engine": engine,
            "seconds": round(seconds, 1),
        }
        with self._lock:
            lines = self._read_lines()
            lines.append(json.dumps(entry, ensure_ascii=False))
            lines = [] if self.max_entries == 0 else lines[-self.max_entries:]
            self._atomic_write(lines)

    def recent(self, n: int = 50) -> list[dict]:
        if n <= 0:
            return []
        with self._lock:
            lines = self._read_lines()
            items = []
            for index, line in enumerate(lines):
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                entry["id"] = self._entry_id(entry, line, index)
                items.append(entry)
            return items[-n:]

    def _read_lines(self) -> list[str]:
        try:
            return [line for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
        except OSError:
            return []

    def delete_by_id(self, entry_id: str) -> bool:
        """Delete exactly one history row by its stable ID."""
        if not entry_id:
            return False
        with self._lock:
            lines = self._read_lines()
            for index, line in enumerate(lines):
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                if self._entry_id(entry, line, index) == entry_id:
                    del lines[index]
                    self._atomic_write(lines)
                    return True
            return False

    def delete_at(self, index: int) -> bool:
        """Compatibility API: delete a physical non-empty JSONL line by index."""
        with self._lock:
            lines = self._read_lines()
            if index < 0 or index >= len(lines):
                return False
            del lines[index]
            self._atomic_write(lines)
            return True

    def clear(self) -> None:
        """يمسح جميع إدخالات السجل المحلي."""
        with self._lock:
            self._atomic_write([])
