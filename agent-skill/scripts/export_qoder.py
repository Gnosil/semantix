#!/usr/bin/env python3
"""Export Qoder Desktop main-session JSONL transcripts to Semantix JSONL.

Uses only the Python standard library. Reads Qoder transcripts read-only,
strips hidden reasoning/tool/host-injected blocks, redacts common secrets,
writes normalized JSONL atomically with private permissions, and optionally
runs `semantix extract` into a shared user-scoped store.
"""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class LockError(RuntimeError):
    """Raised when another exporter instance already holds the output-dir lock."""


_SYSTEM_REMINDER_RE = re.compile(
    r"<system-reminder\b[^>]*>.*?</system-reminder>",
    flags=re.IGNORECASE | re.DOTALL,
)

_REDACTION_PATTERNS = (
    # PEM private keys
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    # Credential-bearing URLs (e.g. https://user:pass@host)
    (
        re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@"),
        r"\1[REDACTED_CREDENTIALS]@",
    ),
    # Bearer tokens
    (
        re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}\b", flags=re.IGNORECASE),
        "Bearer [REDACTED_TOKEN]",
    ),
    # JWTs (three base64url segments starting with eyJ)
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        "[REDACTED_JWT]",
    ),
    # Provider / cloud API keys & tokens
    (
        re.compile(
            r"\b(?:"
            r"sk-ant-[A-Za-z0-9_-]{20,}|"
            r"sk-[A-Za-z0-9_-]{20,}|"
            r"gh[pousr]_[A-Za-z0-9]{20,}|"
            r"github_pat_[A-Za-z0-9_]{20,}|"
            r"glpat-[A-Za-z0-9_-]{20,}|"
            r"AKIA[0-9A-Z]{16}|"
            r"ASIA[0-9A-Z]{16}|"
            r"xox[baprs]-[A-Za-z0-9-]{10,}|"
            r"AIza[0-9A-Za-z_-]{35}"
            r")\b"
        ),
        "[REDACTED_KEY]",
    ),
    # Generic password / secret / token assignments
    (
        re.compile(
            r"(?i)\b(password|passwd|pwd|api[_-]?key|secret[_-]?key|client[_-]?secret|"
            r"access[_-]?token|refresh[_-]?token|auth[_-]?token)\b(\s*[:=]\s*[\"']?)([^\s\"';,]{8,})([\"']?)"
        ),
        r"\1\2[REDACTED_SECRET]\4",
    ),
)

_SAFE_SESSION_ID_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_text(text):
    """Strip host-injected reminder blocks and redact secrets."""
    cleaned = _SYSTEM_REMINDER_RE.sub("", text)
    for pattern, repl in _REDACTION_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned.strip()


def normalize_event(value):
    """Convert one Qoder JSONL event into a Semantix message, or None to skip."""
    if not isinstance(value, dict):
        raise ValueError("event JSON must be an object")
    event_type = value.get("type")
    if event_type not in ("user", "assistant"):
        return None
    if value.get("isMeta") or value.get("isSidechain"):
        return None
    if event_type == "user":
        if value.get("toolUseResult") or value.get("sourceToolAssistantUUID"):
            return None
    msg = value.get("message")
    if not isinstance(msg, dict):
        raise ValueError("conversation event requires a message object")
    role = msg.get("role", event_type)
    if role not in ("user", "assistant") or role != event_type:
        return None
    content = msg.get("content", "")
    if isinstance(content, str):
        raw_text = content
    elif isinstance(content, list):
        parts = []
        for block in content:
            if not isinstance(block, dict):
                raise ValueError("content block must be an object")
            if block.get("type") in ("text", "output_text"):
                text = block.get("text")
                if not isinstance(text, str):
                    raise ValueError("text content block requires string text")
                parts.append(text)
        raw_text = "\n".join(parts)
    else:
        raise ValueError("message.content must be a string or content-block list")
    cleaned = sanitize_text(raw_text)
    if not cleaned:
        return None
    return {"role": role, "content": cleaned}


def parse_transcript_bytes(data):
    """Parse raw Qoder JSONL bytes into normalized Semantix messages."""
    text = data.decode("utf-8-sig")
    messages = []
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
            normalized = normalize_event(event)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"invalid event at line {line_no} ({type(exc).__name__})") from None
        if normalized is not None:
            messages.append(normalized)
    return messages


def discover_sessions(source_dir):
    """Yield (rel_key, session_id, path) for main-session JSONL files only.

    Layout: <source_dir>/<encoded-workspace>/<session-uuid>.jsonl.
    Never recurses into <session-uuid>/subagents/ or deeper subdirectories.
    """
    if not source_dir.exists() or not source_dir.is_dir():
        return []
    found = []
    for workspace_dir in sorted(source_dir.iterdir(), key=lambda p: p.name):
        if workspace_dir.is_symlink() or not workspace_dir.is_dir():
            continue
        for entry in sorted(workspace_dir.iterdir(), key=lambda p: p.name):
            if entry.is_symlink() or not entry.is_file() or entry.suffix != ".jsonl":
                continue
            rel_key = f"{workspace_dir.name}/{entry.name}"
            found.append((rel_key, entry.stem, entry))
    return found


def safe_session_label(session_id):
    cleaned = _SAFE_SESSION_ID_RE.sub("-", session_id).strip(".-")
    if not cleaned:
        cleaned = hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:16]
    return f"qoder-{cleaned}"


def output_filename(rel_key):
    digest = hashlib.sha256(rel_key.encode("utf-8")).hexdigest()[:24]
    return f"qoder-{digest}.jsonl"


def _write_private_atomic(target_path, content_bytes):
    target_path = Path(target_path)
    fd, tmp_name = tempfile.mkstemp(prefix=".qoder-", dir=target_path.parent)
    tmp_path = Path(tmp_name)
    try:
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(content_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_path, target_path)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


@contextmanager
def _nonblocking_lock(lock_path):
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if os.name != "nt":
            os.fchmod(fd, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise LockError(f"export directory is locked: {lock_path}") from None
        else:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError:
                raise LockError(f"export directory is locked: {lock_path}") from None
        try:
            yield
        finally:
            if os.name != "nt":
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
    finally:
        os.close(fd)


def _load_or_init_state(state_path, source_dir, target_store):
    if not state_path.exists():
        return (
            {
                "version": 1,
                "source_dir": str(source_dir),
                "store": target_store,
                "sessions": {},
            },
            False,
        )
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise ValueError(f"invalid export state: {exc}") from None
    if (
        not isinstance(state, dict)
        or state.get("version") != 1
        or state.get("source_dir") != str(source_dir)
        or state.get("store") != target_store
        or not isinstance(state.get("sessions"), dict)
    ):
        raise ValueError(
            "invalid export state or different source_dir/store/export mode; "
            "use a separate output directory"
        )
    return (
        {
            "version": 1,
            "source_dir": state["source_dir"],
            "store": state["store"],
            "sessions": {k: dict(v) for k, v in state["sessions"].items() if isinstance(v, dict)},
        },
        True,
    )


def export(
    source_dir,
    output_dir,
    sessions=None,
    min_age_seconds=120.0,
    include_existing=False,
    extractor=None,
    store=None,
    project="qoder",
    now=None,
):
    """Export Qoder main-session transcripts incrementally and idempotently."""
    source_dir = Path(source_dir).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    state_path = output_dir / "state.json"
    lock_path = output_dir / ".lock"
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"source directory not found: {source_dir}")
    if extractor:
        if store is None:
            raise ValueError("extraction requires --store")
        resolved_store = Path(store).expanduser().resolve()
        if resolved_store in {source_dir, state_path, lock_path}:
            raise ValueError("store path must be separate from source and export state")
        target_store = str(resolved_store)
    else:
        target_store = None

    output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        os.chmod(output_dir, 0o700)

    current_time = time.time() if now is None else float(now)
    selected = set(sessions) if sessions else None

    report = {
        "files": [],
        "sessions": 0,
        "messages": 0,
        "unchanged": 0,
        "skipped_existing": 0,
        "active": 0,
        "empty": 0,
        "errors": [],
    }

    with _nonblocking_lock(lock_path):
        state, had_state = _load_or_init_state(state_path, source_dir, target_store)
        discovered = discover_sessions(source_dir)
        if selected is not None:
            available_ids = {sid for _, sid, _ in discovered}
            missing = sorted(selected - available_ids)
            if missing:
                raise ValueError(f"requested session not found: {', '.join(missing)}")

        cold_skip = (not had_state) and (not include_existing) and (selected is None)
        state_dirty = not had_state

        for rel_key, session_id, transcript_path in discovered:
            if selected is not None and session_id not in selected:
                continue

            try:
                stat_res = transcript_path.stat()
            except OSError as exc:
                report["errors"].append({"session": session_id, "error": f"stat failed: {exc}"})
                continue

            if cold_skip:
                try:
                    raw = transcript_path.read_bytes()
                except OSError as exc:
                    report["errors"].append({"session": session_id, "error": f"read failed: {exc}"})
                    continue
                sha = hashlib.sha256(raw).hexdigest()
                state["sessions"][rel_key] = {
                    "session_id": session_id,
                    "status": "skipped",
                    "source_sha256": sha,
                    "exported_sha256": None,
                    "output_file": None,
                    "last_error": None,
                }
                report["skipped_existing"] += 1
                state_dirty = True
                continue

            # Stability gate: skip recently modified (active) sessions and retry later.
            if min_age_seconds > 0 and (current_time - stat_res.st_mtime) < min_age_seconds:
                report["active"] += 1
                continue

            try:
                raw = transcript_path.read_bytes()
            except OSError as exc:
                prev = dict(state["sessions"].get(rel_key, {}))
                prev.update({"session_id": session_id, "status": "error", "last_error": f"read failed: {exc}"})
                state["sessions"][rel_key] = prev
                report["errors"].append({"session": session_id, "error": f"read failed: {exc}"})
                state_dirty = True
                continue

            source_sha = hashlib.sha256(raw).hexdigest()
            prev = state["sessions"].get(rel_key)
            if (
                prev is not None
                and prev.get("status") in ("exported", "skipped", "empty")
                and prev.get("source_sha256") == source_sha
            ):
                report["unchanged"] += 1
                continue

            try:
                messages = parse_transcript_bytes(raw)
            except (ValueError, UnicodeDecodeError) as exc:
                err_msg = str(exc)
                updated = dict(prev) if prev else {"session_id": session_id, "exported_sha256": None, "output_file": None}
                updated["session_id"] = session_id
                updated["status"] = "error"
                updated["last_error"] = err_msg
                # Do NOT advance source_sha256 on failure so subsequent runs retry.
                state["sessions"][rel_key] = updated
                report["errors"].append({"session": session_id, "error": err_msg})
                state_dirty = True
                continue

            if not messages:
                updated = dict(prev) if prev else {"session_id": session_id, "exported_sha256": None, "output_file": None}
                updated.update(
                    {
                        "session_id": session_id,
                        "status": "empty",
                        "source_sha256": source_sha,
                        "last_error": None,
                    }
                )
                state["sessions"][rel_key] = updated
                report["empty"] += 1
                state_dirty = True
                continue

            normalized_bytes = "".join(
                json.dumps(m, ensure_ascii=False, separators=(",", ":")) + "\n" for m in messages
            ).encode("utf-8")
            norm_sha = hashlib.sha256(normalized_bytes).hexdigest()

            if prev is not None and prev.get("status") == "exported" and prev.get("exported_sha256") == norm_sha:
                # Only non-visible events (thinking/tool/meta) were appended.
                updated = dict(prev)
                updated["source_sha256"] = source_sha
                updated["last_error"] = None
                state["sessions"][rel_key] = updated
                report["unchanged"] += 1
                state_dirty = True
                continue

            dest_path = output_dir / output_filename(rel_key)
            fd, tmp_name = tempfile.mkstemp(prefix=".qoder-stage-", dir=output_dir)
            staged_path = Path(tmp_name)
            try:
                if os.name != "nt":
                    os.fchmod(fd, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(normalized_bytes)
                    stream.flush()
                    os.fsync(stream.fileno())

                if extractor:
                    cmd = [
                        str(extractor),
                        "extract",
                        "--input",
                        str(staged_path),
                        "--scope",
                        "user",
                        "--project",
                        project,
                        "--session",
                        safe_session_label(session_id),
                        "--db",
                        target_store,
                        "--origin",
                        "session-auto",
                    ]
                    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

                os.replace(staged_path, dest_path)
            except (OSError, subprocess.CalledProcessError) as exc:
                try:
                    staged_path.unlink(missing_ok=True)
                except OSError:
                    pass
                err_msg = (
                    f"extract failed (exit {exc.returncode}): {(exc.stderr or '').strip()}"
                    if isinstance(exc, subprocess.CalledProcessError)
                    else str(exc)
                )
                updated = dict(prev) if prev else {"session_id": session_id, "exported_sha256": None, "output_file": None}
                updated["session_id"] = session_id
                updated["status"] = "error"
                updated["last_error"] = err_msg
                # Preserve previous output file and exported_sha256; do not advance source_sha256.
                state["sessions"][rel_key] = updated
                report["errors"].append({"session": session_id, "error": err_msg})
                state_dirty = True
                continue

            state["sessions"][rel_key] = {
                "session_id": session_id,
                "status": "exported",
                "source_sha256": source_sha,
                "exported_sha256": norm_sha,
                "output_file": str(dest_path),
                "last_error": None,
            }
            report["files"].append(str(dest_path))
            report["sessions"] += 1
            report["messages"] += len(messages)
            state_dirty = True

        if state_dirty:
            state_bytes = (json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
            _write_private_atomic(state_path, state_bytes)

    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path.home() / ".qoder-cn/projects",
        help="Qoder projects root (default: ~/.qoder-cn/projects)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path.home() / ".semantix/sessions/qoder",
        help="normalized JSONL and state directory (default: ~/.semantix/sessions/qoder)",
    )
    parser.add_argument(
        "--session",
        action="append",
        help="export only this session UUID (repeatable; implies including existing session)",
    )
    parser.add_argument(
        "--min-age-seconds",
        type=float,
        default=120.0,
        help="skip sessions modified more recently than this many seconds (default: 120)",
    )
    parser.add_argument(
        "--include-existing",
        action="store_true",
        help="on initial run, export existing sessions instead of recording them as pre-integration baseline",
    )
    parser.add_argument(
        "--extract",
        action="store_true",
        help="run semantix extract after exporting each session; advance watermark only on success",
    )
    parser.add_argument(
        "--semantix",
        default="semantix",
        help="Semantix CLI executable used with --extract",
    )
    parser.add_argument(
        "--store",
        type=Path,
        default=Path.home() / ".semantix/user.db",
        help="shared user store used with --extract (default: ~/.semantix/user.db)",
    )
    parser.add_argument(
        "--project",
        default="qoder",
        help="project slug passed to semantix extract (default: qoder)",
    )
    args = parser.parse_args()
    try:
        result = export(
            source_dir=args.source_dir,
            output_dir=args.output_dir,
            sessions=args.session,
            min_age_seconds=args.min_age_seconds,
            include_existing=args.include_existing,
            extractor=args.semantix if args.extract else None,
            store=args.store,
            project=args.project,
        )
    except (OSError, ValueError, LockError) as exc:
        print(f"export_qoder: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
