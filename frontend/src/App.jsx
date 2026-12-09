import React, { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import SignalRail from "./SignalRail.jsx";
import BlockPanel from "./BlockPanel.jsx";
import { del, get, post, put } from "./api.js";
import { clampSelection, formatTime, ANALYZE_STEPS, stepIndexForStage, zoomAt, panView } from "./sectionUtils.js";
import { BoltIcon, LibraryIcon, SettingsIcon, HelpIcon } from "./Icons.jsx";

const TonePreview = lazy(() => import("./TonePreview.jsx"));

const UI_ORDER = ["gate", "cmp", "efx", "amp", "cab", "eq", "mod", "dly", "rvb", "sr"];
const BLOCK_LABELS = {
  sr: "P.L",
  gate: "GATE",
  cmp: "CMP",
  efx: "EFX",
  amp: "AMP",
  cab: "CAB",
  eq: "EQ",
  mod: "MOD",
  dly: "DLY",
  rvb: "RVB",
};

const EXAMPLE_CHIPS = ["80'ler thrash ritim", "blues lead", "clean ambient", "modern metal"];
const REFINE_CHIPS = ["Daha parlak", "Daha az gain", "Daha tok", "Daha geniş"];

const FALLBACK_TONE = {
  name: "YENI TON",
  bpm: 120,
  blocks: {
    gate: { on: true, model: "NR", knobs: { sens: 50, decay: 30 } },
    cmp: { on: false, model: "RED COMP", knobs: { output: 50, sensitivity: 50 } },
    efx: { on: false, model: "T SCREAMER", knobs: { drive: 20, tone: 55, level: 70 } },
    amp: { on: true, model: "JAZZ CLEAN", knobs: { gain: 40, bright: 0, level: 70, bass: 50, middle: 50, treb: 55 } },
    eq: { on: false, model: "6-EQ", knobs: { parameter_0: 50, parameter_1: 50, parameter_2: 50, parameter_3: 50, parameter_4: 50, parameter_5: 50 } },
    mod: { on: false, model: "CE-1", knobs: { inten: 50, depth: 40, rate: 40 } },
    dly: { on: false, model: "ANALOG DELAY", knobs: { rate: 30, echo: 30, inten: 20 } },
    rvb: { on: true, model: "ROOM", knobs: { decay: 25, tone: 50, level: 20 } },
    cab: { on: true, model: "JAZZ 212", knobs: { level: 60, low_cut: 50, high_cut: 50 } },
    sr: { knobs: { patch_min: 0, patch_max: 100, patch_level: 75, patch_level_position: 1 } },
  },
};

function clone(obj) {
  return JSON.parse(JSON.stringify(obj));
}

function defaultKnobs(model) {
  const knobs = {};
  for (const p of model?.params || []) {
    if (p.values && p.values.length) {
      knobs[p.name] = p.values[0].value;
    } else {
      const min = Number.isFinite(p.min) ? p.min : 0;
      const max = Number.isFinite(p.max) ? p.max : 100;
      knobs[p.name] = Math.round((min + max) / 2);
    }
  }
  return knobs;
}

function buildBlankTone(catalog) {
  if (!catalog?.blocks) return clone(FALLBACK_TONE);
  const byId = Object.fromEntries(catalog.blocks.map((b) => [b.id, b]));
  const blocks = {};
  for (const id of UI_ORDER) {
    const def = byId[id];
    const model = def?.models?.[0];
    const knobs = defaultKnobs(model);
    if (id === "sr") {
      blocks[id] = { knobs: { ...defaultKnobs(model), patch_level: 75, patch_min: 0, patch_max: 100, patch_level_position: 1 } };
    } else {
      const on = ["gate", "amp", "rvb", "cab"].includes(id);
      blocks[id] = { on, model: model?.name || 1, knobs };
    }
  }
  if (blocks.gate) blocks.gate.on = true;
  if (blocks.amp) blocks.amp.on = true;
  if (blocks.cab) blocks.cab.on = true;
  if (blocks.rvb) blocks.rvb.on = true;
  return { name: "YENI TON", bpm: 120, blocks };
}

function normalizeKnobs(model, knobs) {
  const out = { ...(knobs || {}) };
  for (const p of model?.params || []) {
    const fallback = p.values?.[0]?.value ?? Math.round(((p.min ?? 0) + (p.max ?? 100)) / 2);
    if (out[p.name] === undefined) {
      out[p.name] = fallback;
    } else if (p.values && typeof out[p.name] === "string") {
      const needle = out[p.name].toLowerCase();
      const opt = p.values.find(
        (o) => String(o.label).toLowerCase() === needle || String(o.value) === out[p.name],
      );
      if (opt) out[p.name] = opt.value;
    }
  }
  return out;
}

function normalizeTone(tone, catalog) {
  const base = buildBlankTone(catalog);
  if (!tone || typeof tone !== "object") return base;
  const out = {
    ...base,
    name: String(tone.name || base.name).slice(0, 16).toUpperCase(),
    bpm: Number(tone.bpm) || base.bpm,
    blocks: { ...base.blocks },
    _meta: tone._meta && typeof tone._meta === "object" ? tone._meta : undefined,
  };
  const src = tone.blocks || {};
  const byId = Object.fromEntries((catalog?.blocks || []).map((b) => [b.id, b]));
  for (const id of UI_ORDER) {
    const b = src[id] || src[id.toUpperCase()] || src[id.toLowerCase()] || null;
    if (!b) continue;
    const def = byId[id];
    const next = { ...base.blocks[id] };
    if (id !== "sr") next.on = b.on !== false;
    if (b.model !== undefined) next.model = b.model;
    const model =
      def?.models?.find(
        (m) => String(m.name) === String(next.model) || String(m.id) === String(next.model),
      ) || def?.models?.[0];
    if (b.knobs && typeof b.knobs === "object") {
      next.knobs = normalizeKnobs(model, b.knobs);
    } else if (b.model !== undefined) {
      next.knobs = defaultKnobs(model);
    }
    out.blocks[id] = next;
  }
  return out;
}

function fmtDate(s) {
  if (!s) return "";
  try {
    const d = new Date(s);
    if (Number.isNaN(d.getTime())) return String(s).slice(0, 16);
    return d.toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" });
  } catch {
    return String(s);
  }
}

function filenameFromDisposition(disposition, fallback) {
  if (!disposition) return fallback;
  const m = /filename\*?=(?:UTF-8''|"?)([^";]+)/i.exec(disposition);
  if (m) {
    try { return decodeURIComponent(m[1].replace(/"/g, "")); } catch { return m[1].replace(/"/g, ""); }
  }
  return fallback;
}

function clampInt(v, min, max, fallback) {
  const n = Number(v);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, Math.round(n)));
}

export default function App() {
  const [view, setView] = useState("uret");
  const [catalog, setCatalog] = useState(null);
  const [settings, setSettings] = useState(null);
  const [health, setHealth] = useState(null);
  const [tones, setTones] = useState([]);
  const [prompt, setPrompt] = useState("");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [youtubeInfo, setYoutubeInfo] = useState(null);
  const [analyzeFile, setAnalyzeFile] = useState(null);
  const [analyzeBusy, setAnalyzeBusy] = useState(false);
  const [analyzeStage, setAnalyzeStage] = useState("");
  const [analyzeElapsed, setAnalyzeElapsed] = useState(0);
  const [analyzeSummary, setAnalyzeSummary] = useState(null);
  const [analyzeWarning, setAnalyzeWarning] = useState("");
  const [tmGear, setTmGear] = useState(() => {
    const fallback = { model: "", type: "generic", pickups: "", position: "bridge" };
    try {
      const saved = JSON.parse(localStorage.getItem("mg101.gearProfile"));
      if (saved && typeof saved === "object") return { ...fallback, ...saved };
    } catch {
      /* localStorage yoksa varsayılan profil */
    }
    return fallback;
  });
  const [tmSong, setTmSong] = useState("");
  const [tmArtist, setTmArtist] = useState("");
  const [tmPart, setTmPart] = useState("rhythm");
  const [tmToneType, setTmToneType] = useState("auto");
  const [tmBusy, setTmBusy] = useState(false);
  const [tmResult, setTmResult] = useState(null);
  const [tmSongs, setTmSongs] = useState([]);
  const [libFilter, setLibFilter] = useState("all");
  const [waveJobId, setWaveJobId] = useState(null);
  const [peaksData, setPeaksData] = useState(null);
  const [waveView, setWaveView] = useState(null);
  const [selection, setSelection] = useState({ start: 0, end: 30 });
  const [roleSel, setRoleSel] = useState("rhythm");
  const [playingSel, setPlayingSel] = useState(false);
  const waveCanvasRef = useRef(null);
  const audioRef = useRef(null);
  const dragRef = useRef(null);

  useEffect(() => {
    if (!analyzeBusy) {
      setAnalyzeElapsed(0);
      return undefined;
    }
    const t0 = Date.now();
    const iv = setInterval(() => setAnalyzeElapsed(Math.floor((Date.now() - t0) / 1000)), 1000);
    return () => clearInterval(iv);
  }, [analyzeBusy]);

  useEffect(() => {
    try {
      localStorage.setItem("mg101.gearProfile", JSON.stringify(tmGear));
    } catch {
      /* kayıt başarısızsa profil bu oturumda yaşar */
    }
  }, [tmGear]);

  useEffect(() => {
    get("/api/song-library")
      .then((r) => setTmSongs(r.songs || []))
      .catch(() => setTmSongs([]));
  }, []);
  const [tone, setTone] = useState(() => clone(FALLBACK_TONE));
  const [loading, setLoading] = useState(true);
  const [genLoading, setGenLoading] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [saving, setSaving] = useState(false);
  const [statusLine, setStatusLine] = useState("");
  const [toasts, setToasts] = useState([]);
  const [lastBytes, setLastBytes] = useState(null);
  const [selectedToneId, setSelectedToneId] = useState(null);
  const [busyToneId, setBusyToneId] = useState(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [selectedBlock, setSelectedBlock] = useState("amp");
  const [lastPrompt, setLastPrompt] = useState("");
  const [generationId, setGenerationId] = useState(0);
  const [undoStack, setUndoStack] = useState([]);
  const [libQuery, setLibQuery] = useState("");
  const [libSort, setLibSort] = useState("new");
  const [libFavOnly, setLibFavOnly] = useState(false);
  const [toneB, setToneB] = useState(null);
  const fileRef = useRef(null);
  const patchImportRef = useRef(null);
  const jsonImportRef = useRef(null);

  const blockMap = useMemo(() => Object.fromEntries((catalog?.blocks || []).map((b) => [b.id, b])), [catalog]);

  const filteredTones = useMemo(() => {
    const q = libQuery.trim().toLowerCase();
    let out = tones.filter((t) => {
      if (libFavOnly && !t.favorite) return false;
      if (libFilter === "spotify" && !((t._meta || t.tone?._meta)?.tags || []).includes("spotify")) return false;
      if (!q) return true;
      return `${t.name || ""} ${t.amp || ""}`.toLowerCase().includes(q);
    });
    out = [...out].sort((a, b) => {
      if (libSort === "name") return String(a.name || "").localeCompare(String(b.name || ""), "tr");
      const da = new Date(a.updated_at || a.created_at || 0).getTime() || 0;
      const db = new Date(b.updated_at || b.created_at || 0).getTime() || 0;
      return libSort === "old" ? da - db : db - da;
    });
    return out;
  }, [tones, libQuery, libSort, libFavOnly, libFilter]);

  function toast(message, kind = "info") {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, message, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3200);
  }

  async function refreshTones() {
    try {
      const t = await get("/api/tones");
      setTones(t.tones || t || []);
    } catch (e) {
      toast(`Kütüphane yenilenemedi: ${e.message}`, "error");
    }
  }

  async function loadAll() {
    setLoading(true);
    try {
      const [cat, set, h, t] = await Promise.all([
        get("/api/catalog").catch((e) => ({ _err: e })),
        get("/api/settings").catch((e) => ({ _err: e })),
        get("/api/health").catch((e) => ({ _err: e })),
        get("/api/tones").catch((e) => ({ _err: e })),
      ]);
      if (!cat._err) {
        setCatalog(cat);
        setTone((prev) => {
          if (prev && prev.name === "YENI TON") return buildBlankTone(cat);
          return normalizeTone(prev, cat);
        });
      } else {
        toast(`Katalog yüklenemedi: ${cat._err.message}`, "error");
      }
      if (!set._err) setSettings(set);
      if (!h._err) setHealth(h);
      if (!t._err) setTones(t.tones || t || []);
      if (t._err) toast(`Kütüphane yüklenemedi: ${t._err.message}`, "error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadAll(); }, []);

  useEffect(() => {
    if (health) {
      setStatusLine(health.llm ? `LLM hazır · ${health.model || settings?.llm_model || "model"}` : "Manuel mod");
    }
  }, [health, settings]);

  function updateTone(patch) {
    setTone((prev) => (typeof patch === "function" ? patch(prev) : { ...prev, ...patch }));
  }

  function updateBlock(id, patch) {
    setTone((prev) => {
      const blocks = { ...(prev.blocks || {}) };
      const cur = { ...(blocks[id] || {}) };
      const next = { ...cur, ...patch };
      if (patch.model !== undefined && patch.model !== cur.model) {
        const blockDef = blockMap[id];
        const model = blockDef?.models?.find((m) => String(m.name) === String(patch.model) || String(m.id) === String(patch.model));
        next.knobs = defaultKnobs(model);
        if (id === "sr") {
          next.knobs = { ...defaultKnobs(model), ...next.knobs };
        }
      }
      blocks[id] = next;
      return { ...prev, blocks };
    });
  }

  function updateKnob(blockId, paramName, value) {
    setTone((prev) => {
      const blocks = { ...(prev.blocks || {}) };
      const cur = { ...(blocks[blockId] || {}) };
      const knobs = { ...(cur.knobs || {}), [paramName]: value };
      blocks[blockId] = { ...cur, knobs };
      return { ...prev, blocks };
    });
  }

  function pushUndo(prevTone) {
    setUndoStack((s) => [...s.slice(-9), clone(prevTone)]);
  }

  const actionsRef = useRef({});
  actionsRef.current = {
    save: () => { if (!saving) handleSave(); },
    render: () => { if (!rendering) handleRender(); },
    undo: () => handleUndo(),
  };

  useEffect(() => {
    function onKeyDown(e) {
      const mod = e.ctrlKey || e.metaKey;
      if (!mod) return;
      const key = e.key.toLowerCase();
      const target = e.target;
      const typing = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable);
      if (key === "s") {
        e.preventDefault();
        actionsRef.current.save?.();
      } else if (key === "enter") {
        e.preventDefault();
        actionsRef.current.render?.();
      } else if (key === "z" && !e.shiftKey && !typing) {
        e.preventDefault();
        actionsRef.current.undo?.();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  function swapAB() {
    if (!toneB) {
      setToneB(clone(tone));
      toast(`B slotuna saklandı: "${tone.name}" — A/B Değiştir ile karşılaştır`, "info");
      return;
    }
    pushUndo(tone);
    const a = tone;
    setTone(toneB);
    setToneB(a);
    setGenerationId((n) => n + 1);
    toast(`Aktif: "${toneB.name}"`, "info");
  }

  function handleUndo() {
    if (!undoStack.length) return;
    setTone(undoStack[undoStack.length - 1]);
    setUndoStack(undoStack.slice(0, -1));
    setGenerationId((n) => n + 1);
    toast("Önceki ton geri geldi", "info");
  }

  async function handleGenerate(overridePrompt) {
    const p = (overridePrompt ?? prompt).trim();
    const yt = youtubeUrl.trim();
    if (!p && !yt) { toast("Bir ton isteği veya YouTube linki yaz.", "warn"); return; }
    setGenLoading(true);
    try {
      const body = {
        prompt: p,
        base_tone: tone,
        model: settings?.llm_model || undefined,
        youtube_url: yt || undefined,
      };
      const res = await post("/api/generate", body);
      const nextTone = normalizeTone(res.tone, catalog);
      pushUndo(tone);
      setTone(nextTone);
      setYoutubeInfo(res.youtube || null);
      setLastPrompt(p || String(res.youtube?.title || ""));
      setGenerationId((n) => n + 1);
      setPreviewOpen(true);
      if (overridePrompt) setPrompt(overridePrompt);
      const src = res.source === "recipe" ? "Hazır tarif kullanıldı" : "Tone üretildi";
      setStatusLine(res.source === "recipe" ? "Hazır tarif kullanıldı" : (health?.llm ? `LLM hazır · ${res.model || settings?.llm_model || ""}` : "Manuel mod"));
      if (res.youtube) toast(`YouTube: ${res.youtube.title}`, "info");
      if (res.youtube_error) toast(res.youtube_error, "warn");
      if (res.warning) toast(res.warning, "warn");
      else if (!res.youtube_error) toast(src, "success");
    } catch (e) {
      toast(`Üretim başarısız: ${e.message}`, "error");
    } finally {
      setGenLoading(false);
    }
  }

  async function pollAnalyzeJob(jobId) {
    let job = null;
    for (let i = 0; i < 240; i++) {
      job = await get(`/api/jobs/${jobId}`);
      if (job.status === "done" || job.status === "error") break;
      setAnalyzeStage(job.stage || "prepare");
      await new Promise((r) => setTimeout(r, 2500));
    }
    if (!job || job.status !== "done") throw new Error(job?.error || "Analiz zaman aşımı");
    return job;
  }

  function applyAnalyzeResult(result) {
    if (result.analysis) setAnalyzeSummary(result.analysis);
    if (result.warning) {
      setAnalyzeWarning(result.warning);
      toast(result.warning, "warn");
    }
    if (result.tone) {
      pushUndo(tone);
      setTone(normalizeTone(result.tone, catalog));
      setPreviewOpen(true);
      setGenerationId((n) => n + 1);
      toast("Şarkı dinlendi, ton üretildi", "success");
    } else {
      toast("Analiz bitti ama ton üretilemedi", "warn");
    }
  }

  async function loadPeaks(jobId) {
    try {
      const p = await get(`/api/jobs/${jobId}/peaks`);
      setPeaksData(p);
      setWaveView(null);
      setSelection(clampSelection(0, 30, p.duration_sec || 30));
    } catch {
      setPeaksData(null);
    }
  }

  async function handleAnalyze() {
    if (!analyzeFile && !youtubeUrl.trim()) {
      toast("Önce YouTube linki yapıştır ya da ses dosyası seç.", "warn");
      return;
    }
    setAnalyzeBusy(true);
    setAnalyzeStage("prepare");
    setAnalyzeWarning("");
    setAnalyzeSummary(null);
    try {
      const form = new FormData();
      if (analyzeFile) form.append("file", analyzeFile);
      if (youtubeUrl.trim()) form.append("youtube_url", youtubeUrl.trim());
      form.append("prompt", prompt.trim());
      if (settings?.llm_model) form.append("model", settings.llm_model);
      const res = await fetch("/api/analyze", { method: "POST", body: form });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d?.detail || `HTTP ${res.status}`);
      }
      const { job_id: jobId } = await res.json();
      setWaveJobId(jobId);
      const job = await pollAnalyzeJob(jobId);
      applyAnalyzeResult(job.result || {});
      loadPeaks(jobId);
    } catch (e) {
      toast(`Analiz başarısız: ${e.message}`, "error");
    } finally {
      setAnalyzeBusy(false);
      setAnalyzeStage("");
    }
  }

  async function handleSectionAnalyze() {
    if (!waveJobId) return;
    setAnalyzeBusy(true);
    setAnalyzeStage("section");
    setAnalyzeWarning("");
    try {
      const res = await post("/api/analyze", {
        source_job_id: waveJobId,
        start_sec: selection.start,
        duration_sec: Math.round((selection.end - selection.start) * 100) / 100,
        role: roleSel,
        prompt: prompt.trim(),
        model: settings?.llm_model || undefined,
      });
      const job = await pollAnalyzeJob(res.job_id);
      applyAnalyzeResult(job.result || {});
    } catch (e) {
      toast(`Analiz başarısız: ${e.message}`, "error");
    } finally {
      setAnalyzeBusy(false);
      setAnalyzeStage("");
    }
  }

  async function handleToneMatch() {
    if (!tmSong.trim()) {
      toast("Önce şarkı adı yaz ya da popüler şarkılardan seç.", "warn");
      return;
    }
    setTmBusy(true);
    try {
      const res = await post("/api/tone-match", {
        song: tmSong.trim(),
        artist: tmArtist.trim(),
        part: tmPart,
        tone_type: tmToneType,
        gear: { guitar: tmGear, processor: "NUX MG-101" },
      });
      setTmResult(res);
      if (res.warning) toast(res.warning, "warn");
    } catch (e) {
      toast(`Tone Match başarısız: ${e.message}`, "error");
    } finally {
      setTmBusy(false);
    }
  }

  function tmApplyToEditor() {
    if (!tmResult?.tone) return;
    setTone(normalizeTone(tmResult.tone, catalog));
    setGenerationId((n) => n + 1);
    toast("Ton editöre yüklendi", "success");
  }

  const waveDur = peaksData?.duration_sec || 0;
  const viewStart = waveView?.start ?? 0;
  const viewEnd = waveView?.end ?? waveDur;

  useEffect(() => {
    const canvas = waveCanvasRef.current;
    if (!canvas || !peaksData) return;
    const ctx = canvas.getContext("2d");
    const W = canvas.width;
    const H = canvas.height;
    ctx.clearRect(0, 0, W, H);
    const peaks = peaksData.peaks || [];
    const dur = peaksData.duration_sec || 0;
    const span = Math.max(0.001, viewEnd - viewStart);
    const bw = W / Math.max(1, peaks.length);
    peaks.forEach((p, i) => {
      const t = (i / Math.max(1, peaks.length)) * dur;
      if (t < viewStart || t > viewEnd) return;
      const x = ((t - viewStart) / span) * W;
      const inside = t >= selection.start && t <= selection.end;
      ctx.fillStyle = inside ? "#f5a623" : "#55708f";
      const h = Math.max(2, p * H * 0.9);
      ctx.fillRect(x, (H - h) / 2, Math.max(1, bw - 0.5), h);
    });
    ctx.fillStyle = "#ffb020";
    [selection.start, selection.end].forEach((t) => {
      if (t < viewStart || t > viewEnd) return;
      const x = ((t - viewStart) / span) * W;
      ctx.fillRect(x - 1, 0, 2, H);
    });
  }, [peaksData, selection, waveView, viewStart, viewEnd]);

  useEffect(() => {
    const canvas = waveCanvasRef.current;
    if (!canvas || !peaksData) return undefined;
    const onWheel = (e) => {
      e.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const frac = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
      const center = viewStart + frac * (viewEnd - viewStart);
      setWaveView(zoomAt(viewStart, viewEnd, center, e.deltaY < 0 ? 1.4 : 1 / 1.4, waveDur));
    };
    canvas.addEventListener("wheel", onWheel, { passive: false });
    return () => canvas.removeEventListener("wheel", onWheel);
  }, [peaksData, waveView, viewStart, viewEnd, waveDur]);

  function waveTimeFromEvent(e) {
    const rect = waveCanvasRef.current.getBoundingClientRect();
    const frac = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    return viewStart + frac * (viewEnd - viewStart);
  }

  function togglePlaySelection() {
    const audio = audioRef.current;
    if (!audio) return;
    if (playingSel) {
      audio.pause();
      setPlayingSel(false);
      return;
    }
    audio.currentTime = selection.start;
    audio.play().then(() => setPlayingSel(true)).catch(() => {
      toast("Ses çalınamadı", "error");
      setPlayingSel(false);
    });
  }

  async function handleRender() {
    setRendering(true);
    try {
      const res = await fetch("/api/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tone }),
      });
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try { const d = await res.json(); msg = d.detail || d.message || msg; } catch {}
        throw new Error(msg);
      }
      const blob = await res.blob();
      const name = filenameFromDisposition(res.headers.get("Content-Disposition"), `${(tone.name || "tone").replace(/[^A-Za-z0-9_-]+/g, "_")}.mg101patch`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setLastBytes(blob.size);
      toast(`İndirildi · ${blob.size} byte`, "success");
    } catch (e) {
      toast(`İndirme başarısız: ${e.message}`, "error");
    } finally {
      setRendering(false);
    }
  }

  async function handleSave() {
    setSaving(true);
    try {
      const res = await post("/api/tones", { tone });
      toast("Kaydedildi", "success");
      await refreshTones();
      if (res?.id) setSelectedToneId(res.id);
    } catch (e) {
      toast(`Kaydetme başarısız: ${e.message}`, "error");
    } finally {
      setSaving(false);
    }
  }

  function handleReset() {
    pushUndo(tone);
    setTone(buildBlankTone(catalog));
    setLastPrompt("");
    setGenerationId((n) => n + 1);
    setLastBytes(null);
    toast("Sıfırlandı — Geri Al ile dönebilirsin", "info");
  }

  async function openTone(item) {
    setBusyToneId(item.id);
    try {
      const full = await get(`/api/tones/${item.id}`);
      pushUndo(tone);
      setTone(normalizeTone(full.tone, catalog));
      setSelectedToneId(item.id);
      setLastPrompt("");
      setGenerationId((n) => n + 1);
      setView("uret");
      toast(`"${full.tone?.name || item.name}" açıldı`, "success");
    } catch (e) {
      toast(`Ton açılamadı: ${e.message}`, "error");
    } finally {
      setBusyToneId(null);
    }
  }

  async function downloadToneItem(item) {
    setBusyToneId(item.id);
    try {
      const full = await get(`/api/tones/${item.id}`);
      const nextTone = normalizeTone(full.tone, catalog);
      pushUndo(tone);
      setTone(nextTone);
      setSelectedToneId(item.id);
      const res = await fetch("/api/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tone: nextTone }),
      });
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try { const d = await res.json(); msg = d.detail || d.message || msg; } catch {}
        throw new Error(msg);
      }
      const blob = await res.blob();
      const name = filenameFromDisposition(res.headers.get("Content-Disposition"), `${(nextTone.name || "tone").replace(/[^A-Za-z0-9_-]+/g, "_")}.mg101patch`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setLastBytes(blob.size);
      toast(`İndirildi · ${blob.size} byte`, "success");
    } catch (e) {
      toast(`İndirme başarısız: ${e.message}`, "error");
    } finally {
      setBusyToneId(null);
    }
  }

  async function deleteToneItem(item) {
    if (!window.confirm(`"${item.name}" silinsin mi?`)) return;
    setBusyToneId(item.id);
    try {
      await del(`/api/tones/${item.id}`);
      toast("Silindi", "success");
      if (selectedToneId === item.id) setSelectedToneId(null);
      await refreshTones();
    } catch (e) {
      toast(`Silme başarısız: ${e.message}`, "error");
    } finally {
      setBusyToneId(null);
    }
  }

  async function toggleToneFlag(item, patch) {
    setBusyToneId(item.id);
    try {
      await put(`/api/tones/${item.id}`, patch);
      await refreshTones();
    } catch (e) {
      toast(`Güncellenemedi: ${e.message}`, "error");
    } finally {
      setBusyToneId(null);
    }
  }

  async function duplicateToneItem(item) {
    setBusyToneId(item.id);
    try {
      const full = await get(`/api/tones/${item.id}`);
      const copy = { ...full.tone, name: `${full.tone?.name || "TON"} KOPYA`.slice(0, 16) };
      await post("/api/tones", { tone: copy });
      toast(`"${copy.name}" oluşturuldu`, "success");
      await refreshTones();
    } catch (e) {
      toast(`Çoğaltılamadı: ${e.message}`, "error");
    } finally {
      setBusyToneId(null);
    }
  }

  function loadImportedTone(nextTone, label) {
    pushUndo(tone);
    setTone(normalizeTone(nextTone, catalog));
    setSelectedToneId(null);
    setLastPrompt("");
    setGenerationId((n) => n + 1);
    setPreviewOpen(true);
    toast(`${label} editöre yüklendi — Geri Al ile dönebilirsin`, "success");
  }

  async function importPatchFile(file) {
    if (!file) return;
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/import-patch", { method: "POST", body: fd });
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try { const d = await res.json(); msg = d.detail || d.message || msg; } catch {}
        throw new Error(msg);
      }
      const data = await res.json();
      loadImportedTone(data.tone, `"${data.tone?.name || file.name}"`);
    } catch (e) {
      toast(`Patch yüklenemedi: ${e.message}`, "error");
    } finally {
      if (patchImportRef.current) patchImportRef.current.value = "";
    }
  }

  async function importJsonFile(file) {
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const nextTone = parsed?.tone || parsed;
      if (!nextTone || typeof nextTone !== "object" || !nextTone.blocks) throw new Error("Geçerli bir ton JSON'u değil (blocks eksik).");
      loadImportedTone(nextTone, `"${nextTone.name || file.name}"`);
    } catch (e) {
      toast(`JSON yüklenemedi: ${e.message}`, "error");
    } finally {
      if (jsonImportRef.current) jsonImportRef.current.value = "";
    }
  }

  function exportJson() {
    const blob = new Blob([JSON.stringify({ tone }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(tone.name || "tone").replace(/[^A-Za-z0-9_-]+/g, "_")}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    toast("JSON indirildi", "success");
  }

  async function saveSettings(patch) {
    try {
      const next = { ...(settings || {}), ...patch };
      const res = await put("/api/settings", patch);
      setSettings(res && !res._err ? { ...next, ...res } : next);
      toast("Ayarlar kaydedildi", "success");
      const h = await get("/api/health").catch(() => null);
      if (h) setHealth(h);
    } catch (e) {
      toast(`Ayar kaydedilemedi: ${e.message}`, "error");
    }
  }

  async function uploadTemplate(file) {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/template", { method: "POST", body: fd });
      if (!res.ok) {
        let msg = `HTTP ${res.status}`;
        try { const d = await res.json(); msg = d.detail || d.message || msg; } catch {}
        throw new Error(msg);
      }
      toast("Şablon yüklendi", "success");
      const s = await get("/api/settings").catch(() => null);
      if (s) setSettings(s);
      const h = await get("/api/health").catch(() => null);
      if (h) setHealth(h);
    } catch (e) {
      toast(`Şablon yüklenemedi: ${e.message}`, "error");
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function deleteTemplate() {
    if (!window.confirm("Şablon silinsin mi?")) return;
    try {
      await del("/api/template");
      toast("Şablon silindi", "success");
      const s = await get("/api/settings").catch(() => null);
      if (s) setSettings(s);
      const h = await get("/api/health").catch(() => null);
      if (h) setHealth(h);
    } catch (e) {
      toast(`Şablon silinemedi: ${e.message}`, "error");
    }
  }

  const visibleTones =
    libFilter === "spotify"
      ? tones.filter((t) => ((t._meta || t.tone?._meta)?.tags || []).includes("spotify"))
      : tones;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-text mono">MG-101</span>
          <span className="brand-sub mono">TON LAB</span>
        </div>
        <div className="topbar-right">
          <span className={`conn-dot ${health?.llm ? "ok" : ""}`} aria-hidden="true" />
          <span className="topbar-status">{health?.llm ? "LLM hazır" : "Manuel mod"}</span>
          <span className="topbar-model mono">{settings?.llm_model || health?.model || "—"}</span>
        </div>
      </header>

      <div className="shell">
        <nav className="sidebar" aria-label="Ana menü">
          <NavBtn id="uret" label="Üret" view={view} setView={setView} Icon={BoltIcon} />
          <NavBtn id="kutuphane" label="Kütüphane" view={view} setView={setView} Icon={LibraryIcon} />
          <NavBtn id="ayarlar" label="Ayarlar" view={view} setView={setView} Icon={SettingsIcon} />
          <NavBtn id="yardim" label="Yardım" view={view} setView={setView} Icon={HelpIcon} />
          <div className="sidebar-foot">
            <div className="sidebar-foot-label">DURUM</div>
            <div className="sidebar-foot-line">{statusLine || "—"}</div>
            <div className="sidebar-foot-line mono small">{lastBytes ? `Son indirme: ${lastBytes} byte` : "8402 byte .mg101patch"}</div>
          </div>
        </nav>

        <main className="main">
          {loading && <div className="loading-bar"><span className="spinner" /> Yükleniyor...</div>}

          {view === "uret" && (
            <div className="view">
              <section className="hero">
                <p className="eyebrow">NUX MG-101 / QUICKTONE 7C</p>
                <h1>Yeni ton</h1>
                <p className="muted hero-sub">Tarz, dönem, gitar veya referans yaz.</p>
                <div className="prompt-row">
                  <textarea
                    className="prompt-input"
                    rows={3}
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    placeholder="Örn: 80'ler thrash metal ritim, sıkı palm mute, az reverb"
                    aria-label="Ton isteği"
                  />
                  <div className="prompt-actions">
                    <button className="btn primary" onClick={() => handleGenerate()} disabled={genLoading}>
                      {genLoading ? <><span className="spinner" /> Üretiliyor...</> : "Tone Üret"}
                    </button>
                    <button className="btn ghost small" type="button" onClick={() => patchImportRef.current?.click()}>
                      .mg101patch Yükle
                    </button>
                    <button className="btn ghost small" type="button" onClick={() => jsonImportRef.current?.click()}>
                      JSON Yükle
                    </button>
                    <input ref={patchImportRef} type="file" accept=".mg101patch,application/octet-stream" className="file-input" hidden onChange={(e) => importPatchFile(e.target.files?.[0])} />
                    <input ref={jsonImportRef} type="file" accept=".json,application/json" className="file-input" hidden onChange={(e) => importJsonFile(e.target.files?.[0])} />
                    <div className="prompt-meta mono small muted">
                      {health?.llm ? `LLM hazır · ${settings?.llm_model || health?.model || ""}` : "Manuel mod · hazır tarif"}
                    </div>
                  </div>
                </div>
                <div className="youtube-row">
                  <span className="youtube-badge">▶ YouTube</span>
                  <input
                    className="input youtube-input"
                    type="url"
                    value={youtubeUrl}
                    onChange={(e) => { setYoutubeUrl(e.target.value); setYoutubeInfo(null); }}
                    placeholder="https://youtube.com/watch?v=… (opsiyonel)"
                    aria-label="YouTube linki"
                  />
                  {youtubeUrl && (
                    <button
                      className="chip"
                      type="button"
                      onClick={() => { setYoutubeUrl(""); setYoutubeInfo(null); }}
                    >
                      Temizle
                    </button>
                  )}
                  <label className="chip">
                    {analyzeFile ? analyzeFile.name : "Ses dosyası seç"}
                    <input
                      type="file"
                      accept="audio/*"
                      hidden
                      onChange={(e) => setAnalyzeFile(e.target.files?.[0] || null)}
                      aria-label="Ses dosyası"
                    />
                  </label>
                  <button
                    className="chip"
                    type="button"
                    onClick={handleAnalyze}
                    disabled={analyzeBusy || (!analyzeFile && !youtubeUrl.trim())}
                  >
                    {analyzeBusy ? "Dinleniyor…" : "Şarkıyı dinle ve ton çıkar"}
                  </button>
                </div>
                {analyzeBusy && (() => {
                  const idx = stepIndexForStage(analyzeStage);
                  const label = idx >= 0 ? ANALYZE_STEPS[idx].label : "İstek gönderiliyor";
                  return (
                    <div className="analyze-panel" role="status" aria-live="polite">
                      <div className="analyze-panel-head">
                        <span className="spinner" />
                        <strong>{label}…</strong>
                        <span className="muted small mono">{formatTime(analyzeElapsed)}</span>
                      </div>
                      <div className="analyze-bar" role="progressbar" aria-label="Analiz ilerlemesi"><span /></div>
                      <ol className="analyze-steps">
                        {ANALYZE_STEPS.map((s, i) => (
                          <li key={s.key} className={i < idx ? "done" : i === idx ? "active" : ""}>
                            {i < idx ? "✓ " : i === idx ? "▸ " : "· "}{s.label}
                          </li>
                        ))}
                      </ol>
                    </div>
                  );
                })()}
                {analyzeWarning && <div className="preview-warn">{analyzeWarning}</div>}
                {analyzeSummary && (
                  <div className="youtube-detected">
                    <span className="muted small mono">Dinleme özeti:</span>{" "}
                    <strong>{analyzeSummary.playing}</strong>
                    <span className="muted small">
                      {" "}· gain: {analyzeSummary.gain_character} · {analyzeSummary.effects?.delay ? "delay var" : "delay yok"} · reverb: {analyzeSummary.effects?.reverb} · güven %{Math.round((analyzeSummary.confidence || 0) * 100)}
                    </span>
                    {analyzeSummary.summary && <div className="muted small">{analyzeSummary.summary}</div>}
                  </div>
                )}
                <section className="panel tm-panel" aria-label="Tone Match">
                  <div className="tm-head">
                    <h3>Tone Match</h3>
                    <p className="tm-sub">Gitarını seç, şarkıyı söyle — kayıt kurulumu senin gitarına göre MG-101'e çevrilsin.</p>
                  </div>
                  {tmSongs.length > 0 && (
                    <div className="tm-chips">
                      <span className="tm-chips-label">Popüler</span>
                      {tmSongs.slice(0, 6).map((s) => (
                        <button
                          key={s.song + "-" + s.artist}
                          type="button"
                          className="chip"
                          onClick={() => {
                            setTmSong(s.song);
                            setTmArtist(s.artist);
                            setTmPart(s.part || "rhythm");
                            setTmToneType(s.tone_type || "auto");
                          }}
                        >
                          {s.song}
                        </button>
                      ))}
                    </div>
                  )}
                  <div className="tm-grid">
                    <label className="tm-field tm-span-4">
                      <span className="field-label">Gitar modeli</span>
                      <input
                        className="input"
                        value={tmGear.model}
                        onChange={(e) => setTmGear({ ...tmGear, model: e.target.value })}
                        placeholder="örn. Squier Starcaster"
                        aria-label="Gitar modeli"
                      />
                    </label>
                    <label className="tm-field tm-span-2">
                      <span className="field-label">Tip</span>
                      <select
                        className="input select"
                        value={tmGear.type}
                        onChange={(e) => setTmGear({ ...tmGear, type: e.target.value })}
                        aria-label="Gitar tipi"
                      >
                        <option value="generic">Genel / bilmiyorum</option>
                        <option value="HH">Çift humbucker (HH)</option>
                        <option value="SSS">3 single (SSS)</option>
                        <option value="HSS">HSS</option>
                        <option value="SS">2 single (SS)</option>
                      </select>
                    </label>
                    <label className="tm-field tm-span-2">
                      <span className="field-label">Pickup</span>
                      <select
                        className="input select"
                        value={tmGear.pickups}
                        onChange={(e) => setTmGear({ ...tmGear, pickups: e.target.value })}
                        aria-label="Pickup tipi"
                      >
                        <option value="">—</option>
                        <option value="humbucker">Humbucker</option>
                        <option value="single">Single-coil</option>
                        <option value="mixed">Karışık</option>
                      </select>
                    </label>
                    <label className="tm-field tm-span-2">
                      <span className="field-label">Pozisyon</span>
                      <select
                        className="input select"
                        value={tmGear.position}
                        onChange={(e) => setTmGear({ ...tmGear, position: e.target.value })}
                        aria-label="Pickup pozisyonu"
                      >
                        <option value="bridge">Köprü</option>
                        <option value="neck">Boyun</option>
                        <option value="middle">Orta</option>
                        <option value="both">Birlikte</option>
                      </select>
                    </label>
                    <label className="tm-field tm-span-2">
                      <span className="field-label">İşlemci</span>
                      <select className="input select" value="NUX MG-101" aria-label="İşlemci">
                        <option value="NUX MG-101">NUX MG-101</option>
                      </select>
                    </label>
                    <label className="tm-field tm-span-5">
                      <span className="field-label">Şarkı</span>
                      <input
                        className="input"
                        value={tmSong}
                        onChange={(e) => setTmSong(e.target.value)}
                        placeholder="Şarkı adı"
                        aria-label="Şarkı adı"
                      />
                    </label>
                    <label className="tm-field tm-span-4">
                      <span className="field-label">Sanatçı</span>
                      <input
                        className="input"
                        value={tmArtist}
                        onChange={(e) => setTmArtist(e.target.value)}
                        placeholder="Sanatçı"
                        aria-label="Sanatçı"
                      />
                    </label>
                    <label className="tm-field tm-span-3">
                      <span className="field-label">Parça</span>
                      <select
                        className="input select"
                        value={tmPart}
                        onChange={(e) => setTmPart(e.target.value)}
                        aria-label="Parça tipi"
                      >
                        <option value="rhythm">Ritim / Riff</option>
                        <option value="lead">Lead / Solo</option>
                      </select>
                    </label>
                    <label className="tm-field tm-span-3">
                      <span className="field-label">Ton tipi</span>
                      <select
                        className="input select"
                        value={tmToneType}
                        onChange={(e) => setTmToneType(e.target.value)}
                        aria-label="Ton tipi"
                      >
                        <option value="auto">Otomatik</option>
                        <option value="clean">Clean</option>
                        <option value="distorted">Distorted</option>
                      </select>
                    </label>
                    <div className="tm-actions">
                      <button
                        className="btn primary tm-run"
                        onClick={handleToneMatch}
                        disabled={tmBusy || !tmSong.trim()}
                      >
                        {tmBusy ? "Araştırılıyor…" : "Araştır ve Uyarla"}
                      </button>
                    </div>
                  </div>
                  {tmResult && (
                    <div className="tm-results">
                      <div className="tm-card">
                        <h4>Orijinal Ton</h4>
                        {tmResult.original ? (
                          <>
                            <div className="tm-row"><span className="tm-k">Gitar</span><span>{tmResult.original.guitar}</span></div>
                            <div className="tm-row"><span className="tm-k">Amfi</span><span>{tmResult.original.amp}</span></div>
                            <div className="tm-row"><span className="tm-k">Zincir</span><span>{tmResult.original.chain}</span></div>
                            {tmResult.original.notes && <p className="tm-notes">{tmResult.original.notes}</p>}
                            {(tmResult.original.sources || []).map((s, i) => (
                              <div key={i}>
                                <a href={s.url} target="_blank" rel="noreferrer">{s.title}</a>
                              </div>
                            ))}
                          </>
                        ) : (
                          <p className="tm-notes">Kütüphane dışı şarkı — belgeli kaynak yok, LLM eşlemesi.</p>
                        )}
                      </div>
                      <div className="tm-card">
                        <h4>Senin Uyarlaman (MG-101)</h4>
                        <div className="mono tm-tone-name">{tmResult.tone?.name || "—"}</div>
                        <div className="tm-row"><span className="tm-k">Amfi</span><span>{tmResult.tone?.blocks?.amp?.model || "—"}</span></div>
                        <div className="tm-row"><span className="tm-k">Kabin</span><span>{tmResult.tone?.blocks?.cab?.model || "—"}</span></div>
                        {(tmResult.adaptation_notes || []).map((n, i) => (
                          <div key={i} className="tm-notes">• {n}</div>
                        ))}
                        <div className="tm-notes">Kaynak: {tmResult.source}</div>
                        <button className="btn primary tm-apply" onClick={tmApplyToEditor}>
                          Editörde Aç
                        </button>
                      </div>
                    </div>
                  )}
                </section>
                {peaksData && waveJobId && (
                  <div className="wave-wrap">
                    <div className="wave-tools">
                      <button
                        className="chip wave-zoom-btn"
                        type="button"
                        aria-label="Yakınlaştır"
                        onClick={() => setWaveView(zoomAt(viewStart, viewEnd, (viewStart + viewEnd) / 2, 2, waveDur))}
                      >
                        +
                      </button>
                      <button
                        className="chip wave-zoom-btn"
                        type="button"
                        aria-label="Uzaklaştır"
                        onClick={() => setWaveView(zoomAt(viewStart, viewEnd, (viewStart + viewEnd) / 2, 0.5, waveDur))}
                      >
                        −
                      </button>
                      <button
                        className="chip"
                        type="button"
                        onClick={() => setWaveView(null)}
                        disabled={!waveView}
                      >
                        Tümü
                      </button>
                      {waveView && (
                        <input
                          className="wave-pan"
                          type="range"
                          min={0}
                          max={Math.max(0, waveDur - (viewEnd - viewStart))}
                          step={0.1}
                          value={viewStart}
                          aria-label="Dalga formu kaydır"
                          onChange={(e) => setWaveView(panView(viewStart, viewEnd, Number(e.target.value) - viewStart, waveDur))}
                        />
                      )}
                      <span className="muted small">tekerlek: yakınlaştır · çift tık: seçime zoom · Shift+sürükle: kaydır</span>
                    </div>
                    <canvas
                      ref={waveCanvasRef}
                      className="wave-canvas"
                      width={900}
                      height={110}
                      tabIndex={0}
                      aria-label="Ses dalga formu; sürükleyerek aralık seçin"
                      onPointerDown={(e) => {
                        waveCanvasRef.current.setPointerCapture?.(e.pointerId);
                        if (e.shiftKey) {
                          dragRef.current = { pan: true, x0: e.clientX, vs: viewStart, ve: viewEnd };
                          return;
                        }
                        const t = waveTimeFromEvent(e);
                        dragRef.current = t;
                        setSelection(clampSelection(t, t, peaksData.duration_sec));
                      }}
                      onPointerMove={(e) => {
                        if (dragRef.current === null) return;
                        if (typeof dragRef.current === "object") {
                          const rect = waveCanvasRef.current.getBoundingClientRect();
                          const dx = e.clientX - dragRef.current.x0;
                          const delta = -(dx / rect.width) * (dragRef.current.ve - dragRef.current.vs);
                          setWaveView(panView(dragRef.current.vs, dragRef.current.ve, delta, waveDur));
                          return;
                        }
                        setSelection(clampSelection(dragRef.current, waveTimeFromEvent(e), peaksData.duration_sec));
                      }}
                      onPointerUp={() => { dragRef.current = null; }}
                      onDoubleClick={() => {
                        if (selection.end > selection.start) {
                          setWaveView(zoomAt(selection.start, selection.end, (selection.start + selection.end) / 2, 1, waveDur));
                        }
                      }}
                      onKeyDown={(e) => {
                        const mid = (viewStart + viewEnd) / 2;
                        if (e.key === "+") setWaveView(zoomAt(viewStart, viewEnd, mid, 1.6, waveDur));
                        else if (e.key === "-") setWaveView(zoomAt(viewStart, viewEnd, mid, 1 / 1.6, waveDur));
                        else if (e.key === "0") setWaveView(null);
                        else if (e.key === "ArrowLeft" && waveView) { e.preventDefault(); setWaveView(panView(viewStart, viewEnd, -2, waveDur)); }
                        else if (e.key === "ArrowRight" && waveView) { e.preventDefault(); setWaveView(panView(viewStart, viewEnd, 2, waveDur)); }
                      }}
                    />
                    <div className="wave-controls">
                      <span className="mono small muted">
                        {formatTime(selection.start)} – {formatTime(selection.end)} ({(selection.end - selection.start).toFixed(1)} sn)
                      </span>
                      <button className="chip" type="button" onClick={togglePlaySelection}>
                        {playingSel ? "Durdur" : "Seçimi dinle"}
                      </button>
                      <button
                        className={`chip ${roleSel === "lead" ? "active" : ""}`}
                        type="button"
                        aria-pressed={roleSel === "lead"}
                        onClick={() => setRoleSel("lead")}
                      >
                        Lead
                      </button>
                      <button
                        className={`chip ${roleSel === "rhythm" ? "active" : ""}`}
                        type="button"
                        aria-pressed={roleSel === "rhythm"}
                        onClick={() => setRoleSel("rhythm")}
                      >
                        Ritim
                      </button>
                      <button
                        className="btn small primary"
                        type="button"
                        onClick={handleSectionAnalyze}
                        disabled={analyzeBusy}
                      >
                        Bu aralıktan ton çıkar
                      </button>
                    </div>
                    <audio
                      ref={audioRef}
                      src={`/api/jobs/${waveJobId}/audio`}
                      preload="metadata"
                      hidden
                      onTimeUpdate={() => {
                        const a = audioRef.current;
                        if (a && playingSel && a.currentTime >= selection.end) {
                          a.pause();
                          setPlayingSel(false);
                        }
                      }}
                    />
                  </div>
                )}
                {youtubeInfo && (
                  <div className="youtube-detected">
                    <span className="muted small mono">YouTube:</span>{" "}
                    <strong>{youtubeInfo.title}</strong>
                    <span className="muted small"> · {youtubeInfo.author}</span>
                  </div>
                )}
                <div className="chips">
                  {EXAMPLE_CHIPS.map((c) => (
                    <button key={c} className="chip" onClick={() => { setPrompt(c); }} type="button">{c}</button>
                  ))}
                </div>
              </section>

              <section className="editor-section">
                <div className="section-head">
                  <h2 className="view-title mono">TON</h2>
                  <div className="section-head-right">
                    <div className="name-bpm">
                      <label className="field inline">
                        <span>İsim</span>
                        <input className="input mono tone-name" maxLength={16} value={tone.name || ""} onChange={(e) => updateTone({ name: e.target.value.toUpperCase().slice(0, 16) })} />
                      </label>
                      <label className="field inline">
                        <span>BPM</span>
                        <input className="input mono bpm" type="number" min={40} max={300} value={tone.bpm ?? 120} onChange={(e) => updateTone({ bpm: clampInt(e.target.value, 40, 300, 120) })} />
                      </label>
                    </div>
                  </div>
                </div>

                {generationId === 0 && !selectedToneId && (
                  <p className="muted small mt">Örnek ayarlar görünüyor — ton üretince burası senin tonun olur.</p>
                )}

                <SignalRail
                  order={UI_ORDER}
                  labels={BLOCK_LABELS}
                  defs={blockMap}
                  blocks={tone.blocks || {}}
                  selected={selectedBlock}
                  onSelect={setSelectedBlock}
                />

                <BlockPanel
                  id={selectedBlock}
                  label={BLOCK_LABELS[selectedBlock] || selectedBlock.toUpperCase()}
                  def={blockMap[selectedBlock]}
                  block={tone.blocks?.[selectedBlock] || {}}
                  onToggle={(on) => updateBlock(selectedBlock, { on })}
                  onModel={(model) => updateBlock(selectedBlock, { model })}
                  onKnob={(name, val) => updateKnob(selectedBlock, name, val)}
                />

                <div className="refine-row">
                  <span className="muted small">Rötuş:</span>
                  {REFINE_CHIPS.map((c) => (
                    <button key={c} className="chip chip-refine" type="button" onClick={() => handleGenerate(c)} disabled={genLoading}>{c}</button>
                  ))}
                </div>

                <div className="editor-footer">
                  <div className="editor-footer-left">
                    <button className="btn primary" onClick={handleRender} disabled={rendering}>
                      {rendering ? <><span className="spinner" /> Hazırlanıyor...</> : "Tonu İndir"}
                    </button>
                    <button className="btn secondary" onClick={() => setPreviewOpen((v) => !v)} type="button">
                      {previewOpen ? "Önizlemeyi Gizle" : "Sesi Önizle"}
                    </button>
                    <button className="btn secondary" onClick={handleSave} disabled={saving}>
                      {saving ? "Kaydediliyor..." : "Kütüphaneye Kaydet"}
                    </button>
                    <button className="btn ghost" onClick={handleReset} type="button">Sıfırla</button>
                    <button className="btn ghost" onClick={handleUndo} type="button" disabled={!undoStack.length} title="Üretme/analiz/sıfırlama/açma öncesi tona dön">
                      Geri Al{undoStack.length ? ` (${undoStack.length})` : ""}
                    </button>
                    <button className="btn ghost" onClick={exportJson} type="button" title="Mevcut tonu JSON olarak indir">
                      JSON İndir
                    </button>
                    <button className="btn ghost" onClick={swapAB} type="button" title={toneB ? `B slotu: ${toneB.name} — tıklayınca A/B değişir` : "Mevcut tonu B slotuna saklar; sonra A/B değiştirip karşılaştırabilirsin"}>
                      {toneB ? `A/B Değiştir (B: ${toneB.name})` : "B'ye Sakla"}
                    </button>
                    {toneB && (
                      <button className="btn ghost" onClick={() => { setToneB(null); toast("B slotu temizlendi", "info"); }} type="button" title="B slotunu temizle">
                        B'yi Temizle
                      </button>
                    )}
                  </div>
                  <div className="editor-footer-right mono small muted">
                    {lastBytes ? `Son dosya: ${lastBytes} byte` : "Çıktı: 8402 byte .mg101patch"}
                  </div>
                </div>

                {previewOpen && (
                  <Suspense fallback={<div className="preview-loading">Ses motoru yükleniyor…</div>}>
                    <TonePreview
                      key={`${generationId}:${selectedToneId || ""}`}
                      tone={tone}
                      catalog={catalog}
                      promptHint={lastPrompt}
                      selectionKey={`${generationId}:${selectedToneId || ""}`}
                      onClose={() => setPreviewOpen(false)}
                    />
                  </Suspense>
                )}
              </section>
            </div>
          )}

          {view === "kutuphane" && (
            <div className="view">
              <div className="section-head">
                <h2 className="view-title mono">KÜTÜPHANE</h2>
                <button className="btn secondary" onClick={refreshTones}>Yenile</button>
              </div>
              <div className="youtube-row">
                <button
                  type="button"
                  className="chip"
                  style={libFilter === "all" ? { fontWeight: 700 } : undefined}
                  onClick={() => setLibFilter("all")}
                >
                  Tümü
                </button>
                <button
                  type="button"
                  className="chip"
                  style={libFilter === "spotify" ? { fontWeight: 700 } : undefined}
                  onClick={() => setLibFilter("spotify")}
                >
                  Öneriler (Spotify)
                </button>
                {libFilter === "spotify" && visibleTones.length === 0 && (
                  <span className="muted small">Öneri tonu yok.</span>
                )}
              </div>
              <div className="lib-toolbar">
                <span className="lib-search-wrap">
                  <span className="lib-search-icon" aria-hidden="true">⌕</span>
                  <input
                    className="input lib-search"
                    type="search"
                    value={libQuery}
                    onChange={(e) => setLibQuery(e.target.value)}
                    placeholder="Ton veya amfi ara…"
                    aria-label="Kütüphanede ara"
                  />
                </span>
                <select className="input lib-sort" value={libSort} onChange={(e) => setLibSort(e.target.value)} aria-label="Sıralama">
                  <option value="new">En yeni</option>
                  <option value="old">En eski</option>
                  <option value="name">İsim (A–Z)</option>
                </select>
                <label className="lib-fav">
                  <input type="checkbox" checked={libFavOnly} onChange={(e) => setLibFavOnly(e.target.checked)} />
                  <span>Yalnız favoriler</span>
                </label>
                <span className="muted small mono">{filteredTones.length}/{tones.length} ton</span>
              </div>
              {filteredTones.length === 0 ? (
                <div className="empty">
                  <div className="empty-title">{tones.length === 0 ? "Henüz kayıtlı ton yok" : "Sonuç yok"}</div>
                  <p className="muted">{tones.length === 0 ? "Üret sekmesinde bir ton oluşturup \"Kütüphaneye Kaydet\"e bas." : "Arama veya filtreyi değiştirip tekrar dene."}</p>
                </div>
              ) : (
                <div className="tone-grid">
                  {filteredTones.map((t) => (
                    <article key={t.id} className={`tone-card ${selectedToneId === t.id ? "selected" : ""}`}>
                      <div className="tone-card-top">
                        <div className="tone-card-name">
                          <button
                            type="button"
                            className={`star-btn ${t.favorite ? "on" : ""}`}
                            onClick={() => toggleToneFlag(t, { favorite: !t.favorite })}
                            disabled={busyToneId === t.id}
                            aria-pressed={!!t.favorite}
                            aria-label={t.favorite ? "Favoriden kaldır" : "Favorilere ekle"}
                            title={t.favorite ? "Favori (kaldırmak için tıkla)" : "Favorilere ekle"}
                          >
                            {t.favorite ? "★" : "☆"}
                          </button>
                          <span className="mono">{t.name || "İsimsiz"}</span>
                        </div>
                        <span className="badge-row">
                          {t.auditioned && <span className="badge badge-ok" title="7C slotunda denendi">7C ✓</span>}
                          <span className="badge">{t.amp || "AMP"}</span>
                        </span>
                      </div>
                      <div className="tone-card-meta muted small">
                        <span>{fmtDate(t.updated_at || t.created_at)}</span>
                        <span className="mono">{t.id?.slice?.(0, 8) || ""}</span>
                      </div>
                      {(t._meta?.source || t.tone?._meta?.source) && (
                        <div className="tone-card-meta muted small">{t._meta?.source || t.tone._meta.source}</div>
                      )}
                      <div className="tone-card-actions">
                        <button className="btn small" onClick={() => openTone(t)} disabled={busyToneId === t.id}>Aç</button>
                        <button className="btn small secondary" onClick={() => downloadToneItem(t)} disabled={busyToneId === t.id}>İndir</button>
                        <button className="btn small secondary" onClick={() => duplicateToneItem(t)} disabled={busyToneId === t.id}>Çoğalt</button>
                        <button
                          className={`btn small ${t.auditioned ? "primary" : "secondary"}`}
                          onClick={() => toggleToneFlag(t, { auditioned: !t.auditioned })}
                          disabled={busyToneId === t.id}
                          aria-pressed={!!t.auditioned}
                          title="QuickTone'da 7C'ye import edip cihazda dinlediğini işaretle"
                        >
                          {t.auditioned ? "7C ✓" : "7C'de denedim"}
                        </button>
                        <button className="btn small danger" onClick={() => deleteToneItem(t)} disabled={busyToneId === t.id}>Sil</button>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </div>
          )}

          {view === "ayarlar" && (
            <div className="view">
              <div className="section-head">
                <h2 className="view-title mono">AYARLAR</h2>
                <span className="settings-pill">
                  <span className={`dot ${health?.llm ? "green" : "gray"}`} aria-hidden="true" />
                  {health?.llm ? "LLM hazır" : "Manuel mod"}
                </span>
              </div>
              <p className="muted small" style={{ marginTop: 0 }}>Değişiklikler otomatik kaydedilir.</p>

              <div className="settings-grid">
                <section className="panel">
                  <h3>Render modu</h3>
                  <p className="muted small">Fabrika kabinleri doğrudan modelden duyulur. Template modu kendi şablonundaki IR’ı kullanır.</p>
                  <div className="radio-group">
                    <label className={`radio-card ${ (settings?.render_mode || "factory") === "factory" ? "active" : ""}`}>
                      <input type="radio" name="render_mode" value="factory" checked={(settings?.render_mode || "factory") === "factory"} onChange={() => saveSettings({ render_mode: "factory" })} />
                      <span className="radio-dot" aria-hidden="true" />
                      <span className="radio-title">Fabrika kabinleri</span>
                      <span className="muted small">Template yok, IR temizlenir.</span>
                    </label>
                    <label className={`radio-card ${settings?.render_mode === "template" ? "active" : ""}`}>
                      <input type="radio" name="render_mode" value="template" checked={settings?.render_mode === "template"} onChange={() => saveSettings({ render_mode: "template" })} />
                      <span className="radio-dot" aria-hidden="true" />
                      <span className="radio-title">Template (IR)</span>
                      <span className="muted small">/data/template.mg101patch içindeki IR kullanılır.</span>
                    </label>
                  </div>
                </section>

                <section className="panel">
                  <h3>Şablon yükle</h3>
                  <p className="muted small">QuickTone’dan dışa aktardığın 8402 baytlık .mg101patch dosyasını yükle.</p>
                  <div className="template-box">
                    <div className="template-meta">
                      <span className={`dot ${settings?.template?.present || health?.template ? "green" : "gray"}`} aria-hidden="true" />
                      <div>
                        <div className="template-name">{settings?.template?.name || (settings?.template?.present || health?.template ? "template.mg101patch" : "Şablon yok")}</div>
                        <div className="muted small mono">{settings?.template?.size ? `${settings.template.size} byte` : "—"}</div>
                      </div>
                    </div>
                    <div className="template-actions">
                      <input ref={fileRef} type="file" accept=".mg101patch,application/octet-stream" className="file-input" onChange={(e) => uploadTemplate(e.target.files?.[0])} />
                      {(settings?.template?.present || health?.template) && <button className="btn small danger" onClick={deleteTemplate}>Sil</button>}
                    </div>
                  </div>
                </section>

                <section className="panel">
                  <h3>LLM modeli</h3>
                  <p className="muted small">Üretim için kullanılacak OpenCode Go modeli.</p>
                  <select className="input" value={settings?.llm_model || "beam-contributor"} onChange={(e) => saveSettings({ llm_model: e.target.value })}>
                    <option value="beam-contributor">beam-contributor</option>
                    <option value="iceman-contributor-free">iceman-contributor-free</option>
                  </select>
                  <div className="status-lines">
                    <div className="status-line"><span className="muted">Durum</span><span className={health?.llm ? "ok-text" : "muted"}>{health?.llm ? "LLM hazır" : "Manuel mod"}</span></div>
                    <div className="status-line"><span className="muted">Model</span><span className="mono">{health?.model || settings?.llm_model || "—"}</span></div>
                    <div className="status-line"><span className="muted">Şablon</span><span>{(settings?.template?.present || health?.template) ? "Var" : "Yok"}</span></div>
                  </div>
                </section>

                <section className="panel">
                  <h3>Varsayılan BPM</h3>
                  <p className="muted small">Yeni tonlar için başlangıç temposu.</p>
                  <input className="input mono bpm" type="number" min={40} max={300} value={settings?.default_bpm ?? 120}
                    onChange={(e) => setSettings((s) => ({ ...(s || {}), default_bpm: clampInt(e.target.value, 40, 300, 120) }))}
                    onBlur={(e) => saveSettings({ default_bpm: clampInt(e.target.value, 40, 300, 120) })} />
                  <p className="muted small mt">Değer alanından çıkınca kaydedilir.</p>
                </section>
              </div>
            </div>
          )}

          {view === "yardim" && (
            <div className="view">
              <div className="section-head">
                <h2 className="view-title mono">YARDIM</h2>
              </div>
              <div className="help-grid">
                <section className="panel">
                  <h3>QuickTone içe aktarma</h3>
                  <ol className="help-list">
                    <li>Bu uygulamada tonu üret ve <strong>Tonu İndir</strong> ile <span className="mono">.mg101patch</span> dosyasını al.</li>
                    <li>Windows’ta QuickTone’u aç ve MG-101’i USB ile bağla.</li>
                    <li>QuickTone’da <strong>Import → 7C</strong> seçip dosyayı içe aktar.</li>
                    <li>İşlem bitince cihazdaki 7C slotunu çal.</li>
                  </ol>
                </section>
                <section className="panel">
                  <h3>Önemli notlar</h3>
                  <ul className="help-list">
                    <li><strong>Sunucu cihaza doğrudan yazamaz.</strong> İndirme + QuickTone import gereklidir.</li>
                    <li><strong>YouTube linki:</strong> video başlığı/kanalı üzerinden tahmin; ses analizi değil. Başlık yanıltıcıysa şarkı adını yaz.</li>
                    <li>Dosya formatı sabittir: <span className="mono">8402 byte</span> <span className="mono">.mg101patch</span>.</li>
                    <li>IR notu: Fabrika kabinleri modunda IR temizlenir; kendi IR’ını kullanmak için Template (IR) modunu seç ve şablon yükle.</li>
                    <li>Ücretsiz model notu: LLM kullanıldığında prompt/ton verisi seçilen modele gider; hassas bilgi yazma. LLM yoksa manuel mod ve hazır tarifler çalışır.</li>
                  </ul>
                </section>
                <section className="panel">
                  <h3>Hızlı ipuçları</h3>
                  <ul className="help-list">
                    <li>Prompt’ta tarz + dönem + gitar + kullanım (ritim/lead/clean) yaz.</li>
                    <li>“Daha parlak / Daha az gain / Daha tok / Daha geniş” rötuşları mevcut tonu baz alır.</li>
                    <li>Bypass kartlar soluk görünür; amber kenar aktif kartı belirtir.</li>
                    <li><span className="mono">Ctrl+S</span> kütüphaneye kaydet, <span className="mono">Ctrl+Enter</span> patch indir, <span className="mono">Ctrl+Z</span> (yazı alanında değilken) son değişikliği geri alır.</li>
                    <li><strong>A/B karşılaştırma:</strong> "B'ye Sakla" mevcut tonu saklar; "A/B Değiştir" iki tonu aynı editörde tek tıkla değiştirir (önizleme de değişir). Her değiştirme Geri Al'a da işlenir.</li>
                  </ul>
                </section>
              </div>
            </div>
          )}
        </main>
      </div>

      <div className="toast-wrap" aria-live="polite" aria-atomic="true">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.kind}`}>{t.message}</div>
        ))}
      </div>
    </div>
  );
}

function NavBtn({ id, label, view, setView, Icon }) {
  const active = view === id;
  return (
    <button className={`nav-btn ${active ? "active" : ""}`} onClick={() => setView(id)} aria-current={active ? "page" : undefined}>
      {Icon ? <Icon size={15} /> : null}
      <span className="nav-label">{label}</span>
    </button>
  );
}
