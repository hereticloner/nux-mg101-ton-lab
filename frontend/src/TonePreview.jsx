import React, { useEffect, useMemo, useRef, useState } from "react";
import { createChain } from "./audioChain.js";
import { get, post } from "./api.js";
import { PREVIEW_INPUTS, selectDi } from "./selectDi.js";
import { previewSelection } from "./previewMap.js";
import { buildPreviewParams, chainStructureKey } from "./previewParams.js";
import {
  applyPreviewVolume,
  previewMode,
  previewSelectionFromSpec,
  previewToneKey,
  previewWarningText,
  shouldApplyPreviewSpec,
} from "./previewSpec.js";

// AudioWorklet (the NAM engine) needs a secure context; plain LAN HTTP is not one.
const HTTPS_URL = "https://<tailnet-host>:8443/";

function levelPercent(analyser, dataRef) {
  if (!analyser || typeof analyser.getByteTimeDomainData !== "function") return 0;
  if (!dataRef.current || dataRef.current.length !== analyser.fftSize) {
    dataRef.current = new Uint8Array(analyser.fftSize);
  }
  const data = dataRef.current;
  analyser.getByteTimeDomainData(data);
  let peak = 0;
  for (let i = 0; i < data.length; i++) {
    const v = Math.abs(data[i] - 128) / 128;
    if (v > peak) peak = v;
  }
  return Math.round(Math.min(1, peak) * 100);
}

function Meter({ label, kind, barRef }) {
  return (
    <div className="meter-row">
      <span className="meter-label">{label}</span>
      <div className="meter-track"><div className={`meter-fill ${kind}`} ref={barRef} /></div>
    </div>
  );
}

export default function TonePreview({ tone, catalog, promptHint, selectionKey, onClose }) {
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState(null);
  const [selectedDi, setSelectedDi] = useState(null);
  const [volume, setVolume] = useState(1);
  const [renderBusy, setRenderBusy] = useState(false);
  const [renderStage, setRenderStage] = useState("");
  const [renderJobId, setRenderJobId] = useState(null);
  const [renderMetrics, setRenderMetrics] = useState(null);
  const [renderError, setRenderError] = useState("");
  const [specState, setSpecState] = useState({ key: null, spec: null, error: "", loading: false });

  const ctxRef = useRef(null);
  const chainRef = useRef(null);
  const analysersRef = useRef(null);
  const tokenRef = useRef(0);
  const renderTokenRef = useRef(0);
  const inBarRef = useRef(null);
  const outBarRef = useRef(null);
  const inDataRef = useRef(null);
  const outDataRef = useRef(null);

  const secure = typeof window !== "undefined" && window.isSecureContext;
  const mode = useMemo(() => previewMode(window.location.search), []);
  const toneKey = useMemo(() => previewToneKey(tone), [tone]);
  const toneKeyRef = useRef(toneKey);
  toneKeyRef.current = toneKey;
  const ampName = tone?.blocks?.amp?.model || "AMP";
  const cabName = tone?.blocks?.cab?.model || "CAB";
  const localSel = useMemo(
    () => previewSelection(tone),
    [tone?.blocks?.amp?.model, tone?.blocks?.cab?.model],
  );
  const activeSpec = mode === "v2" && specState.key === toneKey ? specState.spec : null;
  const sel = mode === "v2" ? previewSelectionFromSpec(activeSpec) : localSel;
  const autoDi = useMemo(
    () => selectDi(tone, { promptHint, catalog }),
    [tone, promptHint, catalog],
  );
  const localParams = useMemo(() => buildPreviewParams(tone, catalog), [tone, catalog]);
  const params = mode === "v2" ? activeSpec?.chain : localParams;
  const liveParams = useMemo(() => applyPreviewVolume(params, volume), [params, volume]);
  const diKey = selectedDi || autoDi.key || "clean";
  const di = PREVIEW_INPUTS.find((i) => i.key === diKey) || PREVIEW_INPUTS[0];
  const autoInput = PREVIEW_INPUTS.find((i) => i.key === autoDi.key);
  const rebuildKey = `${chainStructureKey(tone)}|${diKey}|${mode}`;
  const specLoading = mode === "v2" && !activeSpec && !specState.error;

  // Yeni üretim / kütüphane seçimi: otomatik DI seçimine geri dön.
  useEffect(() => {
    setSelectedDi(null);
    setError(null);
  }, [selectionKey]);

  useEffect(() => {
    if (mode !== "v2") return undefined;
    let cancelled = false;
    const requestKey = toneKey;
    setSpecState((current) => ({ ...current, loading: true, error: "" }));
    const timer = setTimeout(async () => {
      try {
        const spec = await post("/api/preview-spec", { tone });
        if (cancelled || !shouldApplyPreviewSpec(requestKey, toneKeyRef.current)) return;
        setSpecState({ key: requestKey, spec, error: "", loading: false });
      } catch (e) {
        if (cancelled || !shouldApplyPreviewSpec(requestKey, toneKeyRef.current)) return;
        setSpecState({ key: requestKey, spec: null, error: e?.message || "Önizleme spec'i alınamadı.", loading: false });
      }
    }, 75);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [toneKey, mode]);

  // Yapısal değişim: eski zinciri kapat; Task 4 davranışı.
  useEffect(() => {
    tokenRef.current += 1;
    chainRef.current?.dispose();
    chainRef.current = null;
    analysersRef.current = null;
    setStatus("idle");
  }, [rebuildKey]);

  useEffect(() => {
    if (liveParams) chainRef.current?.update(liveParams);
  }, [liveParams]);

  useEffect(() => {
    if (status !== "playing") {
      if (inBarRef.current) inBarRef.current.style.width = "0%";
      if (outBarRef.current) outBarRef.current.style.width = "0%";
      return undefined;
    }
    let raf = 0;
    const tick = () => {
      const { input, output } = analysersRef.current || {};
      const inLevel = levelPercent(input, inDataRef);
      const outLevel = levelPercent(output, outDataRef);
      if (inBarRef.current) inBarRef.current.style.width = `${inLevel}%`;
      if (outBarRef.current) outBarRef.current.style.width = `${outLevel}%`;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [status]);

  useEffect(
    () => () => {
      tokenRef.current += 1;
      renderTokenRef.current += 1;
      chainRef.current?.dispose();
      chainRef.current = null;
      if (ctxRef.current) ctxRef.current.close();
      ctxRef.current = null;
    },
    [],
  );

  async function start() {
    setError(null);
    setStatus("loading");
    const token = ++tokenRef.current;
    try {
      if (!sel || !liveParams) throw new Error("Önizleme parametreleri henüz hazır değil.");
      if (!ctxRef.current) ctxRef.current = new AudioContext();
      await ctxRef.current.resume();
      chainRef.current?.dispose();
      chainRef.current = null;
      const chain = await createChain(ctxRef.current, {
        modelUrl: sel.amp.url,
        irUrl: sel.ir.url,
        inputUrl: di.url,
        params: liveParams,
      });
      if (token !== tokenRef.current) {
        chain.dispose();
        return;
      }
      chainRef.current = chain;
      analysersRef.current = { input: chain.inputAnalyser, output: chain.outputAnalyser };
      chain.play();
      setStatus("playing");
    } catch (e) {
      if (token !== tokenRef.current) return;
      setError(e?.message || "Önizleme başlatılamadı.");
      setStatus("error");
    }
  }

  async function handleRenderServer() {
    const myRun = ++renderTokenRef.current;
    setRenderBusy(true);
    setRenderError("");
    setRenderStage("Kuyrukta");
    setRenderJobId(null);
    setRenderMetrics(null);
    const stageLabels = { queue: "Kuyrukta", prepare: "DI hazırlanıyor", render: "Sunucu render ediyor" };
    try {
      const res = await post("/api/render-audio", { tone, di_key: diKey });
      const jobId = res.job_id;
      let job = null;
      for (let i = 0; i < 240; i++) {
        if (myRun !== renderTokenRef.current) return;
        job = await get(`/api/jobs/${jobId}`);
        if (job.status === "done" || job.status === "error") break;
        setRenderStage(stageLabels[job.stage] || "Render ediliyor");
        await new Promise((r) => setTimeout(r, 2500));
      }
      if (myRun !== renderTokenRef.current) return;
      if (!job || job.status !== "done") throw new Error(job?.error || "Render zaman aşımı");
      setRenderJobId(jobId);
      setRenderMetrics(job.result?.metrics || null);
    } catch (e) {
      if (myRun === renderTokenRef.current) setRenderError(e.message);
    } finally {
      if (myRun === renderTokenRef.current) setRenderBusy(false);
    }
  }

  function togglePlay() {
    if (status === "playing") {
      chainRef.current?.pause();
      setStatus("idle");
      return;
    }
    if (status === "idle" && chainRef.current) {
      if (liveParams) chainRef.current.update(liveParams);
      chainRef.current.play();
      setStatus("playing");
      return;
    }
    start();
  }

  const head = (
    <div className="preview-head">
      <div>
        <p className="eyebrow">YAKLAŞIK ÖNİZLEME</p>
        <h3>Yaklaşık ses zinciri</h3>
      </div>
      <button type="button" className="btn ghost small" onClick={onClose}>Kapat</button>
    </div>
  );

  if (!secure) {
    return (
      <section className="tone-preview">
        {head}
        <p className="preview-warn">
          Tarayıcı ses motoru (AudioWorklet) yalnızca HTTPS'te çalışır. Tailnet adresiyle aç:{" "}
          <a href={HTTPS_URL} target="_blank" rel="noreferrer">{HTTPS_URL}</a>
        </p>
      </section>
    );
  }

  return (
    <section className="tone-preview">
      {head}
      <p className="muted small preview-note">
        {ampName} yaklaşık <strong>{sel?.amp.name || "yükleniyor…"}</strong>, {cabName} yaklaşık{" "}
        <strong>{sel?.ir.name || "yükleniyor…"}</strong>. Bu zincir MG-101'in motoru değil; efektler yaklaşık.
      </p>
      {specState.error && <div className="preview-warn">{specState.error}</div>}
      {activeSpec?.warnings.map((warning, i) => (
        <p className="muted small preview-note" key={`${warning.code}-${i}`}>{previewWarningText(warning)}</p>
      ))}

      <div className="preview-controls preview-files">
        <button type="button" className="btn small primary" onClick={togglePlay} disabled={status === "loading" || specLoading}>
          {specLoading ? "Parametreler yükleniyor…" : status === "loading" ? "Yükleniyor…" : status === "playing" ? "Duraklat" : status === "error" ? "Yeniden Dene" : "Başlat"}
        </button>
        <label className="preview-vol">
          <span>Ana ses %{Math.round(volume * 100)}</span>
          <input
            type="range"
            min="0"
            max="100"
            value={Math.round(volume * 100)}
            onChange={(e) => setVolume(Number(e.target.value) / 100)}
            aria-label="Ana ses seviyesi"
          />
        </label>
      </div>
      <div className="preview-controls">
        <button
          type="button"
          className="btn small secondary"
          onClick={handleRenderServer}
          disabled={renderBusy || status === "loading"}
        >
          {renderBusy ? "Sunucu render ediyor…" : "Sunucuda render et ve dinle"}
        </button>
        {renderBusy && (
          <span className="muted small" role="status" aria-live="polite">
            <span className="spinner" /> {renderStage}…
          </span>
        )}
      </div>
      {renderError && <div className="preview-warn">{renderError}</div>}
      {renderJobId && renderMetrics && (
        <div className="render-result">
          <audio controls src={`/api/renders/${renderJobId}/audio`} />
          <span className="muted small mono">
            RMS {renderMetrics.rms_db} dB · Pik {renderMetrics.peak_db} dB
          </span>
          <a className="chip" href={`/api/renders/${renderJobId}/audio`} download="mg101-render.wav">
            WAV indir
          </a>
        </div>
      )}
      {error && <div className="preview-warn">{error}</div>}

      <div className="preview-di">
        <div className="preview-di-head">
          <span className="muted small">Gitar örneği</span>
          <span className="muted small">
            Seçili: <strong>{di.name}</strong> ·{" "}
            {selectedDi ? "manuel seçim" : `otomatik (${autoDi.reason || "prompt / gain"})`}
          </span>
        </div>
        <div className="preview-di-chips">
          <button
            type="button"
            className={`chip di-chip ${selectedDi ? "" : "active"}`}
            onClick={() => setSelectedDi(null)}
            aria-pressed={!selectedDi}
          >
            Otomatik · {autoInput?.name || autoDi.key || "clean"}
          </button>
          {PREVIEW_INPUTS.map((input) => (
            <button
              key={input.key}
              type="button"
              className={`chip di-chip ${selectedDi === input.key ? "active" : ""}`}
              onClick={() => setSelectedDi(input.key)}
              aria-pressed={selectedDi === input.key}
            >
              {input.name}
            </button>
          ))}
        </div>
      </div>

      <div className="meters" aria-label="Sinyal seviyesi">
        <Meter label="GİRİŞ" kind="in" barRef={inBarRef} />
        <Meter label="ÇIKIŞ" kind="out" barRef={outBarRef} />
      </div>

      {params?.amp.on === false && (
        <p className="muted small preview-note">Amfi kapalı: NAM modeli ve amfi EQ'su devrede değil.</p>
      )}
      {params?.cab.on === false && (
        <p className="muted small preview-note">Kabin kapalı: kabin IR'ı devrede değil.</p>
      )}
      {mode === "v1" && params?.mod && params.mod.supported === false && (
        <p className="muted small preview-note">Bu mod modeli önizlemede desteklenmiyor; sinyal doğrudan geçiyor.</p>
      )}
      <p className="muted small preview-note">
        Çalan örnek: {di.name} · döngü açık. Knob değişiklikleri canlı uygulanır; blok aç/kapa
        ve model değişimlerinde zincir yeniden kurulur. Reverb decay'si duyulmaz; süre seçilen
        reverb tipinin IR'ına sabittir.
      </p>
    </section>
  );
}
