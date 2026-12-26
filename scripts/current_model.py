"""Read the server model for the latest completed response of this active turn."""

import ctypes
import json
import os
import re
import time
from ctypes import wintypes
from pathlib import Path
from uuid import UUID


def active_response(log, thread_id):
    with log.open("rb") as stream:
        end = stream.seek(0, os.SEEK_END)
        size = 65536
        while True:
            start = max(0, end - size)
            stream.seek(start)
            lines = stream.read(end - start).splitlines()
            if start:
                lines = lines[1:]
            if not start or any(b'"task_started"' in line for line in lines):
                break
            size *= 2

    turn_id = response_id = None
    for line in lines:
        if not line.strip():
            continue
        event = json.loads(line)
        payload = event.get("payload", {})
        kind = event.get("type")
        if kind == "event_msg":
            if payload.get("type") == "task_started":
                turn_id = payload.get("turn_id")
                response_id = None
            elif payload.get("type") in ("task_complete", "turn_aborted"):
                if payload.get("turn_id") == turn_id:
                    turn_id = response_id = None
        elif kind == "turn_context" and payload.get("turn_id") != turn_id:
            turn_id = response_id = None
        elif kind == "token_usage_record" and turn_id:
            if payload.get("thread_id") == thread_id and payload.get("turn_id") == turn_id:
                response_id = payload.get("response_id")
    return response_id


RESPONSE_ID = re.compile(
    r"(?:resp_[A-Za-z0-9_-]{10,160}|[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12})"
)


def lookup(response_id):
    if not isinstance(response_id, str) or not RESPONSE_ID.fullmatch(response_id):
        return None

    # Open an existing, user-restricted mapping read-only. Never create one on a miss.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.OpenFileMappingW.restype = wintypes.HANDLE
    kernel.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                     wintypes.DWORD, ctypes.c_size_t]
    kernel.MapViewOfFile.restype = ctypes.c_void_p
    kernel.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    read = 4  # FILE_MAP_READ
    handle = kernel.OpenFileMappingW(read, False, "Local\\CodexFooter.v1." + response_id)
    if not handle:
        return None
    try:
        view = kernel.MapViewOfFile(handle, read, 0, 0, 256)
        if not view:
            return None
        try:
            length = ctypes.c_ubyte.from_address(view).value
            model = ctypes.string_at(view + 1, length).decode("ascii")
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,199}", model):
                return model
        finally:
            kernel.UnmapViewOfFile(view)
    finally:
        kernel.CloseHandle(handle)
    return None


def current_model():
    thread_id = os.getenv("CODEX_THREAD_ID") or os.getenv("CODEX_SESSION_ID")
    if not thread_id or str(UUID(thread_id)) != thread_id:
        return None
    root = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    logs = list((root / "sessions").rglob(f"rollout-*-{thread_id}.jsonl"))
    if len(logs) != 1:
        return None

    for delay in (0, 0.1, 0.25):
        if delay:
            time.sleep(delay)
        try:
            response = active_response(logs[0], thread_id)
            model = lookup(response)
        except (ValueError, AttributeError):
            continue
        if model:
            return model
    return None


if __name__ == "__main__":
    try:
        print(current_model() or "UNKNOWN")
    except (OSError, ValueError, AttributeError):
        print("UNKNOWN")
