<div align="center">

<img src="docs/assets/hero.jpg" alt="MG-101 Ton Lab — processor, guitar and cabinet illustration" width="100%">

# MG-101 Ton Lab

**Describe a tone. Download a patch. Plug in and play.**

A personal NUX MG-101 tone designer that runs on a home server (Docker/CasaOS):
type what you hear in your head, a free LLM turns it into a tone spec, you tweak
the knobs, and you download an **8402-byte** `.mg101patch` to import into slot
**7C** with QuickTone. The browser can also preview the tone through an
approximate NAM/IR chain before you ever touch the hardware.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](#)
[![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)](#)
[![Docker](https://img.shields.io/badge/Docker-CasaOS-2496ED?logo=docker&logoColor=white)](#)

</div>

> The server cannot reach the guitar processor. The app produces a file; writing to
> the device is done with QuickTone Import. Direct MIDI is not used because QuickTone
> locks the MIDI port while it is open.

## At a glance

| | |
|---|---|
| 🎛️ **Patch format** | `.mg101patch`, exactly **8402 bytes** |
| 📥 **Import** | QuickTone → slot **7C** (scratch slot) |
| 🔊 **Amps** | 25 MG-101 amps mapped to 7 NAM captures |
| 🗄️ **Cabinets** | 27 MG-101 cabs mapped to 4 impulse responses |
| 🎧 **Preview** | Approximate browser chain (NAM + IR, HTTPS only) |
| 💸 **LLM cost** | $0 — free OpenCode Go models |

## Features

<div align="center">
<img src="docs/assets/illus-youtube.jpg" alt="Play button and electric guitar illustration" width="820">
</div>

| Feature | What it does |
|---|---|
| 🎛️ **Generate** (`Tone Üret`) | Natural language → free OpenCode Go model (`beam-contributor` / `iceman-contributor-free`) → tone spec. Built-in recipes when no model is available. |
| 🔗 **YouTube link** | Video title/channel via oEmbed passed to the LLM as a reference. No audio analysis — if the title misleads, type the song name. |
| 🎚️ **Tone Editor** (`Ton Editörü`) | 10 blocks (P.L, GATE, CMP, EFX, AMP, CAB, EQ, MOD, DLY, RVB), model picker, 0–100 knobs; factory cabinets by default. |
| 🔊 **Preview Sound** (`Sesi Önizle`) | One-panel approximate preview: DI → gate → CMP → EFX → NAM amp → cab IR → EQ → mod → delay → reverb → limiter. |
| 🗂️ **Library** (`Kütüphane`) | Save, open, download and delete tones (SQLite). |
| ⚙️ **Settings** (`Ayarlar`) | Factory cabinet / template (IR) mode, template upload, LLM model choice. |
| ❓ **Help** (`Yardım`) | QuickTone import steps, format and port notes. |

<div align="center">
<img src="docs/assets/illus-editor.jpg" alt="Tone editor knob panel illustration" width="820">
</div>

## How it works

<div align="center">
<img src="docs/assets/illus-flow.jpg" alt="From browser prompt to tone spec to pedal illustration" width="820">
</div>

```mermaid
flowchart LR
    A["Describe a tone<br/>(or paste a YouTube link)"] --> B["Free LLM<br/>OpenCode Go"]
    B --> C["Tone spec<br/>(JSON)"]
    C --> D["Tone editor<br/>(10 blocks)"]
    D --> E["Renderer"]
    E --> F[".mg101patch<br/>8402 bytes"]
    F --> G["QuickTone Import<br/>slot 7C"]
    D -.-> H["Library<br/>(SQLite)"]
```

### Preview signal chain (approximate)

```mermaid
flowchart LR
    DI["DI sample"] --> Gate["Gate"] --> CMP["Compressor"] --> EFX["EFX"]
    EFX --> Amp["NAM amp"] --> Cab["Cab IR"] --> EQ["EQ"] --> Mod["Mod"]
    Mod --> DLY["Delay"] --> RVB["Reverb"] --> Lim["Limiter"] --> Out["Master out"]
```

This chain is a Web Audio approximation for getting an idea — **it is not the
MG-101's own DSP**, and final judgement belongs to the device. Details and limits
are in [Previewing sound](#previewing-sound-approximate) below.

## Live (2026-12-05)

<div align="center">
<img src="docs/assets/amps.jpg" alt="Amplifier stack illustration" width="820">
</div>

- URL: `http://<tailnet-ip>:8102` (tailnet) or `http://<lan-ip>:8102` (LAN)
- **HTTPS for preview:** `https://<tailnet-host>:8443` (tailnet). The browser
  audio engine (AudioWorklet) only runs in a secure context; on LAN HTTP the preview
  button shows a warning, while generation/download keep working.
- Username: `your-username`; password: in the server's `~/nux-tone-app/.env`
  (the install output printed `password=...`)
- CasaOS app: `nux-tone`; compose `/var/lib/casaos/apps/nux-tone/docker-compose.yml`
- Health: `GET /api/health` → 200; UI `/` → 200
- Redeploy: `cd ~/nux-tone-app && sh deploy/deploy.sh`
- Change password: edit the `APP_PASSWORD` line in `.env`, then
  `docker compose up -d`

**Verified:** backend `16 passed` pytest; real-LLM tone generation in the UI
(`beam-contributor`), YouTube link-only generation (title/channel), `.mg101patch`
download (**8402 bytes**), saving tones to the library, library listing; frontend
`56/56` tests and build green. Listening check of the approximate chain in the
browser is still pending.

**Free models:** default `beam-contributor`; `iceman-contributor-free` can be
selected in Settings. Both run on OpenCode Go at **zero cost**. Prompts/outputs may
be used by the provider for training/improvement; do not write sensitive text.

## Previewing sound (approximate)

The **Preview Sound** panel is **single-mode**: it builds the chain DI → gate →
compressor → EFX → NAM amp → cab IR → EQ → mod → delay → reverb → limiter →
master. The tone's AMP/CAB choice is mapped to the nearest NAM capture + cab IR;
effects are approximated with Web Audio nodes. No server CPU is used; files come
from `/preview/`. **This is not the MG-101's own DSP; it is for getting an idea,
not for final decisions.**

<div align="center">
<img src="docs/assets/illus-preview.jpg" alt="Guitar signal flowing as a waveform into a speaker cabinet" width="820">
</div>

- **Automatic DI selection and manual override:** on every new generation / library
  pick, the panel chooses one of four samples by looking at signals in the prompt +
  tone name, falling back to amp gain when there is no signal. Text keys are checked
  in order: lead → clean → metal → crunch; without text, normalized gain ≤0.35 picks
  clean, ≤0.65 picks crunch, above that metal. Clean-family amps are never forced to
  metal, nor high-gain amps to clean. The "Automatic" chip returns to auto-selection;
  any of the four DI chips can be picked **manually**. A manual choice stays within
  the same tone and resets to automatic on the next generation.
- **Approximate limits:** the gate is an AudioWorklet (HTTPS required); reverb length
  is fixed by the chosen reverb type's IR, so the decay knob is not audible with a
  real IR; only **A2-compatible** NAM captures play; there is no live input
  (microphone/audio interface), ready DI samples are used. EQ uses catalog
  frequencies; some mod/pitch types fall back to chorus or are unsupported and pass
  through directly. Toggling a block or changing a model rebuilds the chain; knob
  changes apply live.
- 7 models: Roland JC-120, Fender Deluxe, Vox AC10, Marshall JCM800, Dumble ODS,
  Ampeg V-2, EVH 5153. The 25 MG-101 amps map onto these.
- 4 cab IRs: Mesa 412, Celestion G12, Eminence Governor, Ampeg 8x10. The 27 MG-101
  cabinets map onto these.
- 4 DI samples: jazz/clean, crunch rhythm, thrash rhythm (metal), lead.
- Reverb IRs: demo `plate` / `spring` files, generated `room` / `hall` impulses.
  Source and license: `frontend/public/preview/CREDITS.md`.
- **HTTPS required:** AudioWorklet needs a secure context. Use the tailnet HTTPS
  address: `https://<tailnet-host>:8443`. On LAN HTTP the panel shows a
  warning and no AudioContext is created; tone generation / download keep working.
  Tailscale serve target:
  `docker exec tailscale tailscale serve --bg --https=8443 http://127.0.0.1:8102`.
- Basic-auth exception: `/assets/nam-worklet-*` and `/assets/nam-engine-*` are
  accessible without a password because AudioWorklet module requests do not carry
  the Basic auth header. Every other endpoint is protected.
- The `.ir` / `.di` extensions are deliberately not `.wav`: a browser download
  extension intercepts `.wav` requests and returns an empty response (204), breaking
  decode. The files are plain 48 kHz WAV. Details: `frontend/public/preview/CREDITS.md`.
- Import the final tone into slot 7C and listen on the device.

## Local development

```bash
# backend
uv venv --python 3.12 .venv
uv pip install -r backend/requirements.txt
uvicorn app:app --app-dir backend --reload --port 8000
```

```bash
# frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Vite proxies `/api` requests to `127.0.0.1:8000`. The browser asks for Basic auth;
without a `.env`, `APP_USERNAME=your-username` and `APP_PASSWORD=change-me` are assumed.

## Docker

```bash
docker build -t nux-tone-app:latest .
docker compose up -d
```

On the server the real `.env` is `~/nux-tone-app/.env`; compose reads it.
It never enters git. Template:

```
APP_USERNAME=your-username
APP_PASSWORD=<strong-password>
LLM_BASE_URL=https://opencode.ai/inference/go/openai/v1
LLM_API_KEY=<OpenCode Go key>
LLM_MODEL=beam-contributor
TZ=Europe/Istanbul
```

## API summary

`GET /api/health` · `GET /api/catalog` · `GET /api/recipes`
`POST /api/generate` · `POST /api/render`
`GET/POST /api/tones` · `GET/PUT/DELETE /api/tones/{id}`
`GET/PUT /api/settings` · `POST/DELETE /api/template`

All endpoints require Basic auth, except `/api/health`, `/icon.svg` and the NAM
engine files (`/assets/nam-worklet-*`, `/assets/nam-engine-*`).

## Format / security

<div align="center">
<img src="docs/assets/illus-library.jpg" alt="Shelves with tone library boxes and cabinets" width="820">
</div>

- `.mg101patch` = **8402 bytes**; name 109, BPM 95/96, selectors 4-14, chain
  97-108, IR 0x82. Renderer: `backend/renderer.py`; catalog: `backend/catalog/`.
- Import **permanently writes the selected slot**; use the 7C scratch slot.
- Factory-cabinet mode zeroes the IR region; template mode keeps the `CT-BOGNA` IR
  in slot 1A.
- Preview assets (`/preview/models/*.nam`, `/preview/irs/*.ir`,
  `/preview/inputs/*.di`) require a password; only the NAM engine files are open.
- Free models may use prompts/outputs for training; fine for non-sensitive tone
  requests. Do not write sensitive text.

## Sources

Engine and tone guide: `../NUX-MG101-Preset-Uretici/` (private sibling project;
`TONES.md`, `PROMPT.md`, `nux_tone.py`). Catalog data derives from
`gohyperdev/mg101-studio` (MIT).
