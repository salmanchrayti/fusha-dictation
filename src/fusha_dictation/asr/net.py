"""أدوات HTTP صغيرة بلا مكتبات خارجية (لتقليل حجم الملف التنفيذي)."""
from __future__ import annotations

import urllib.error
import urllib.request
import uuid

from .base import TranscriptionError


def encode_multipart(fields: dict[str, str], files: dict[str, tuple[str, bytes, str]]):
    boundary = uuid.uuid4().hex
    parts: list[bytes] = []
    for key, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode("utf-8")
        )
    for key, (filename, content, ctype) in files.items():
        parts.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"; '
                f'filename="{filename}"\r\nContent-Type: {ctype}\r\n\r\n'
            ).encode("utf-8")
        )
        parts.append(content)
        parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _handle_http_error(exc: urllib.error.HTTPError) -> TranscriptionError:
    body = exc.read().decode("utf-8", "replace")[:300]
    if exc.code in (401, 403):
        return TranscriptionError("رفضت الخدمة السحابية المفتاح (401/403). تحقق من صحة المفتاح والصلاحيات.")
    if exc.code == 429:
        return TranscriptionError("تجاوزت حد الاستخدام أو الرصيد في الخدمة السحابية (429).")
    return TranscriptionError(f"رفض الخادم الطلب (HTTP {exc.code}): {body}")


def http_post(url: str, data: bytes, headers: dict[str, str], timeout: float) -> bytes:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise _handle_http_error(exc) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TranscriptionError(f"تعذر الاتصال بالخدمة السحابية: {exc}") from exc


def http_get(url: str, headers: dict[str, str], timeout: float) -> bytes:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise _handle_http_error(exc) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TranscriptionError(f"تعذر الاتصال بالخدمة السحابية: {exc}") from exc
