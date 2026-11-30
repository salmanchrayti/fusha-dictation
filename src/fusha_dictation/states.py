"""حالات التطبيق (نص عربي للعرض + لون المؤشر)."""
from enum import Enum


class State(Enum):
    LOADING = ("جاري تحميل المحرك…", "#6b7280")
    READY = ("جاهز", "#16a34a")
    LISTENING = ("جاري الاستماع…", "#dc2626")
    PROCESSING = ("جاري المعالجة…", "#f59e0b")
    DONE = ("تم الإدخال", "#2563eb")
    NOTICE = ("تنبيه", "#6b7280")
    ERROR = ("حدث خطأ", "#7f1d1d")

    @property
    def label(self) -> str:
        return self.value[0]

    @property
    def color(self) -> str:
        return self.value[1]
