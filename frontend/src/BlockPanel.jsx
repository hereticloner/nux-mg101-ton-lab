import React from "react";
import Knob from "./Knob.jsx";

export default function BlockPanel({ id, label, def, block, onToggle, onModel, onKnob }) {
  const models = def?.models || [];
  const currentModelName = block?.model;
  const currentModel =
    models.find((m) => String(m.name) === String(currentModelName) || String(m.id) === String(currentModelName)) ||
    models[0] ||
    null;
  const params = currentModel?.params || [];
  const isOn = id === "sr" ? true : block?.on !== false;
  const bypassed = id !== "sr" && !isOn;

  return (
    <section
      id="block-panel"
      role="tabpanel"
      aria-labelledby={`rail-tab-${id}`}
      className={`block-panel ${bypassed ? "bypassed" : ""}`}
    >
      <div className="panel-head">
        <div className="panel-head-left">
          <h3>{label}</h3>
          {id !== "sr" && (
            <span className={`panel-state mono ${isOn ? "on" : ""}`}>{isOn ? "AÇIK" : "BYPASS"}</span>
          )}
        </div>
        {id !== "sr" ? (
          <button
            type="button"
            className={`toggle ${isOn ? "on" : "off"}`}
            onClick={() => onToggle(!isOn)}
            aria-pressed={isOn}
            aria-label={`${label} aç/kapat`}
            title={isOn ? "Açık" : "Bypass"}
          >
            <span className="toggle-thumb" />
          </button>
        ) : (
          <span className="panel-fixed mono">SEVİYE</span>
        )}
      </div>

      <div className="panel-body">
        <label className="field panel-model">
          <span className="field-label mono">MODEL</span>
          {models.length > 0 ? (
            <>
              <input
                className="input model-input"
                list={`models-${id}`}
                value={currentModel ? currentModel.name : (currentModelName ?? "")}
                onChange={(e) => {
                  const m = models.find((x) => x.name === e.target.value);
                  if (m) onModel(m.name);
                }}
                disabled={bypassed}
                placeholder="Model ara…"
                aria-label={`${label} model`}
              />
              <datalist id={`models-${id}`}>
                {models.map((m) => (
                  <option key={m.id ?? m.name} value={m.name} />
                ))}
              </datalist>
            </>
          ) : (
            <div className="muted small mono">Model yok</div>
          )}
        </label>

        <div className="knob-grid">
          {params.length === 0 && <div className="muted small">Parametre yok</div>}
          {params.map((p) => {
            const fallback = p.values?.[0]?.value ?? p.min ?? 0;
            const val = block?.knobs?.[p.name] ?? fallback;
            if (p.values && p.values.length > 0) {
              return (
                <label key={p.name} className={`param-select ${bypassed ? "is-disabled" : ""}`}>
                  <span className="param-select-label" title={p.label || p.name}>{p.label || p.name}</span>
                  <select
                    className="input select small-select"
                    value={val}
                    disabled={bypassed}
                    onChange={(e) => {
                      const raw = e.target.value;
                      const n = Number(raw);
                      onKnob(p.name, Number.isFinite(n) && String(n) === raw.trim() ? n : raw);
                    }}
                    aria-label={p.label || p.name}
                  >
                    {p.values.map((opt) => (
                      <option key={String(opt.value)} value={opt.value}>{opt.label}</option>
                    ))}
                  </select>
                </label>
              );
            }
            return (
              <Knob
                key={p.name}
                label={p.label || p.name}
                defaultValue={p.values?.length ? p.values[0].value : Math.round(((p.min ?? 0) + (p.max ?? 100)) / 2)}
                value={val}
                min={Number.isFinite(p.min) ? p.min : 0}
                max={Number.isFinite(p.max) ? p.max : 100}
                disabled={bypassed}
                onChange={(v) => onKnob(p.name, v)}
              />
            );
          })}
        </div>
      </div>
    </section>
  );
}
