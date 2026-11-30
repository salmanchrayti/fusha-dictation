"""سجل النصوص المُدخلة (نص فقط، بلا صوت) في ملف JSONL محلي."""
from __future__ import annotations

import json
import threading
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

    def add(self, text: str, engine: str, seconds: float) -> None:
        if not self.enabled or not text:
            return
        entry = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "text": text,
            "engine": engine,
            "seconds": round(seconds, 1),
        }
        with self._lock:
            lines = self._read_lines()
            lines.append(json.dumps(entry, ensure_ascii=False))
            if self.max_entries == 0:
                lines = []
            else:
                lines = lines[-self.max_entries:]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            content = "\n".join(lines)
            self.path.write_text(content + ("\n" if content else ""), encoding="utf-8")

    def recent(self, n: int = 50) -> list[dict]:
        if n <= 0:
            return []
        with self._lock:
            items = []
            for line in self._read_lines()[-n:]:
                try:
                    items.append(json.loads(line))
                except ValueError:
                    continue
            return items

    def _read_lines(self) -> list[str]:
        try:
            return [line for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
        except OSError:
            return []
    def delete_at(self, index: int) -> bool:
        """يحذف إدخالاً واحداً حسب فهرسه في الترتيب الزمني (الأقدم أولاً)."""
        with self._lock:
            lines = self._read_lines()
            if index < 0 or index >= len(lines):
                return False
            del lines[index]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            content = "\n".join(lines)
            self.path.write_text(content + ("\n" if content else ""), encoding="utf-8")
            return True

    def clear(self) -> None:
        """يمسح جميع إدخالات السجل المحلي."""
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text("", encoding="utf-8")

