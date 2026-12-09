"""Canonical PreviewSpec sözleşmesi."""

import pytest

from test_render_engine import CATALOG, _spec

import preview_spec


def test_preview_spec_contains_version_chain_and_demo_assets():
    result = preview_spec.build_preview_spec(_spec(), CATALOG)

    assert result["version"] == "preview-v1"
    assert result["chain"]["amp"]["inputGainDb"] == pytest.approx(0, abs=0.01)
    assert result["chain"]["gate"]["sens01"] == pytest.approx(0.5)
    assert result["assets"]["amp"]["id"] == "jcm"
    assert result["assets"]["amp"]["name"] == "Marshall JCM800"
    assert result["assets"]["amp"]["url"] == "/preview/models/jcm.nam"
    assert result["assets"]["amp"]["status"] == "approximate"
    assert result["assets"]["amp"]["fallback"] is False
    assert len(result["assets"]["amp"]["sha256"]) == 64
    assert "path" not in result["assets"]["amp"]
    assert result["assets"]["cab"]["id"] == "celestion"
    assert result["assets"]["cab"]["url"] == "/preview/irs/celestion.ir"
    assert result["assets"]["cab"]["status"] == "approximate"


def test_preview_spec_reports_unsupported_mod_and_unknown_amp_fallback():
    tone = _spec(
        amp={"on": True, "model": "UNKNOWN AMP", "knobs": {}},
        mod={"on": True, "model": "HARMONY", "knobs": {}},
    )
    result = preview_spec.build_preview_spec(tone, CATALOG)

    assert result["chain"]["mod"]["supported"] is False
    assert {w["code"] for w in result["warnings"]} >= {"unsupported-mod", "unknown-amp-fallback"}
