"""إدارة الأسرار ومفاتيح API بأمان عبر Windows Credential Manager مع بديل DPAPI مشفّر محلياً.

لا تُكتب المفاتيح داخل ملف config.json ولا تُسجَّل في ملفات السجلات.
"""
from __future__ import annotations

import base64
import ctypes
import json
import logging
import os
import re
import sys
from ctypes import wintypes
from pathlib import Path

from .constants import APP_ID

log = logging.getLogger(__name__)

CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2

_SECRET_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bgsk_[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"(Ocp-Apim-Subscription-Key\s*[:=]\s*)\S+", re.IGNORECASE),
]

_KNOWN_RUNTIME_SECRETS: set[str] = set()


def _register_known_secret(value: str) -> None:
    if value and len(value) >= 8:
        _KNOWN_RUNTIME_SECRETS.add(value)


def redact_secrets(text: str) -> str:
    """يزيل مفاتيح API والتوكنات من النصوص قبل كتابتها في السجلات."""
    if not text:
        return text
    out = text
    for pat in _SECRET_PATTERNS:
        out = pat.sub(lambda m: (m.group(1) + "[REDACTED]") if m.lastindex else "[REDACTED]", out)
    for sec in list(_KNOWN_RUNTIME_SECRETS):
        if sec in out:
            out = out.replace(sec, "[REDACTED]")
    return out


class _CREDENTIALW(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _target_name(name: str) -> str:
    return f"{APP_ID}/{name.strip()}"


def _vault_path() -> Path:
    override = os.environ.get("FUSHA_DATA_DIR")
    base = Path(override) if override else Path(os.environ.get("APPDATA") or Path.home()) / APP_ID
    base.mkdir(parents=True, exist_ok=True)
    return base / "secrets.dpapi"


def _advapi32():
    if sys.platform != "win32":
        return None
    dll = ctypes.WinDLL("advapi32", use_last_error=True)
    dll.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIALW), wintypes.DWORD]
    dll.CredWriteW.restype = wintypes.BOOL
    dll.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_CREDENTIALW))]
    dll.CredReadW.restype = wintypes.BOOL
    dll.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    dll.CredDeleteW.restype = wintypes.BOOL
    dll.CredFree.argtypes = [ctypes.c_void_p]
    dll.CredFree.restype = None
    return dll


def _dpapi_protect(raw: bytes) -> bytes | None:
    if sys.platform != "win32" or not raw:
        return None
    try:
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
        in_blob = _DATA_BLOB(len(raw), buf)
        out_blob = _DATA_BLOB()
        if not crypt32.CryptProtectData(ctypes.byref(in_blob), APP_ID, None, None, None, 0, ctypes.byref(out_blob)):
            return None
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(out_blob.pbData)
    except Exception:
        return None


def _dpapi_unprotect(cipher: bytes) -> bytes | None:
    if sys.platform != "win32" or not cipher:
        return None
    try:
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        buf = (ctypes.c_ubyte * len(cipher)).from_buffer_copy(cipher)
        in_blob = _DATA_BLOB(len(cipher), buf)
        out_blob = _DATA_BLOB()
        if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
            return None
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            kernel32.LocalFree(out_blob.pbData)
    except Exception:
        return None


def _read_dpapi_vault(name: str) -> str:
    path = _vault_path()
    if not path.is_file():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        b64 = data.get(name.strip())
        if not b64:
            return ""
        plain = _dpapi_unprotect(base64.b64decode(b64))
        if not plain:
            return ""
        val = plain.decode("utf-8", errors="ignore").strip()
        _register_known_secret(val)
        return val
    except Exception:
        return ""


def _write_dpapi_vault(name: str, secret: str) -> bool:
    path = _vault_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}

    clean = (secret or "").strip()
    key = name.strip()
    if not clean:
        data.pop(key, None)
    else:
        enc = _dpapi_protect(clean.encode("utf-8"))
        if enc is None:
            return False
        data[key] = base64.b64encode(enc).decode("ascii")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return True


def read_credential(name: str) -> str:
    """يقرأ قيمة من Windows Credential Manager ثم من خزنة DPAPI المحلية."""
    dll = _advapi32()
    if dll is not None:
        pcred = ctypes.POINTER(_CREDENTIALW)()
        if dll.CredReadW(_target_name(name), CRED_TYPE_GENERIC, 0, ctypes.byref(pcred)):
            try:
                cred = pcred.contents
                size = cred.CredentialBlobSize
                if size and cred.CredentialBlob:
                    raw = ctypes.string_at(cred.CredentialBlob, size)
                    val = raw.decode("utf-16-le", errors="ignore").strip("\x00").strip()
                    if val:
                        _register_known_secret(val)
                        return val
            finally:
                dll.CredFree(pcred)
    return _read_dpapi_vault(name)


def write_credential(name: str, secret: str) -> bool:
    """يحفظ مفتاحاً في Windows Credential Manager مع بديل DPAPI المشفّر عند تعذر الوصول."""
    secret = (secret or "").strip()
    if not secret:
        return delete_credential(name)
    _register_known_secret(secret)

    dll = _advapi32()
    if dll is not None:
        blob = secret.encode("utf-16-le")
        buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        cred = _CREDENTIALW(
            Flags=0,
            Type=CRED_TYPE_GENERIC,
            TargetName=_target_name(name),
            Comment="Fusha Dictation API Credential",
            CredentialBlobSize=len(blob),
            CredentialBlob=buf,
            Persist=CRED_PERSIST_LOCAL_MACHINE,
            AttributeCount=0,
            Attributes=None,
            TargetAlias=None,
            UserName=APP_ID,
        )
        if dll.CredWriteW(ctypes.byref(cred), 0):
            return True
        log.debug("تعذر حفظ %s في Credential Manager (err=%s)؛ استخدام خزنة DPAPI.", name, ctypes.get_last_error())

    return _write_dpapi_vault(name, secret)


def delete_credential(name: str) -> bool:
    """يحذف مفتاحاً من Windows Credential Manager وخزنة DPAPI."""
    ok_cred = True
    dll = _advapi32()
    if dll is not None:
        ok = bool(dll.CredDeleteW(_target_name(name), CRED_TYPE_GENERIC, 0))
        err = ctypes.get_last_error()
        ok_cred = ok or err == 1168
    ok_dpapi = _write_dpapi_vault(name, "")
    return ok_cred or ok_dpapi


def get_secret(cred_name: str, env_var: str | None = None) -> str:
    """يبحث عن المفتاح في المخزن الآمن ثم في متغيرات البيئة (بما فيها .env)."""
    val = read_credential(cred_name)
    if val:
        return val
    if env_var:
        env_val = (os.environ.get(env_var) or "").strip()
        if env_val:
            _register_known_secret(env_val)
            return env_val
    return ""


def set_secret(cred_name: str, value: str, env_var: str | None = None) -> bool:
    """يحفظ المفتاح في المخزن الآمن ويحدّث البيئة الجارية للجلسة الحالية."""
    clean = (value or "").strip()
    if env_var:
        if clean:
            os.environ[env_var] = clean
        else:
            os.environ.pop(env_var, None)
    return write_credential(cred_name, clean)


def has_secret(cred_name: str, env_var: str | None = None) -> bool:
    return bool(get_secret(cred_name, env_var))
