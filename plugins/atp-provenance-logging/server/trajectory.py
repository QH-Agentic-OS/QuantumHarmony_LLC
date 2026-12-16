"""Harness transcript normalizers for step-level provenance capture.

Prove ingests the harness's own record of a session (a transcript chunk)
instead of a summary the agent chose to write. Each normalizer turns raw
harness records into bounded, secret-free step dicts:

- raw content, thinking and large tool arguments become sha256 digests
- absolute paths become a workspace-relative path plus a digest of the root,
  or a bare digest when the path lies outside the workspace
- every value is bounded so the result passes ``provenance_core.sanitized``

Supported harness formats:

``claude_code_jsonl``
    Claude Code session transcripts (one JSON record per line).
``codex_rollout_jsonl``
    OpenAI Codex CLI rollout files (``~/.codex/sessions/.../rollout-*.jsonl``):
    one ``{timestamp, type, payload}`` record per line.
``gemini_session_jsonl``
    Gemini CLI session files (``<project temp>/chats/session-*.jsonl``): a
    metadata line, then one message record per line, plus ``$set`` and
    ``$rewindTo`` records.
``trajectory_json``
    Concatenated step objects (``step_index``, ``source``, ``type``,
    ``status``, ``created_at``, ``content``, ``thinking``, ``tool_calls``,
    ``truncated_fields``), not necessarily newline-delimited.

Stdlib only.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime
from typing import Any, Iterator

HARNESSES = ("claude_code_jsonl", "codex_rollout_jsonl", "gemini_session_jsonl", "trajectory_json")
# Harnesses whose transcript is one JSON record per line, appended in place.
# Every record becomes exactly one step, numbered by Prove.
LINE_HARNESSES = ("claude_code_jsonl", "codex_rollout_jsonl", "gemini_session_jsonl")

MAX_STRING = 512
MAX_LIST = 50
MAX_KEYS = 50
MAX_DEPTH = 2
CONTENT_KEYS = {
    "content", "message", "body", "text", "new_string", "old_string", "prompt",
    # NotebookEdit cell source and the text-editor tool's file content.
    "new_source", "file_text", "new_str", "old_str",
}

_TIMING = re.compile(r"^Created At: (\S+)\nCompleted At: (\S+)", re.M)
_FILE_PATH = re.compile(r"^File Path: `?file://([^`\n]+)`?", re.M)
_LINES_TOTAL = re.compile(r"Total Lines: (\d+)")
_BYTES_TOTAL = re.compile(r"Total Bytes: (\d+)")
_LINES_SHOWN = re.compile(r"Showing lines (\d+) to (\d+)")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def sha256(value: Any) -> str:
    if isinstance(value, bytes):
        data = value
    elif isinstance(value, str):
        data = value.encode("utf-8")
    else:
        data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def digest(value: Any) -> dict:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return {"sha256": sha256(text), "bytes": len(text.encode("utf-8"))}


def path_ref(path: str, root: str | None) -> dict:
    """Never return the raw absolute path: it carries user and machine names."""
    path = path.strip().strip('"')
    if path.startswith("file://"):
        path = path[len("file://"):]
    root = (root or "").rstrip("/")
    if root and (path == root or path.startswith(root + "/")):
        rel = path[len(root):].lstrip("/") or "."
        return {"root_sha256": sha256(root), "rel_path": bounded_str(rel)}
    return {"path_sha256": sha256(path)}


def looks_like_path(value: str) -> bool:
    return value.startswith("/") or value.startswith("file://") or bool(
        re.match(r"^[A-Za-z]:[\\/]", value)
    )


def bounded_str(value: str) -> Any:
    if len(value) > MAX_STRING or _CONTROL.search(value):
        return digest(value)
    return value


def bounded(value: Any, root: str | None = None, key: str = "", depth: int = 0) -> Any:
    """Shrink arbitrary tool arguments into a storable, hash-stable shape."""
    if key.lower() in CONTENT_KEYS and value is not None:
        return digest(value)  # any type: decoded JSON content is still content
    if isinstance(value, str):
        if looks_like_path(value) and "\n" not in value:
            return path_ref(value, root)
        return bounded_str(value)
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value if abs(value) < 2**53 else str(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if depth >= MAX_DEPTH:
        return digest(value)
    if isinstance(value, list):
        if len(value) > MAX_LIST:
            return digest(value)
        return [bounded(item, root, key, depth + 1) for item in value]
    if isinstance(value, dict):
        if len(value) > MAX_KEYS or any(
            not isinstance(k, str) or len(k) > 128 or _CONTROL.search(k) for k in value
        ):
            return digest(value)
        return {k: bounded(v, root, k, depth + 1) for k, v in value.items()}
    return digest(str(value))


def _decode_arg(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _ms(start: str | None, end: str | None) -> int | None:
    try:
        delta = datetime.fromisoformat(end.replace("Z", "+00:00")) - datetime.fromisoformat(
            start.replace("Z", "+00:00")
        )
        return int(delta.total_seconds() * 1000)
    except (AttributeError, TypeError, ValueError):
        return None


def _tool_call(
    index: int, name: Any, args: Any, root: str | None, tool_use_id: Any = None, decode: bool = True
) -> dict:
    """``decode``: arguments may arrive JSON-encoded as strings (trajectory_json).

    Claude's tool ``input`` is already decoded, so its values are recorded
    as they are: a Bash command of ``"false"`` stays that string.
    """
    args = args if isinstance(args, dict) else {"value": args}

    def arg(key: str, value: Any) -> Any:
        if not decode:
            return value
        plain = _decode_arg(value)
        # Content is digested as text: a JSON-encoded string decodes to its
        # text (so it hashes like the same Claude call), but JSON file
        # content is not turned into an object.
        if key.lower() in CONTENT_KEYS and not isinstance(plain, str):
            return value
        return plain

    decoded = {str(k): arg(str(k), v) for k, v in args.items()}
    call = {
        "call_index": index,
        "tool_name": bounded_str(str(name or "unknown")),
        "args": bounded(decoded, root),
        "args_sha256": sha256(decoded),
    }
    if tool_use_id:
        call["tool_use_id"] = bounded_str(str(tool_use_id))
    return call


def _base_step(**fields) -> dict:
    step = {
        "step_index": None,
        "source": None,
        "step_type": None,
        "status": None,
        "created_at": None,
        "started_at": None,
        "completed_at": None,
        "duration_ms": None,
        "content_sha256": None,
        "content_bytes": 0,
        "thinking_present": False,
        "thinking_sha256": None,
        "truncated_fields": [],
        "tool_use_id": None,
        "tool_calls": [],
        "artifacts": [],
    }
    step.update(fields)
    return step


# ── record splitting ─────────────────────────────────────────────────────────
def split_records(harness: str, chunk: bytes) -> tuple[list[tuple[int, Any]], int]:
    """Return ([(byte_offset_in_chunk, record)], consumed_bytes).

    Only complete records are consumed; a trailing partial record stays
    unconsumed so the producer resends it with the next chunk.
    """
    if harness in LINE_HARNESSES:
        records, position = [], 0
        while True:
            end = chunk.find(b"\n", position)
            if end < 0:
                break
            line = chunk[position:end].strip()
            if line:
                records.append((position, json.loads(line.decode("utf-8"))))
            position = end + 1
        return records, position
    if harness == "trajectory_json":
        text = chunk.decode("utf-8")
        decoder, index, records, consumed_chars = json.JSONDecoder(), 0, [], 0
        while True:
            while index < len(text) and text[index].isspace():
                index += 1
            if index >= len(text):
                consumed_chars = index if records else 0
                break
            try:
                record, end = decoder.raw_decode(text, index)
            except json.JSONDecodeError:
                if records:
                    consumed_chars = index  # keep whitespace after the last record
                break  # partial trailing object: leave it for the next chunk
            records.append((len(text[:index].encode("utf-8")), record))
            index = consumed_chars = end
        return records, len(text[:consumed_chars].encode("utf-8"))
    raise ValueError("unsupported harness")


# ── normalizers ──────────────────────────────────────────────────────────────
def normalize_trajectory_record(record: dict, root: str | None) -> dict:
    if not isinstance(record, dict) or not isinstance(record.get("step_index"), int):
        raise ValueError("trajectory record requires an integer step_index")
    content = record.get("content") if isinstance(record.get("content"), str) else ""
    timing = _TIMING.search(content)
    thinking = record.get("thinking") if isinstance(record.get("thinking"), str) else ""
    truncated = record.get("truncated_fields") or []
    step = _base_step(
        step_index=record["step_index"],
        source=bounded_str(str(record.get("source") or "").lower()),
        step_type=bounded_str(str(record.get("type") or "generic").lower()),
        status=bounded_str(str(record.get("status") or "").lower()),
        created_at=bounded_str(str(record.get("created_at") or "")) or None,
        started_at=timing.group(1) if timing else None,
        completed_at=timing.group(2) if timing else None,
        duration_ms=_ms(timing.group(1), timing.group(2)) if timing else None,
        content_sha256=sha256(content) if content else None,
        content_bytes=len(content.encode("utf-8")),
        thinking_present=bool(thinking),
        thinking_sha256=sha256(thinking) if thinking else None,
        truncated_fields=[bounded_str(str(f)) for f in truncated[:MAX_LIST]]
        if isinstance(truncated, list)
        else [],
    )
    for n, call in enumerate((record.get("tool_calls") or [])[:MAX_LIST]):
        if isinstance(call, dict):
            step["tool_calls"].append(_tool_call(n, call.get("name"), call.get("args"), root))
    found = _FILE_PATH.search(content)
    if found:
        shown = _LINES_SHOWN.search(content)
        lines, size = _LINES_TOTAL.search(content), _BYTES_TOTAL.search(content)
        step["artifacts"].append(
            {
                "kind": "file_read",
                **path_ref(found.group(1), root),
                "lines_total": int(lines.group(1)) if lines else None,
                "bytes_total": int(size.group(1)) if size else None,
                "lines_from": int(shown.group(1)) if shown else None,
                "lines_to": int(shown.group(2)) if shown else None,
                "content_truncated": "content" in step["truncated_fields"],
            }
        )
    return step


def _claude_blocks(message: Any) -> list:
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def normalize_claude_record(record: dict, root: str | None, step_index: int) -> dict:
    if not isinstance(record, dict):
        raise ValueError("claude record must be an object")
    kind = str(record.get("type") or "generic")
    message = record.get("message") if isinstance(record.get("message"), dict) else {}
    blocks = _claude_blocks(message)
    root = record.get("cwd") if isinstance(record.get("cwd"), str) else root
    texts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
    thinking = [b.get("thinking", "") for b in blocks if b.get("type") == "thinking"]
    tool_uses = [b for b in blocks if b.get("type") == "tool_use"]
    results = [b for b in blocks if b.get("type") == "tool_result"]
    content = canonical = json.dumps(
        {"text": texts, "tool_results": [r.get("content") for r in results]}, sort_keys=True
    ) if (texts or results) else ""
    if kind == "assistant":
        step_type = "planner_response"
        source = "model"
    elif kind == "user" and results:
        step_type = "tool_result"
        source = "system"
    elif kind == "user":
        step_type = "user_input"
        source = "user_explicit"
    elif kind == "summary":
        step_type = "checkpoint"
        source = "system"
    else:
        step_type = bounded_str(kind.lower())
        source = "system"
    status = "error" if any(r.get("is_error") for r in results) else "done"
    step = _base_step(
        step_index=step_index,
        source=source,
        step_type=step_type,
        status=status,
        created_at=bounded_str(str(record.get("timestamp") or "")) or None,
        content_sha256=sha256(canonical) if content else None,
        content_bytes=len(content.encode("utf-8")),
        thinking_present=bool(thinking),
        thinking_sha256=sha256("".join(thinking)) if thinking else None,
    )
    if results and isinstance(results[0].get("tool_use_id"), str):
        step["tool_use_id"] = bounded_str(results[0]["tool_use_id"])
    for n, use in enumerate(tool_uses[:MAX_LIST]):
        step["tool_calls"].append(
            _tool_call(n, use.get("name"), use.get("input"), root, use.get("id"), decode=False)
        )
        args = use.get("input") if isinstance(use.get("input"), dict) else {}
        target = args.get("file_path") or args.get("path") or args.get("notebook_path")
        if isinstance(target, str) and looks_like_path(target):
            name = str(use.get("name") or "").lower()
            kind_ = "file_write" if name in {"write", "edit", "multiedit", "notebookedit"} else (
                "dir_list" if name in {"ls", "glob"} else "file_read"
            )
            step["artifacts"].append({"kind": kind_, **path_ref(target, root)})
    for key in ("isSidechain", "agentId", "uuid", "parentUuid"):
        if record.get(key) is not None:
            step.setdefault("harness_refs", {})[key] = bounded(record[key])
    return step


# ── OpenAI Codex CLI ─────────────────────────────────────────────────────────
_PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+)$", re.MULTILINE)
_PATCH_MOVE = re.compile(r"^\*\*\* Move to: (.+)$", re.MULTILINE)


def _texts(parts: Any) -> list[str]:
    """Text of a content list (Codex input_text/output_text, Gemini parts)."""
    if isinstance(parts, str):
        return [parts]
    if not isinstance(parts, list):
        return []
    return [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)]


def _content_fields(value: Any) -> dict:
    if value in (None, "", [], {}):
        return {"content_sha256": None, "content_bytes": 0}
    canonical = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return {"content_sha256": sha256(canonical), "content_bytes": len(canonical.encode("utf-8"))}


def _refs(step: dict, source: dict, keys: tuple) -> None:
    for key in keys:
        if isinstance(source, dict) and source.get(key) is not None:
            step.setdefault("harness_refs", {})[key] = bounded(source[key])


def _patch_artifacts(patch: str, root: str | None) -> list[dict]:
    """Files named by an apply_patch body; paths are relative to the workspace."""
    out = []
    for verb, target in _PATCH_FILE.findall(patch)[:MAX_LIST]:
        target = target.strip()
        full = target if looks_like_path(target) else (f"{root.rstrip('/')}/{target}" if root else None)
        ref = path_ref(full, root) if full else {"rel_path": bounded_str(target)}
        out.append({"kind": "file_delete" if verb == "Delete" else "file_write", **ref})
    for target in _PATCH_MOVE.findall(patch)[: max(0, MAX_LIST - len(out))]:
        target = target.strip()
        full = target if looks_like_path(target) else (f"{root.rstrip('/')}/{target}" if root else None)
        out.append({"kind": "file_write", **(path_ref(full, root) if full else {"rel_path": bounded_str(target)})})
    return out


# Codex writes a command's exit status into the output text it shows the
# model ("Process exited with code N" for exec_command; "Exit code: N" in the
# older shell format), or into JSON metadata for the older shell tool.
_EXIT_TEXT = re.compile(r"^(?:Process exited with code|Exit code:)\s*(-?\d+)\s*$", re.MULTILINE)


def _codex_output_failed(output: Any) -> bool:
    data = _decode_arg(output)
    if isinstance(data, dict):
        meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else data
        code = meta.get("exit_code")
        if isinstance(code, int) and code != 0:
            return True
        if data.get("success") is False:
            return True
        data = data.get("output")
    text = "\n".join(_texts(data)) if isinstance(data, (str, list)) else ""
    found = _EXIT_TEXT.search(text)
    return bool(found) and int(found.group(1)) != 0


def normalize_codex_record(record: dict, root: str | None, step_index: int) -> dict:
    """One Codex rollout line (``RolloutLine``) as one step.

    ``response_item`` lines hold the model-visible history (messages,
    reasoning, tool calls and outputs); ``event_msg`` lines are Codex's
    status stream and are kept as ``event:*`` steps so nothing is dropped,
    but tool calls are only read from ``response_item`` lines.
    """
    if not isinstance(record, dict):
        raise ValueError("codex record must be an object")
    if isinstance(record.get("payload"), dict):
        kind, payload = str(record.get("type") or "generic"), record["payload"]
    else:  # early rollout files wrote bare items with no envelope
        kind, payload = "response_item", record
    created = bounded_str(str(record.get("timestamp") or "")) or None
    item = str(payload.get("type") or "")
    step = _base_step(step_index=step_index, source="system", status="done", created_at=created)

    if kind == "session_meta":
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else payload
        step.update(step_type="session_meta", **_content_fields(meta))
        _refs(step, meta, ("id", "session_id", "parent_thread_id", "forked_from_id",
                           "cli_version", "originator", "model_provider", "agent_role", "agent_nickname"))
        if isinstance(meta.get("source"), str):
            step.setdefault("harness_refs", {})["source"] = bounded_str(meta["source"])
        if isinstance(meta.get("cwd"), str):
            step["artifacts"].append({"kind": "workspace", **path_ref(meta["cwd"], root)})
        return step
    if kind == "turn_context":
        step.update(step_type="turn_context", **_content_fields(payload))
        _refs(step, payload, ("turn_id", "model"))
        return step
    if kind == "compacted":
        step.update(step_type="checkpoint", **_content_fields(payload))
        return step
    if kind == "event_msg":
        step.update(step_type=bounded_str(f"event:{item or 'generic'}"), **_content_fields(payload))
        return step
    if kind != "response_item":
        step.update(step_type=bounded_str(kind.lower()), **_content_fields(payload))
        return step

    if item == "message":
        role = str(payload.get("role") or "")
        texts = _texts(payload.get("content"))
        if role == "assistant":
            step.update(step_type="planner_response", source="model")
        elif role == "user":
            step.update(step_type="user_input", source="user_explicit")
        else:  # developer / system instructions injected by the harness
            step.update(step_type="instructions", source="system")
        step.update(**_content_fields({"text": texts} if texts else None))
    elif item == "reasoning":
        summary = _texts(payload.get("summary")) + _texts(payload.get("content"))
        hidden = payload.get("encrypted_content")
        thought = "".join(summary) or (hidden if isinstance(hidden, str) else "")
        step.update(
            step_type="thinking",
            source="model",
            thinking_present=bool(thought),
            thinking_sha256=sha256(thought) if thought else None,
        )
    elif item in ("function_call", "custom_tool_call", "local_shell_call", "web_search_call",
                  "tool_search_call"):
        name = payload.get("name") or item.replace("_call", "")
        call_id = payload.get("call_id") or payload.get("id")
        if item == "function_call":
            args = _decode_arg(payload.get("arguments"))
        elif item == "custom_tool_call":
            raw = payload.get("input")
            args = {"content": raw}
            if isinstance(raw, str) and "*** Begin Patch" in raw:
                step["artifacts"].extend(_patch_artifacts(raw, root))
        else:
            args = payload.get("action") if isinstance(payload.get("action"), dict) else {}
        step.update(step_type="tool_call", source="model")
        step["tool_calls"].append(_tool_call(0, name, args, root, call_id, decode=False))
        if isinstance(args, dict) and isinstance(args.get("workdir"), str):
            step["artifacts"].append({"kind": "workdir", **path_ref(args["workdir"], root)})
        if isinstance(payload.get("status"), str):
            step["status"] = bounded_str(payload["status"].lower())
    elif item in ("function_call_output", "custom_tool_call_output", "local_shell_call_output",
                  "tool_search_output"):
        output = payload.get("output")
        step.update(
            step_type="tool_result",
            status="error" if _codex_output_failed(output) else "done",
            **_content_fields(output),
        )
        if isinstance(payload.get("call_id"), str):
            step["tool_use_id"] = bounded_str(payload["call_id"])
    else:
        step.update(step_type=bounded_str(item.lower() or "response_item"), **_content_fields(payload))
    return step


# ── Gemini CLI ───────────────────────────────────────────────────────────────
_GEMINI_WRITES = {"write_file", "replace", "edit"}
_GEMINI_LISTS = {"list_directory", "glob", "ls"}


def normalize_gemini_record(record: dict, root: str | None, step_index: int) -> dict:
    """One Gemini CLI session-file line as one step.

    The first line is the session's metadata; later lines are message
    records (``user``, ``gemini``, ``info``, ``warning``, ``error``), metadata
    updates (``$set``) and rewinds (``$rewindTo``). A message may be written
    again as it gains tool results; each write is its own step and carries
    the message ``id`` so repeats can be matched.
    """
    if not isinstance(record, dict):
        raise ValueError("gemini record must be an object")
    created = bounded_str(str(record.get("timestamp") or "")) or None
    step = _base_step(step_index=step_index, source="system", status="done", created_at=created)
    if "$rewindTo" in record:
        step.update(step_type="rewind")
        _refs(step, record, ("$rewindTo",))
        return step
    if "$set" in record:
        step.update(step_type="metadata_update", **_content_fields(record["$set"]))
        return step
    if "$patch" in record:
        # History rewritten in place: message and tool-result replacements,
        # removals and a new order. Ids are kept so the ledger shows which
        # captured messages changed; replacement content is only digested.
        patch = record["$patch"] if isinstance(record["$patch"], dict) else {}
        updates = [u for u in patch.get("updates") or [] if isinstance(u, dict)]
        if patch.get("id"):
            updates.insert(0, patch)
        step.update(step_type="history_patch", **_content_fields(record["$patch"]))
        refs = step.setdefault("harness_refs", {})
        refs["updated_ids"] = bounded([u.get("id") for u in updates if isinstance(u.get("id"), str)])
        refs["tool_call_ids"] = bounded([
            c.get("id") for u in updates for c in (u.get("toolCalls") or [])
            if isinstance(c, dict) and isinstance(c.get("id"), str)
        ])
        for key in ("removeIds", "orderIds"):
            if isinstance(patch.get(key), list):
                refs[key] = bounded([i for i in patch[key] if isinstance(i, str)])
        return step
    kind = record.get("type")
    if not isinstance(kind, str):
        step.update(step_type="session_meta", **_content_fields(record))
        _refs(step, record, ("sessionId", "projectHash", "startTime", "kind"))
        return step

    texts = _texts(record.get("content"))
    thoughts = record.get("thoughts") if isinstance(record.get("thoughts"), list) else []
    thought = json.dumps(thoughts, sort_keys=True) if thoughts else ""
    calls = [c for c in (record.get("toolCalls") or []) if isinstance(c, dict)][:MAX_LIST]
    results = [c.get("result") for c in calls if c.get("result") is not None]
    if kind == "gemini":
        step.update(step_type="planner_response", source="model")
    elif kind == "user":
        step.update(step_type="user_input", source="user_explicit")
    else:
        step.update(step_type=bounded_str(f"notice:{kind}"))
    step.update(
        status="error" if kind == "error" or any(
            str(c.get("status") or "").lower() in ("error", "cancelled") for c in calls
        ) else "done",
        thinking_present=bool(thought),
        thinking_sha256=sha256(thought) if thought else None,
        **_content_fields({"text": texts, "tool_results": results} if (texts or results) else None),
    )
    for n, call in enumerate(calls):
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
        step["tool_calls"].append(_tool_call(n, call.get("name"), args, root, call.get("id"), decode=False))
        target = args.get("file_path") or args.get("absolute_path") or args.get("dir_path") or args.get("path")
        if isinstance(target, str) and looks_like_path(target):
            name = str(call.get("name") or "").lower()
            kind_ = "file_write" if name in _GEMINI_WRITES else (
                "dir_list" if name in _GEMINI_LISTS else "file_read"
            )
            step["artifacts"].append({"kind": kind_, **path_ref(target, root)})
    _refs(step, record, ("id", "model", "tokens"))
    return step


def normalize(harness: str, records: list[tuple[int, Any]], root: str | None, next_index: int) -> list[dict]:
    """Normalize split records; ``source_offset`` is relative to the chunk."""
    steps = []
    for n, (offset, record) in enumerate(records):
        if harness == "claude_code_jsonl":
            step = normalize_claude_record(record, root, next_index + n)
        elif harness == "codex_rollout_jsonl":
            step = normalize_codex_record(record, root, next_index + n)
        elif harness == "gemini_session_jsonl":
            step = normalize_gemini_record(record, root, next_index + n)
        else:
            step = normalize_trajectory_record(record, root)
        step["source_offset"] = offset
        steps.append(step)
    return steps


def oversized_step(step_index: int, size: int, sha256_hex: str) -> dict:
    """A record too large to send: kept as its position, length and digest."""
    step = _base_step(
        step_index=step_index,
        source="system",
        step_type="oversized_record",
        status="omitted",
        content_sha256=sha256_hex,
        content_bytes=size,
        truncated_fields=["record"],
    )
    step["source_offset"] = 0
    return step


def describe(step: dict) -> str:
    """A content-free one-line summary for the legacy payload_summary column."""
    calls = [c["tool_name"] for c in step["tool_calls"] if isinstance(c["tool_name"], str)]
    parts = [str(step["step_type"])]
    if calls:
        parts.append(f"{len(calls)} tool call(s): {', '.join(calls[:5])}")
    for artifact in step["artifacts"][:1]:
        if artifact.get("rel_path"):
            parts.append(str(artifact["rel_path"]))
    if step["truncated_fields"]:
        parts.append("truncated")
    return " · ".join(parts)[:280]


def iter_file_chunks(path: str, offset: int, budget: int) -> Iterator[bytes]:
    """Yield newline-terminated chunks of a transcript from ``offset`` (producer side)."""
    with open(path, "rb") as handle:
        handle.seek(offset)
        while True:
            data = handle.read(budget)
            if not data:
                return
            cut = data.rfind(b"\n")
            if cut < 0:
                return  # a single record larger than the budget; caller reports it
            chunk = data[: cut + 1]
            handle.seek(offset + len(chunk))
            offset += len(chunk)
            yield chunk


def chain_of(path: str, end_offsets: list[int]) -> list[dict]:
    """Recompute Prove's chunk chain from the producer's own transcript copy.

    ``end_offsets`` are the ``consumed_to`` values from Prove's receipts (or
    ``trajectory_chunks.end_offset``). Compare the output with the ledger.
    """
    out, prior, start = [], None, 0
    with open(path, "rb") as handle:
        data = handle.read()
    for end in end_offsets:
        chunk_sha = sha256(data[start:end])
        chain = sha256((prior or "") + chunk_sha)
        out.append({"start_offset": start, "end_offset": end, "chunk_sha256": chunk_sha, "chain_sha256": chain})
        prior, start = chain, end
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Prove transcript tools")
    sub = parser.add_subparsers(dest="command", required=True)
    norm = sub.add_parser("normalize", help="print normalized steps for a transcript file")
    norm.add_argument("harness", choices=HARNESSES)
    norm.add_argument("path")
    norm.add_argument("--workspace-root")
    chain = sub.add_parser("chain", help="recompute chunk chain hashes for audit")
    chain.add_argument("path")
    chain.add_argument("end_offsets", help="comma-separated consumed_to offsets")
    args = parser.parse_args(argv)
    if args.command == "chain":
        offsets = [int(x) for x in args.end_offsets.split(",") if x]
        for row in chain_of(args.path, offsets):
            print(json.dumps(row, sort_keys=True))
        return 0
    with open(args.path, "rb") as handle:
        records, consumed = split_records(args.harness, handle.read())
    for step in normalize(args.harness, records, args.workspace_root, 0):
        print(json.dumps(step, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
