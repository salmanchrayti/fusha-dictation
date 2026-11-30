"""واجهة موحّدة لمحركات التعرف على الصوت ومعلومات المزودين."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


class TranscriptionError(Exception):
    """رسالة الخطأ تُعرض للمستخدم كما هي (بالعربية)."""


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label_ar: str
    is_cloud: bool
    requires_api_key: bool
    privacy_note_ar: str


class Engine(ABC):
    name = "base"
    is_cloud = False

    def load(self) -> None:
        """تحميل مسبق اختياري."""
        return None

    def unload(self) -> None:
        """تحرير الذاكرة والموارد عند الإيقاف أو تبديل المحرك."""
        return None

    def health_check(self) -> tuple[bool, str]:
        """يتحقق من جاهزية المحرك أو الاتصال دون إرسال تسجيل صوتي."""
        return True, self.describe()

    @abstractmethod
    def transcribe(self, audio: Any, samplerate: int) -> str:
        """يعيد النص الخام (قبل المعالجة اللاحقة)."""

    @abstractmethod
    def describe(self) -> str:
        """وصف قصير للمحرك لعرضه في الواجهة وحالة المحرك."""
