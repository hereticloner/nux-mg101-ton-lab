"""FastAPI application for MG-101 Tone Lab."""
from __future__ import annotations

import json
import os
import secrets
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
import httpx

import asyncio
import hashlib
import shutil
import threading

import audio_prep
import db
import google_listen
import jobs as jobs_mod
import nam_models
import preview_spec
import render_engine
import llm
import patch_parse
import recipes
import renderer
import tone_match
import youtube as youtube_meta

APP_VERSION = "1.0.0"
RECORD_SIZE = 8402


def _auth_creds():
    return os.getenv("APP_USERNAME", "your-username"), os.getenv("APP_PASSWORD", "change-me")


class BasicAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Local development only; never set DEV_NO_AUTH in production.
        if os.getenv("DEV_NO_AUTH") == "1":
            return await call_next(request)
        if request.url.path in ("/api/health", "/icon.svg"):
            return await call_next(request)
        # The AudioWorklet module fetch does not carry the page's Basic auth
        # credentials, so the engine assets must be reachable without auth.
        if request.url.path.startswith("/assets/nam-worklet-") or request.url.path.startswith("/assets/nam-engine-"):
            return await call_next(request)
        username, password = _auth_creds()
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Basic "):
            return JSONResponse(
                {"detail": "Authentication required"},
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="mg101"'},
            )
        import base64

        try:
            decoded = base64.b64decode(auth[6:]).decode("utf-8")
            user, pwd = decoded.split(":", 1)
        except Exception:
            return JSONResponse(
                {"detail": "Bad credentials"},
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="mg101"'},
            )
        if not (secrets.compare_digest(user, username) and secrets.compare_digest(pwd, password)):
            return JSONResponse(
                {"detail": "Bad credentials"},
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="mg101"'},
            )
        return await call_next(request)


app = FastAPI(title="MG-101 Tone Lab")
app.add_middleware(BasicAuthMiddleware)


@app.on_event("startup")
def _startup():
    db.init_db()


# ---------- health ----------
@app.get("/api/health")
def health():
    template_path = db.data_dir() / "template.mg101patch"
    llm_key = os.getenv("LLM_API_KEY", "")
    model = db.get_setting("llm_model", os.getenv("LLM_MODEL", "beam-contributor"))
    return {
        "status": "ok",
        "version": APP_VERSION,
        "llm": bool(llm_key),
        "model": model,
        "template": template_path.exists(),
    }


# ---------- catalog ----------
@app.get("/api/catalog")
def catalog():
    return renderer.catalog_payload()


@app.post("/api/preview-spec")
async def preview_spec_endpoint(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    tone = (body or {}).get("tone")
    if not isinstance(tone, dict):
        raise HTTPException(status_code=400, detail="ton gecersiz")
    try:
        renderer.validate_tone(tone)
    except renderer.ToneError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return preview_spec.build_preview_spec(tone, renderer.catalog_payload())


# ---------- recipes ----------
@app.get("/api/recipes")
def get_recipes():
    return {"recipes": recipes.load_recipes()}


# ---------- tone match ----------
@app.get("/api/song-library")
def song_library_list():
    return {
        "songs": [
            {
                "song": e["song"],
                "artist": e["artist"],
                "part": e["part"],
                "tone_type": e["tone_type"],
            }
            for e in tone_match.load_library()
        ]
    }


@app.post("/api/tone-match")
async def tone_match_endpoint(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not str((body or {}).get("song") or "").strip():
        raise HTTPException(status_code=400, detail="Şarkı adı gerekli")
    try:
        return await tone_match.match_tone(body or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------- generate ----------
@app.post("/api/generate")
async def generate(request: Request):
    body = await request.json()
    prompt = str(body.get("prompt") or "").strip()
    youtube_url = str(body.get("youtube_url") or "").strip()
    base_tone = body.get("base_tone")
    model = body.get("model") or db.get_setting("llm_model", os.getenv("LLM_MODEL", "beam-contributor"))

    youtube_info = None
    youtube_error = None
    if youtube_url:
        try:
            youtube_info = await youtube_meta.fetch_metadata(youtube_url)
        except youtube_meta.YouTubeError as exc:
            youtube_error = str(exc)
            if not prompt:
                raise HTTPException(status_code=400, detail=youtube_error)
    if not prompt and not youtube_info:
        raise HTTPException(status_code=400, detail="Bir ton istegi veya YouTube linki yaz.")

    effective_prompt = prompt or "Bu videodaki gitar tonuna yakin bir ton uret."
    try:
        tone = await llm.generate(
            effective_prompt, base_tone=base_tone, model=model, youtube=youtube_info
        )
        return {
            "tone": tone,
            "source": "llm",
            "model": model,
            "youtube": youtube_info,
            "youtube_error": youtube_error,
        }
    except Exception:
        tone = recipes.fallback_tone(effective_prompt)
        return {
            "tone": tone,
            "source": "recipe",
            "model": model,
            "warning": "LLM kullanilamadi, hazir tarif kullanildi.",
            "youtube": youtube_info,
            "youtube_error": youtube_error,
        }


# ---------- analyze (job) ----------

def _analyze_runner(job_id, payload, patch):
    patch(stage="prepare")
    workdir = jobs_mod.job_dir(job_id)
    role = payload.get("role") if payload.get("role") in ("lead", "rhythm") else "auto"
    section = None
    if payload.get("source_job_id"):
        src_job = jobs_mod.get(str(payload["source_job_id"]))
        src = ((src_job or {}).get("payload") or {}).get("source_path")
        if not src or not Path(src).exists():
            cand = jobs_mod.job_dir(str(payload["source_job_id"])) / "input.bin"
            if not cand.exists():
                raise audio_prep.AudioPrepError("kaynak is bulunamadi")
            src = str(cand)
        patch(stage="section")
        start = float(payload.get("start_sec") or 0)
        dur = float(payload.get("duration_sec") or 30)
        prepared = audio_prep.prepare_section(src, start, dur, workdir)
        title = ((src_job or {}).get("result") or {}).get("title")
        section = {"start_sec": start, "duration_sec": min(max(dur, 5.0), 45.0)}
    else:
        source = payload.get("source_path") or payload.get("youtube_url") or ""
        prepared = audio_prep.prepare(source, workdir)
        title = prepared.source_title
    if prepared.source_path:
        merged = dict(payload)
        merged["source_path"] = str(prepared.source_path)
        patch(payload=merged)
    patch(stage="features")
    feats = [audio_prep.dsp_features(s) for s in prepared.segments]
    result = {
        "title": title,
        "segments": [s.name for s in prepared.segments],
        "features": feats,
        "role": role,
    }
    if section:
        result["section"] = section

    patch(stage="listen")
    analyses = []
    warning = None
    for seg in prepared.segments:
        try:
            analyses.append(google_listen.analyze(seg, {"title": title, "role": role}))
        except google_listen.GoogleListenError as exc:
            warning = f"dinleme basarisiz: {exc}"
    analysis = None
    if analyses:
        analysis = dict(max(analyses, key=lambda a: a.get("confidence", 0) or 0))
        analysis["segment_count"] = len(analyses)
        analysis["role"] = role
    result["analysis"] = analysis

    patch(stage="generate")
    youtube = {"title": title or "", "author": ""} if title else None
    try:
        tone, _ = asyncio.run(llm.analyze_and_generate(
            str(payload.get("prompt") or ""),
            [analysis] if analysis else [],
            feats,
            youtube,
            payload.get("base_tone"),
            payload.get("model"),
        ))
    except Exception as exc:  # noqa: BLE001 - /api/generate ile ayni tarif fallback'i
        tone = recipes.fallback_tone(str(payload.get("prompt") or ""))
        note = f"LLM kullanilamadi, hazir tarif kullanildi ({exc})"[:200]
        warning = f"{warning}; {note}" if warning else note
    result["tone"] = tone
    if warning:
        result["warning"] = warning
    return result


@app.post("/api/analyze")
async def analyze(request: Request, background_tasks: BackgroundTasks):
    content_type = request.headers.get("content-type", "")
    job_id = jobs_mod.create("analyze", {})
    payload: dict = {}
    if "multipart/form-data" in content_type:
        form = await request.form()
        youtube_url = str(form.get("youtube_url") or "").strip()
        payload["prompt"] = str(form.get("prompt") or "")
        payload["model"] = str(form.get("model") or "") or None
        payload["source_job_id"] = str(form.get("source_job_id") or "") or None
        payload["role"] = str(form.get("role") or "") or None
        for _k in ("start_sec", "duration_sec"):
            try:
                payload[_k] = float(form.get(_k)) if form.get(_k) is not None else None
            except (TypeError, ValueError):
                payload[_k] = None
        upload = form.get("file")
        if upload is not None and hasattr(upload, "read"):
            data = await upload.read()
            if data:
                target = jobs_mod.job_dir(job_id) / "input.bin"
                target.write_bytes(data)
                payload["source_path"] = str(target)
                payload["filename"] = getattr(upload, "filename", "") or ""
        if youtube_url and "source_path" not in payload:
            payload["youtube_url"] = youtube_url
    else:
        try:
            body = await request.json()
        except Exception:
            body = {}
        youtube_url = str((body or {}).get("youtube_url") or "").strip()
        if youtube_url:
            payload["youtube_url"] = youtube_url
        payload["prompt"] = str((body or {}).get("prompt") or "")
        payload["model"] = (body or {}).get("model") or None
        payload["source_job_id"] = (body or {}).get("source_job_id") or None
        payload["role"] = (body or {}).get("role") or None
        for _k in ("start_sec", "duration_sec"):
            try:
                payload[_k] = float((body or {}).get(_k)) if (body or {}).get(_k) is not None else None
            except (TypeError, ValueError):
                payload[_k] = None
        if isinstance((body or {}).get("base_tone"), dict):
            payload["base_tone"] = body["base_tone"]
    if "source_path" not in payload and "youtube_url" not in payload and not payload.get("source_job_id"):
        raise HTTPException(status_code=400, detail="Bir YouTube linki veya ses dosyasi gerekli.")
    jobs_mod.patch(job_id, payload=payload)
    background_tasks.add_task(jobs_mod.run, job_id, _analyze_runner)
    return JSONResponse({"job_id": job_id}, status_code=202)


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    rec = jobs_mod.get(job_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Is bulunamadi.")
    return {k: v for k, v in rec.items() if k != "payload"}


@app.get("/api/jobs/{job_id}/peaks")
async def get_job_peaks(job_id: str):
    if jobs_mod.get(job_id) is None:
        raise HTTPException(status_code=404, detail="Is bulunamadi.")
    p = jobs_mod.job_dir(job_id) / "peaks.json"
    if not p.exists():
        raise HTTPException(status_code=404, detail="peaks hazir degil")
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))


@app.get("/api/jobs/{job_id}/audio")
async def get_job_audio(job_id: str):
    rec = jobs_mod.get(job_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Is bulunamadi.")
    candidates = [((rec.get("payload") or {}).get("source_path")),
                  str(jobs_mod.job_dir(job_id) / "input.bin")]
    for cand in candidates:
        if cand and Path(cand).exists():
            return FileResponse(cand)
    raise HTTPException(status_code=404, detail="ses dosyasi yok")


# ---------- sunucu render (hibrit motor) ----------

_render_lock = threading.Lock()
_DI_FILES = {"clean": "clean.di", "crunch": "crunch.di", "metal": "thrash.di", "lead": "lead.di"}


def _resolve_di(payload: dict, workdir: Path) -> Path:
    if payload.get("source_job_id"):
        src_job = jobs_mod.get(str(payload["source_job_id"]))
        src = ((src_job or {}).get("payload") or {}).get("source_path")
        if not src or not Path(src).exists():
            cand = jobs_mod.job_dir(str(payload["source_job_id"])) / "input.bin"
            if not cand.exists():
                raise ValueError("kaynak is bulunamadi")
            src = str(cand)
        prepared = audio_prep.prepare_section(
            src, float(payload.get("start_sec") or 0), float(payload.get("duration_sec") or 30), workdir)
        return prepared.segments[0]
    di_key = str(payload.get("di_key") or "crunch")
    fname = _DI_FILES.get(di_key, "crunch.di")
    p = nam_models.demo_models_dir().parent / "inputs" / fname
    if not p.exists():
        raise ValueError(f"DI bulunamadi: {di_key}")
    return p


def _render_runner(job_id, payload, patch):
    patch(stage="queue")
    with _render_lock:
        patch(stage="prepare")
        workdir = jobs_mod.job_dir(job_id)
        di_path = _resolve_di(payload, workdir)
        canonical = preview_spec.build_preview_spec(payload["tone"], renderer.catalog_payload())
        cache_key = hashlib.sha256(json.dumps({
            "preview_spec": canonical,
            "di": payload.get("di_key") or [payload.get("source_job_id"),
                                             payload.get("start_sec"), payload.get("duration_sec")],
        }, sort_keys=True, default=str).encode()).hexdigest()
        cache_dir = db.data_dir() / "renders"
        cache_file = cache_dir / f"{cache_key}.wav"
        out = workdir / "render.wav"
        if cache_file.exists():
            shutil.copyfile(cache_file, out)
            metrics = {}
            meta = cache_file.with_suffix(".json")
            if meta.exists():
                metrics = json.loads(meta.read_text(encoding="utf-8"))
            return {"audio": "render.wav", "cached": True, "metrics": metrics}
        patch(stage="render")
        metrics = render_engine.render_wav(payload["tone"], str(di_path), str(out), workdir)
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(out, cache_file)
            cache_file.with_suffix(".json").write_text(json.dumps(metrics), encoding="utf-8")
        except Exception:  # noqa: BLE001 - cache best-effort
            pass
        return {"audio": "render.wav", "cached": False, "metrics": metrics}


@app.post("/api/render-audio")
async def render_audio(request: Request, background_tasks: BackgroundTasks):
    try:
        body = await request.json()
    except Exception:
        body = {}
    tone = (body or {}).get("tone")
    if not isinstance(tone, dict):
        raise HTTPException(status_code=400, detail="ton gecersiz")
    try:
        renderer.validate_tone(tone)
    except renderer.ToneError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    payload = {
        "tone": tone,
        "di_key": (body or {}).get("di_key") or None,
        "source_job_id": (body or {}).get("source_job_id") or None,
        "start_sec": (body or {}).get("start_sec"),
        "duration_sec": (body or {}).get("duration_sec"),
    }
    job_id = jobs_mod.create("render", payload)
    background_tasks.add_task(jobs_mod.run, job_id, _render_runner)
    return JSONResponse({"job_id": job_id}, status_code=202)


@app.get("/api/renders/{job_id}/audio")
async def get_render_audio(job_id: str):
    if jobs_mod.get(job_id) is None:
        raise HTTPException(status_code=404, detail="Is bulunamadi.")
    f = jobs_mod.job_dir(job_id) / "render.wav"
    if not f.exists():
        raise HTTPException(status_code=404, detail="render hazir degil")
    return FileResponse(f, media_type="audio/wav")


# ---------- render ----------
@app.post("/api/render")
async def render(request: Request):
    body = await request.json()
    tone = body.get("tone")
    if not isinstance(tone, dict):
        raise HTTPException(status_code=400, detail="ton gecersiz")
    mode = body.get("mode") or db.get_setting("render_mode", "factory")
    template_bytes = None
    clear_ir = True
    if mode == "template":
        template_path = db.data_dir() / "template.mg101patch"
        if not template_path.exists():
            raise HTTPException(status_code=400, detail="Template bulunamadi. Once yukleyin.")
        template_bytes = template_path.read_bytes()
        clear_ir = False
    try:
        data = renderer.render_tone(tone, template=template_bytes, clear_ir=clear_ir)
    except renderer.ToneError as e:
        raise HTTPException(status_code=400, detail=str(e))
    name = renderer.ascii_name(tone.get("name", "TONE"), 16).strip() or "TONE"
    filename = f"{name}.mg101patch"
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------- tones CRUD ----------
@app.get("/api/tones")
def list_tones():
    tones = db.list_tones()
    out = []
    for t in tones:
        item = {
            "id": t["id"],
            "name": t["name"],
            "amp": renderer.tone_label(t["tone"]),
            "created_at": t["created_at"],
            "updated_at": t["updated_at"],
            "favorite": t["favorite"],
            "auditioned": t["auditioned"],
        }
        meta = (t["tone"] or {}).get("_meta")
        if isinstance(meta, dict) and meta:
            item["_meta"] = meta
        out.append(item)
    return {"tones": out}


@app.post("/api/tones")
async def create_tone(request: Request):
    body = await request.json()
    tone = body.get("tone")
    if not isinstance(tone, dict):
        raise HTTPException(status_code=400, detail="ton gecersiz")
    try:
        renderer.validate_tone(tone)
    except renderer.ToneError as e:
        raise HTTPException(status_code=400, detail=str(e))
    saved = db.create_tone(tone)
    return {
        "id": saved["id"],
        "name": saved["name"],
        "tone": saved["tone"],
        "created_at": saved["created_at"],
        "updated_at": saved["updated_at"],
        "favorite": saved["favorite"],
        "auditioned": saved["auditioned"],
        "amp": renderer.tone_label(saved["tone"]),
    }


@app.get("/api/tones/{tone_id}")
def get_tone(tone_id: str):
    t = db.get_tone(tone_id)
    if t is None:
        raise HTTPException(status_code=404, detail="Ton bulunamadi.")
    return {
        "id": t["id"],
        "name": t["name"],
        "tone": t["tone"],
        "created_at": t["created_at"],
        "updated_at": t["updated_at"],
        "favorite": t["favorite"],
        "auditioned": t["auditioned"],
        "amp": renderer.tone_label(t["tone"]),
    }


@app.put("/api/tones/{tone_id}")
async def update_tone(tone_id: str, request: Request):
    body = await request.json()
    tone = body.get("tone")
    has_flags = "favorite" in body or "auditioned" in body
    if tone is None and has_flags:
        saved = db.set_tone_flags(tone_id, favorite=body.get("favorite"), auditioned=body.get("auditioned"))
        if saved is None:
            raise HTTPException(status_code=404, detail="Ton bulunamadi.")
        return {
            "id": saved["id"],
            "name": saved["name"],
            "tone": saved["tone"],
            "created_at": saved["created_at"],
            "updated_at": saved["updated_at"],
            "favorite": saved["favorite"],
            "auditioned": saved["auditioned"],
            "amp": renderer.tone_label(saved["tone"]),
        }
    if not isinstance(tone, dict):
        raise HTTPException(status_code=400, detail="ton gecersiz")
    try:
        renderer.validate_tone(tone)
    except renderer.ToneError as e:
        raise HTTPException(status_code=400, detail=str(e))
    saved = db.update_tone(tone_id, tone)
    if saved is None:
        raise HTTPException(status_code=404, detail="Ton bulunamadi.")
    if has_flags:
        saved = db.set_tone_flags(tone_id, favorite=body.get("favorite"), auditioned=body.get("auditioned")) or saved
    return {
        "id": saved["id"],
        "name": saved["name"],
        "tone": saved["tone"],
        "created_at": saved["created_at"],
        "updated_at": saved["updated_at"],
        "favorite": saved["favorite"],
        "auditioned": saved["auditioned"],
        "amp": renderer.tone_label(saved["tone"]),
    }


@app.post("/api/import-patch")
async def import_patch(file: UploadFile = File(...)):
    content = await file.read()
    if len(content) != RECORD_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"Patch {len(content)} B; {RECORD_SIZE} B bekleniyordu.",
        )
    try:
        tone = patch_parse.parse_tone(content)
        renderer.validate_tone(tone)
    except (patch_parse.PatchError, renderer.ToneError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"tone": tone}


@app.delete("/api/tones/{tone_id}")
def delete_tone(tone_id: str):
    ok = db.delete_tone(tone_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Ton bulunamadi.")
    return {"ok": True}


# ---------- settings ----------
@app.get("/api/settings")
def get_settings():
    s = db.all_settings()
    render_mode = s.get("render_mode", "factory")
    llm_model = s.get("llm_model", os.getenv("LLM_MODEL", "beam-contributor"))
    default_bpm = int(s.get("default_bpm", "120"))
    template_path = db.data_dir() / "template.mg101patch"
    template_info = {"present": template_path.exists(), "name": None, "size": None}
    if template_path.exists():
        template_info["name"] = template_path.name
        template_info["size"] = template_path.stat().st_size
    return {
        "render_mode": render_mode,
        "llm_model": llm_model,
        "default_bpm": default_bpm,
        "template": template_info,
    }


@app.put("/api/settings")
async def update_settings(request: Request):
    body = await request.json()
    if "render_mode" in body and body["render_mode"] is not None:
        if body["render_mode"] not in ("factory", "template"):
            raise HTTPException(status_code=400, detail="Gecersiz render modu.")
        db.set_setting("render_mode", body["render_mode"])
    if "llm_model" in body and body["llm_model"] is not None:
        db.set_setting("llm_model", body["llm_model"])
    if "default_bpm" in body and body["default_bpm"] is not None:
        bpm = int(body["default_bpm"])
        if not 40 <= bpm <= 300:
            raise HTTPException(status_code=400, detail="BPM 40-300 olmali.")
        db.set_setting("default_bpm", bpm)
    return get_settings()


# ---------- template ----------
@app.post("/api/template")
async def upload_template(file: UploadFile = File(...)):
    content = await file.read()
    if len(content) != RECORD_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"Template {len(content)} B; {RECORD_SIZE} B bekleniyordu.",
        )
    path = db.data_dir() / "template.mg101patch"
    path.write_bytes(content)
    return {"ok": True, "name": file.filename, "size": len(content)}


@app.delete("/api/template")
def delete_template():
    path = db.data_dir() / "template.mg101patch"
    if path.exists():
        path.unlink()
    return {"ok": True}


# ---------- static / SPA ----------
STATIC_DIR = Path(__file__).resolve().parent / "static"
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
