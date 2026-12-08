"""Job kayıtları: DATA_DIR/jobs/<id>.json üzerinde durum takibi."""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import db

_ID_RE = re.compile(r"^[a-f0-9-]{36}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def jobs_dir() -> Path:
    d = db.data_dir() / "jobs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def job_dir(job_id: str) -> Path:
    p = jobs_dir() / job_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def _path(job_id: str) -> Path:
    return jobs_dir() / f"{job_id}.json"


def _save(rec: dict) -> None:
    rec["updated_at"] = _now()
    target = _path(rec["id"])
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec), encoding="utf-8")
    os.replace(tmp, target)


def create(kind: str, payload: dict) -> str:
    job_id = str(uuid.uuid4())
    rec = {
        "id": job_id,
        "kind": kind,
        "status": "queued",
        "stage": None,
        "payload": payload or {},
        "result": None,
        "error": None,
        "created_at": _now(),
        "updated_at": _now(),
    }
    _save(rec)
    return job_id


def get(job_id: str) -> dict | None:
    if not job_id or not _ID_RE.match(job_id):
        return None
    p = _path(job_id)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def patch(job_id: str, **fields) -> dict:
    rec = get(job_id)
    if rec is None:
        raise KeyError(job_id)
    rec.update(fields)
    _save(rec)
    return rec


def run(job_id: str, runner) -> None:
    rec = get(job_id)
    if rec is None:
        return

    def _patch(**fields):
        return patch(job_id, **fields)

    patch(job_id, status="running", stage="prepare")
    try:
        result = runner(job_id, rec.get("payload") or {}, _patch)
        patch(job_id, status="done", result=result, error=None)
    except Exception as exc:  # noqa: BLE001 - hata kayda net yazılır
        patch(job_id, status="error", error=str(exc)[:500])
