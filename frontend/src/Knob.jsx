import React from "react";

export default function Knob({ label, value, min = 0, max = 100, onChange, disabled = false, defaultValue }) {
  const [editing, setEditing] = React.useState(null);

  function commitEdit() {
    if (editing === null) return;
    const n = Math.round(Number(editing));
    setEditing(null);
    if (Number.isFinite(n)) onChange(clamp(n, safeMin, safeMax));
  }

  function resetDefault() {
    if (!disabled && defaultValue !== undefined) onChange(defaultValue);
  }
  const safeMin = Number.isFinite(min) ? min : 0;
  const safeMax = Number.isFinite(max) ? max : 100;
  const v = clamp(Number(value ?? safeMin), safeMin, safeMax);
  const ratio = safeMax === safeMin ? 0 : (v - safeMin) / (safeMax - safeMin);
  const angle = -135 + ratio * 270;
  const size = 56;
  const cx = size / 2;
  const cy = size / 2;
  const r = 19;
  const pointerLen = 12;
  const rad = ((angle - 90) * Math.PI) / 180;
  const x2 = cx + Math.cos(rad) * pointerLen;
  const y2 = cy + Math.sin(rad) * pointerLen;

  // arc background
  const arc = describeArc(cx, cy, r, -135, 135);
  const arcVal = describeArc(cx, cy, r, -135, angle);

  return (
    <label className={`knob ${disabled ? "knob-disabled" : ""}`} title="Çift tık: varsayılan değere dön">
      <div className="knob-dial" onDoubleClick={resetDefault}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
          <path d={arc} fill="none" stroke="var(--line)" strokeWidth="2" strokeLinecap="round" />
          <path d={arcVal} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" />
          <circle cx={cx} cy={cy} r="13" fill="#0E0E10" stroke="var(--line)" strokeWidth="1" />
          <line x1={cx} y1={cy} x2={x2} y2={y2} stroke="var(--text)" strokeWidth="1.5" strokeLinecap="round" />
          <circle cx={cx} cy={cy} r="2" fill="var(--text)" />
        </svg>
        <input
          className="knob-input"
          type="range"
          min={safeMin}
          max={safeMax}
          step="1"
          value={v}
          disabled={disabled}
          onChange={(e) => onChange(Number(e.target.value))}
          aria-label={label}
        />
      </div>
      <input
        className="knob-value knob-value-input mono"
        type="text"
        inputMode="numeric"
        pattern="[0-9]*"
        value={editing !== null ? editing : String(v)}
        disabled={disabled}
        aria-label={`${label} değeri`}
        title="Değer yazmak için tıkla, Enter ile onayla"
        onFocus={(e) => { setEditing(String(v)); e.target.select(); }}
        onChange={(e) => setEditing(e.target.value.replace(/[^0-9-]/g, ""))}
        onBlur={commitEdit}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
          if (e.key === "Escape") setEditing(null);
        }}
        onDoubleClick={(e) => e.stopPropagation()}
      />
      <span className="knob-label" title={label}>{label}</span>
    </label>
  );
}

function clamp(n, min, max) {
  return Math.min(max, Math.max(min, n));
}

function polarToCartesian(cx, cy, r, angleDeg) {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  return { x: cx + Math.cos(rad) * r, y: cy + Math.sin(rad) * r };
}

function describeArc(cx, cy, r, startAngle, endAngle) {
  const start = polarToCartesian(cx, cy, r, endAngle);
  const end = polarToCartesian(cx, cy, r, startAngle);
  const largeArcFlag = endAngle - startAngle <= 180 ? "0" : "1";
  // Ensure tiny arcs still render
  if (Math.abs(endAngle - startAngle) < 0.001) {
    const mid = polarToCartesian(cx, cy, r, startAngle + 0.1);
    return `M ${start.x} ${start.y} L ${mid.x} ${mid.y}`;
  }
  return `M ${start.x} ${start.y} A ${r} ${r} 0 ${largeArcFlag} 0 ${end.x} ${end.y}`;
}
