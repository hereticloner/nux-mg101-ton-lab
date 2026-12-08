import React, { useRef } from "react";

export default function SignalRail({ order, labels, defs, blocks, selected, onSelect }) {
  const refs = useRef({});

  function handleKeyDown(e, index) {
    const targets = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: order.length - 1 };
    const next = targets[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const id = order[(next + order.length) % order.length];
    onSelect(id);
    refs.current[id]?.focus();
  }

  return (
    <div className="signal-rail" role="tablist" aria-label="Sinyal zinciri">
      {order.map((id, index) => {
        const block = blocks?.[id] || {};
        const def = defs?.[id];
        const model = id === "sr" ? "SEVİYE" : (block.model || def?.models?.[0]?.name || "—");
        const on = id === "sr" ? true : block.on !== false;
        return (
          <button
            key={id}
            ref={(el) => { refs.current[id] = el; }}
            id={`rail-tab-${id}`}
            type="button"
            role="tab"
            aria-selected={selected === id}
            aria-controls="block-panel"
            tabIndex={selected === id ? 0 : -1}
            onKeyDown={(e) => handleKeyDown(e, index)}
            className={`rail-item ${selected === id ? "selected" : ""} ${on ? "" : "off"}`}
            onClick={() => onSelect(id)}
          >
            <span className="rail-top">
              <span className="rail-dot" aria-hidden="true" />
              <span className="rail-label">{labels[id] || id.toUpperCase()}</span>
            </span>
            <span className="rail-model mono" title={model}>{model}</span>
          </button>
        );
      })}
    </div>
  );
}
