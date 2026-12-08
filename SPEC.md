# MG-101 Tone Lab — Build Spec

Personal web app on the home server. Generates NUX MG-101 `.mg101patch` files from a
natural-language tone request, with a manual editor and a saved-tone library.

**The server cannot access the guitar processor.** The user downloads the generated
`.mg101patch` on the Windows desktop and imports it in QuickTone to scratch slot **7C**.
Do not add MIDI/device code.

## Stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, httpx, python-multipart, `sqlite3` (stdlib).
- **Frontend:** React 18 + Vite, plain CSS (no Tailwind, no component library).
- **Preview:** `neural-amp-modeler-wasm` 3.3 (NAM A2 inference in an AudioWorklet,
  browser-only). Demo models/IRs/DIs live under `frontend/public/preview/`.
- **Container:** one image; FastAPI serves the built frontend from `/app/static`.
- **Data:** `/data/tones.db` (SQLite), `/data/template.mg101patch` (optional template).
- **Auth:** HTTP Basic. Env `APP_USERNAME`, `APP_PASSWORD`.
- **LLM:** OpenCode Go OpenAI-compatible API. Env `LLM_BASE_URL`, `LLM_API_KEY`,
  `LLM_MODEL` (default `beam-contributor`). The app must work without the LLM
  (manual mode + recipe fallback).

## Hard rules

1. Only NUX MG-101. No other devices.
2. Generated file must be exactly **8402 bytes**. Use `backend/renderer.py`; never
   write the binary by hand in the API layer.
3. Values are **0–100**. Model parameters are model-specific; use the catalog.
4. Turkish UI. Code/comments in English.
5. No secrets in git. `env.example` only; real `.env` lives on the server.
6. Do not modify `backend/renderer.py`, `backend/catalog/`, `prompt/`,
   `Dockerfile`, `docker-compose.yml`. Backend may import them.
7. Preview is **approximate** (NAM amp + cab IR). Never label it as the exact MG-101
   sound; effects, EQ, mod, delay and reverb are not modelled.

## Tone JSON (canonical)

```json
{
  "name": "BRIT CRUNCH",
  "bpm": 120,
  "blocks": {
    "gate": {"on": true, "model": "NR", "knobs": {"sens": 50, "decay": 30}},
    "cmp": {"on": false},
    "efx": {"on": true, "model": "T SCREAMER", "knobs": {"drive": 20, "tone": 55, "level": 70}},
    "amp": {"on": true, "model": "BRIT 800", "knobs": {"gain": 65, "bass": 55, "middle": 60, "treb": 60, "pres": 50, "level": 70}},
    "eq": {"on": false},
    "mod": {"on": false},
    "dly": {"on": true, "model": "ANALOG DELAY", "knobs": {"rate": 30, "echo": 30, "inten": 20}},
    "rvb": {"on": true, "model": "ROOM", "knobs": {"decay": 25, "tone": 50, "level": 20}},
    "cab": {"on": true, "model": "GREEN 412", "knobs": {"level": 60, "low_cut": 45, "high_cut": 55}},
    "sr": {"knobs": {"patch_min": 0, "patch_max": 100, "patch_level": 75, "patch_level_position": 1}}
  }
}
```

- Block keys: `gate, cmp, efx, amp, eq, mod, dly, rvb, cab, sr` (aliases allowed).
- `on: false` = bypass; model defaults to 1 when omitted.
- `name` ASCII, max 16 chars, uppercase preferred.
- `bpm` 40–300; default 120.

## Backend

### Modules

- `app.py` — FastAPI app, Basic auth middleware, static files, routes.
- `renderer.py` — **provided**; catalog loading, validation, `.mg101patch` rendering.
- `llm.py` — OpenAI-compatible chat call, JSON extraction, validation/retry, fallback.
- `db.py` — SQLite init/migrations, tone CRUD, settings.
- `recipes.py` — load `backend/recipes/*.json`, keyword fallback generator.
- `tests/` — pytest + `fastapi.testclient`.

### API

All JSON unless noted. Auth required except `/api/health`, `/icon.svg`, and the NAM
engine assets (`/assets/nam-worklet-*`, `/assets/nam-engine-*`).

| Method | Path | Body / result |
|---|---|---|
| GET | `/api/health` | `{status:"ok", version, llm:bool, model, template:bool}` |
| GET | `/api/catalog` | `{blocks:[...], chain:[...], microphones:[...]}` |
| GET | `/api/recipes` | `{recipes:[{id,name,tone}]}` |
| POST | `/api/generate` | `{prompt, base_tone?, model?, youtube_url?}` → `{tone, source:"llm"|"recipe", model, youtube?, youtube_error?}` |
| POST | `/api/render` | `{tone, mode?:"factory"|"template"}` → `.mg101patch` download |
| GET | `/api/tones` | `{tones:[{id,name,amp,created_at,updated_at,favorite}]}` |
| POST | `/api/tones` | `{tone}` → saved tone |
| GET | `/api/tones/{id}` | `{id,tone,...}` |
| PUT | `/api/tones/{id}` | `{tone}` |
| DELETE | `/api/tones/{id}` | `{ok:true}` |
| GET | `/api/settings` | `{render_mode,llm_model,default_bpm,template:{present,name,size}}` |
| PUT | `/api/settings` | partial settings |
| POST | `/api/template` | multipart `file` → validate 8402 B, save |
| DELETE | `/api/template` | remove template |

- `/api/render`: `mode` defaults to settings `render_mode`.
  - `factory`: no template, clear IR (factory cab model is heard).
  - `template`: use `/data/template.mg101patch`; 400 if missing.
- Download filename: ASCII tone name + `.mg101patch`; `Content-Type:
  application/octet-stream`.
- `/api/generate`: if LLM fails, return the closest recipe with
  `source:"recipe"` and a Turkish warning. Never 500 for LLM errors.
- Validate every tone with `renderer.render_tone(...)` before returning/saving.
  On invalid LLM output, retry once with the validation error; then fall back.

### Catalog payload

`renderer.catalog_payload()` returns the frontend shape:
`blocks[].models[].params[]` with `{name,label,min,max,values?}`. Use it as-is.

### LLM prompt

- System: contents of `prompt/system_prompt.txt` + `prompt/TONES.md` + a compact
  catalog summary generated by `renderer.catalog_payload()`.
- User: the prompt; append `base_tone` JSON if present; ask for JSON only.
- Model default `beam-contributor`; allow `iceman-contributor-free` via settings.
- Send `User-Agent: mg101-tone-lab/1.0` and `x-opencode-session: <uuid per request>`.
- Timeout 90 s. Strip markdown fences. Parse JSON. Validate.
- If `LLM_API_KEY` is empty, skip the call and use the recipe fallback.

### YouTube metadata

- `backend/youtube.py` parses `youtube.com/watch?v=`, `youtu.be/`, `shorts/`, `embed/`,
  `live/` and fetches title/author from `https://www.youtube.com/oembed?url=...&format=json`,
  falling back to `https://noembed.com/embed?url=...`. No API key.
- `POST /api/generate` accepts optional `youtube_url`. If `prompt` is empty, the YouTube
  context is used with a default prompt. Invalid URL + empty prompt → 400. Metadata fetch
  failure + non-empty prompt → continue with `youtube_error`.
- The LLM user message appends `YouTube referansi: <title> — <author>`; the model picks a
  close amp/cab/efx recipe. The response returns `youtube: {id,url,title,author}`.
- **No audio analysis.** The title/author is a hint, not a measurement.

### Approximate audio preview

- `frontend/src/TonePreview.jsx` is lazy-loaded by the editor's **Sesi Önizle** button;
  `frontend/src/previewMap.js` maps the tone's `AMP`/`CAB` display names to one of
  seven NAM A2 captures and one of four cab IRs.
- Player: `T3kPlayer` + `T3kPlayerProvider` from `neural-amp-modeler-wasm`, layout
  `compact`, `defaultExpanded`, `live={false}`, `attribution={false}`. The user can
  override the mapped model/IR and choose one of three DI takes.
- Assets: `/preview/models/*.nam`, `/preview/irs/*.ir`, `/preview/inputs/*.di`;
  standard 48 kHz WAV bytes for IR/DI, intentionally using `.ir`/`.di` so IDM's
  browser integration does not intercept them as `.wav` downloads.
- HTTPS is required: AudioWorklet is only available in a secure context. On plain
  LAN HTTP the panel shows the tailnet HTTPS URL instead of the player.
- Basic auth: AudioWorklet module fetches do not carry the page's credentials, so
  `BasicAuthMiddleware` exempts `/assets/nam-worklet-*` and `/assets/nam-engine-*`.
- No server rendering, no mic input, no MG-101 DSP; approximate amp + cab only.

### SQLite

```
tones(id TEXT PRIMARY KEY, name TEXT, spec_json TEXT, created_at TEXT, updated_at TEXT, favorite INTEGER DEFAULT 0)
settings(key TEXT PRIMARY KEY, value TEXT)
```

- Seed the 5 recipes into `tones` on first run (ids stable, e.g. `recipe-clean-jc120`).
- `settings` defaults: `render_mode=factory`, `llm_model=beam-contributor`,
  `default_bpm=120`.

## Frontend

Single-page app, view state only (no router). Same origin `/api`.

### Views

1. **Üret** (default)
   - Hero: “Bugün hangi ton?” + textarea + example chips
     (`80'ler thrash ritim`, `blues lead`, `clean ambient`, `modern metal`).
   - Primary button **Tone Üret**. Status line: LLM model / manual mode.
   - After generation: the tone editor below, with the prompt kept for refinement.
   - Refinement chips: `Daha parlak`, `Daha az gain`, `Daha tok`, `Daha geniş`.
2. **Ton Editörü** (part of Üret view)
   - Signal-chain cards in order: `P.L, GATE, CMP, EFX, AMP, CAB, EQ, MOD, DLY, RVB`.
   - Each card: on/off toggle, model `<select>`, knobs.
   - Knob: circular SVG + pointer, value 0–100, keyboard/range accessible.
   - Bypassed card dimmed; active card amber left edge.
   - Footer: **Tonu İndir** (render), **Sesi Önizle** (lazy NAM panel),
     **Kütüphaneye Kaydet**, **Sıfırla**.
3. **Kütüphane**
   - Card grid: name, amp model, date, favorite star; actions: Aç, İndir, Sil.
4. **Ayarlar**
   - Render mode: `Fabrika kabinleri` / `Template (IR)`.
   - Template upload/drop zone; show name/size; delete.
   - LLM model select (`beam-contributor`, `iceman-contributor-free`).
   - API status from `/api/health`.
   - Default BPM.
5. **Yardım**
   - QuickTone import steps (Import → 7C), port-lock note, 8402-byte format,
     IR/template note, free-model privacy note.

### Design: dark studio / amp

- Tokens:
  - `--bg:#0A0A0B`, `--panel:#141416`, `--panel-2:#1B1B1E`, `--line:#2B2B30`,
    `--text:#F2EFE9`, `--muted:#A29C92`, `--amber:#E8A33D`, `--amber-2:#F2C46D`,
    `--red:#C24B3A`, `--green:#6FAF7A`.
  - Radius 6px; 1px borders; no heavy shadows.
  - Fonts: `Bebas Neue` headings, `Inter` body, `JetBrains Mono` numeric values
    (Google Fonts `<link>`).
- Top bar: “MG-101 TON LAB” wordmark, small amber LED, status text.
- Left nav: 220px, text buttons with a 2px amber active bar.
- Amp head strip above the editor: brushed-metal gradient, “MG-101” badge,
  master volume knob (decorative), grille texture via `repeating-linear-gradient`.
- Cards feel like pedal/amp panels: dark metal, thin warm border, small uppercase
  labels, amber values.
- Buttons: primary amber with dark text; secondary transparent with border.
- Empty states and toasts in Turkish.
- Responsive: sidebar collapses to top tabs under 900px.

### Turkish copy (use these exact strings where applicable)

- `Tone Üret`, `Ton Editörü`, `Kütüphane`, `Ayarlar`, `Yardım`
- `Bugün hangi ton?`, `Nasıl bir ton istiyorsun?`, `Örn: 80'ler thrash metal ritim`
- `Üret`, `Yeniden Üret`, `Tonu İndir`, `Kütüphaneye Kaydet`, `Sıfırla`
- `Fabrika kabinleri`, `Template (IR)`, `Şablon yükle`
- `LLM hazır`, `Manuel mod`, `Hazır tarif kullanıldı`
- `QuickTone'da Import → 7C`, `Sunucu cihaza doğrudan yazamaz`
- `Kaydedildi`, `İndirildi`, `Silinsin mi?`, `Vazgeç`

## Docker / deploy

- `Dockerfile`: Node 22 build stage → Python 3.12 slim runtime.
- `docker-compose.yml`: image `nux-tone-app:latest`, port `8102:8000`,
  volume `/DATA/AppData/nux-tone:/data`, `env_file: ~/nux-tone-app/.env`,
  `restart: unless-stopped`, `mem_limit: 512m`, `x-casaos` metadata (name
  “MG-101 Tone Lab”, category “AI”, port 8102, Turkish description).
- Healthcheck: `GET /api/health`.
- The app serves `/icon.svg` from the frontend public dir.

## Acceptance criteria

- `pytest` passes (backend tests cover health, catalog, render 8402 B, auth,
  tones CRUD, template upload, LLM fallback with a mock, worklet asset auth exemption).
- `npm run build` succeeds.
- Docker image builds on the server; container healthy; `curl` health 200.
- UI loads with Basic auth; generate (real LLM or fallback) produces a tone;
  download returns an 8402-byte file; library save/load works; settings persist.
- Live HTTPS: **Sesi Önizle** loads the mapped `.nam` model, `.ir` cab and `.di`
  take; the player reaches the Pause state with no error. Plain HTTP shows the
  HTTPS warning instead.
- A YouTube link with an empty prompt returns `youtube.title` and a valid tone; an
  invalid link + empty prompt returns 400; a metadata failure + prompt still returns 200.
- No secret in git; `.env.example` only.
