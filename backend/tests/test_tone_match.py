"""Tone-match: kütüphane isabeti, uyarlama, miss ve fallback yolları."""
import asyncio
import json

import renderer
import tone_match


GENERIC = {
    "guitar": {"model": "", "type": "generic", "pickups": "", "position": "bridge"},
    "processor": "NUX MG-101",
}

SPECIAL = {
    "guitar": {"model": "Fender Player Strat", "type": "SSS", "pickups": "single", "position": "neck"},
    "processor": "NUX MG-101",
}


def test_library_loads_twelve_with_sources():
    lib = tone_match.load_library()
    assert len(lib) == 12
    for entry in lib:
        assert entry["original"]["sources"], entry["song"]
        assert len(entry["tone_name"]) <= 16 and entry["tone_name"].isascii()


def test_all_library_specs_render_8402():
    for entry in tone_match.load_library():
        spec = tone_match.build_spec(entry)
        assert len(renderer.validate_tone(spec)) == 8402, entry["song"]


def test_library_generic_profile_no_llm(monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("genel profilde LLM çağrılmamalı")

    monkeypatch.setattr(tone_match.llm, "generate", boom)
    res = asyncio.run(tone_match.match_tone({
        "song": "Master of Puppets", "artist": "Metallica",
        "part": "rhythm", "tone_type": "auto", "gear": GENERIC,
    }))
    assert res["source"] == "library"
    assert res["original"]["amp"]
    assert len(renderer.validate_tone(res["tone"])) == 8402


def test_library_special_profile_adapts_with_base_tone(monkeypatch):
    seen = {}

    async def fake_generate(prompt, base_tone=None, model=None, youtube=None):
        seen["prompt"] = prompt
        seen["base_tone"] = base_tone
        return base_tone

    monkeypatch.setattr(tone_match.llm, "generate", fake_generate)
    res = asyncio.run(tone_match.match_tone({
        "song": "Master of Puppets", "artist": "Metallica",
        "part": "rhythm", "tone_type": "distorted", "gear": SPECIAL,
    }))
    assert res["source"] == "library+llm"
    assert seen["base_tone"] is not None
    assert "single" in seen["prompt"] and "neck" in seen["prompt"]
    assert res["adaptation_notes"]


def test_miss_uses_llm_then_recipe_fallback(monkeypatch):
    calls = {"n": 0}

    async def flaky(*a, **k):
        calls["n"] += 1
        raise RuntimeError("llm down")

    monkeypatch.setattr(tone_match.llm, "generate", flaky)
    res = asyncio.run(tone_match.match_tone({
        "song": "Bilinmeyen Şarkı", "artist": "Kimse",
        "part": "lead", "tone_type": "auto", "gear": GENERIC,
    }))
    assert res["source"] == "recipe"
    assert res["warning"]
    assert len(renderer.validate_tone(res["tone"])) == 8402
