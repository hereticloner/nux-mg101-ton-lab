"""Tonelify tarzı tone-match: belgeli rig kütüphanesi -> MG-101 uyarlaması.

Akış: kütüphane isabeti + genel gitar profili = deterministik spec (LLM yok).
Özel gitar profili = base spec + telafi kurallarıyla LLM uyarlaması.
Kütüphane dışı = yapılandırılmış prompt ile LLM; hata olursa tarif fallback.
"""
from __future__ import annotations

import json
from pathlib import Path

import llm
import recipes
import renderer

LIBRARY_PATH = Path(__file__).resolve().parent / "song_library.json"

SR_BLOCK = {
    "knobs": {
        "patch_min": 0,
        "patch_max": 100,
        "patch_level": 75,
        "patch_level_position": 1,
    }
}

CAB_KNOBS = {"level": 60, "low_cut": 45, "high_cut": 55}


def load_library() -> list[dict]:
    return json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))


def _key(song: str, artist: str) -> str:
    return renderer.norm(song) + ":" + renderer.norm(artist)


def find_entry(song: str, artist: str) -> dict | None:
    wanted = _key(song, artist)
    for entry in load_library():
        if _key(entry["song"], entry["artist"]) == wanted:
            return entry
    return None


def _param_names(block: str, model_ref) -> set:
    mid = renderer.resolve_model(block, model_ref)
    return {p["name"] for p in renderer.model_params(block, mid)}


def _filtered_knobs(block: str, model_ref, given: dict) -> dict:
    params = _param_names(block, model_ref)
    return {k: v for k, v in (given or {}).items() if k in params}


def _amp_knobs(entry: dict) -> dict:
    targets = {k: round(v * 10) for k, v in (entry.get("targets") or {}).items()}
    given = dict(targets)
    if "pres" in targets:
        given["bright"] = targets["pres"]  # bright'lı modellerde pres yerine
    if "treb" in targets:
        given["tone"] = targets["treb"]  # TWEEDY gibi sade paneller için
    given.setdefault("level", 70)
    return _filtered_knobs("amp", entry["amp"], given)


def _opt_block(block: str, spec: dict | None) -> dict:
    if not spec:
        return {"on": False}
    model = spec["model"]
    return {
        "on": True,
        "model": model,
        "knobs": _filtered_knobs(block, model, spec.get("knobs") or {}),
    }


def build_spec(entry: dict) -> dict:
    """Kütüphane kaydı (0-10 hedefler) -> doğrulanabilir MG-101 spec'i."""
    clean = entry.get("tone_type") == "clean"
    rvb_in = entry.get("rvb") or {}
    rvb_model = rvb_in.get("model", "ROOM")
    rvb_knobs = _filtered_knobs(
        "rvb", rvb_model, rvb_in.get("knobs") or {"decay": 25, "tone": 50, "level": 20}
    )
    blocks = {
        "gate": {
            "on": True,
            "model": "NR",
            "knobs": {
                "sens": entry.get("gate_sens", 35 if clean else 55),
                "decay": 30,
            },
        },
        "cmp": (
            {
                "on": True,
                "model": "ROSE COMP",
                "knobs": {"sustain": 30, "level": 55},
            }
            if entry.get("cmp_on")
            else {"on": False}
        ),
        "efx": _opt_block("efx", entry.get("efx")),
        "amp": {"on": True, "model": entry["amp"], "knobs": _amp_knobs(entry)},
        "eq": {"on": False},
        "mod": _opt_block("mod", entry.get("mod")),
        "dly": _opt_block("dly", entry.get("dly")),
        "rvb": {"on": True, "model": rvb_model, "knobs": rvb_knobs},
        "cab": {"on": True, "model": entry["cab"], "knobs": dict(CAB_KNOBS)},
        "sr": dict(SR_BLOCK),
    }
    return {"name": entry["tone_name"], "bpm": 120, "blocks": blocks}


def _guitar(gear: dict) -> dict:
    return (gear or {}).get("guitar") or {}


def is_generic_gear(gear: dict) -> bool:
    g = _guitar(gear)
    return (
        g.get("type") in (None, "", "generic")
        and g.get("pickups") in (None, "")
        and g.get("position") in (None, "", "bridge")
        and not str(g.get("model") or "").strip()
    )


def compensation(gear: dict) -> tuple[list[str], list[str]]:
    """Gitar profilinden telafi kuralları + kullanıcı notları üretir."""
    g = _guitar(gear)
    rules: list[str] = []
    notes: list[str] = []
    gtype = str(g.get("type") or "").upper()
    pickups = str(g.get("pickups") or "").lower()
    position = str(g.get("position") or "bridge").lower()

    single = gtype in ("SSS", "SS") or pickups == "single"
    humbucker = gtype == "HH" or pickups == "humbucker"
    if single:
        rules.append("Single-coil: gain +10, treble -5 (daha parlak/zayıf sinyal aynı doygunluğa daha çok gain ister).")
        notes.append("Single-coil telafisi: gain ↑, treble ↓")
    elif humbucker:
        rules.append("Humbucker: gain -5, treble +5 (sıcak/karanlık sinyal daha az gain'le doyar).")
        notes.append("Humbucker telafisi: gain ↓, treble ↑")
    elif gtype == "HSS":
        rules.append("HSS: pozisyona göre davran — köprüde humbucker kuralı, diğerlerinde single-coil kuralı.")
        notes.append("HSS: pickup pozisyonuna göre telafi")

    if position == "neck":
        rules.append("Boyun pickup: treble +8, presence/bright +8, gain -5 (boyun daha koyu duyulur).")
        notes.append("Boyun pickup: parlaklık ↑")
    elif position == "middle":
        rules.append("Orta pickup: treble -3 (referansa yakın).")
        notes.append("Orta pickup: hafif treble ↓")
    elif position == "both":
        rules.append("İki pickup birlikte: nötr, ince ayar yapma.")
    return rules, notes


def _gear_text(gear: dict) -> str:
    g = _guitar(gear)
    parts = [
        f"model={g.get('model') or '-'}",
        f"tip={g.get('type') or 'generic'}",
        f"pickup={g.get('pickups') or '-'}",
        f"pozisyon={g.get('position') or 'bridge'}",
    ]
    return ", ".join(parts)


async def match_tone(payload: dict) -> dict:
    song = str(payload.get("song") or "").strip()
    artist = str(payload.get("artist") or "").strip()
    if not song:
        raise ValueError("Şarkı adı gerekli")
    gear = payload.get("gear") or {}
    part = payload.get("part") if payload.get("part") in ("rhythm", "lead") else "rhythm"
    tone_type = (
        payload.get("tone_type")
        if payload.get("tone_type") in ("auto", "clean", "distorted")
        else "auto"
    )

    warnings: list[str] = []
    processor = str(gear.get("processor") or "")
    if processor and renderer.norm(processor) != renderer.norm("NUX MG-101"):
        warnings.append("Yalnız NUX MG-101 patch'i üretilir; işlemci MG-101 sayıldı.")

    entry = find_entry(song, artist)
    if entry:
        spec = build_spec(entry)
        renderer.validate_tone(spec)
        original = entry["original"]
        if is_generic_gear(gear):
            result = {
                "tone": spec,
                "original": original,
                "source": "library",
                "adaptation_notes": ["Kütüphane spec'i — genel gitar profili, uyarlama gerekmedi."],
            }
        else:
            rules, notes = compensation(gear)
            prompt = (
                f"Tone Match uyarlaması: '{song}' — {artist} ({part}, {tone_type}).\n"
                f"Orijinal kurulum: gitar={original['guitar']}; amfi={original['amp']}; "
                f"zincir={original['chain']}.\n"
                f"Kullanıcının gitarı: {_gear_text(gear)}.\n"
                "Telafi kuralları (base tone'a uygula, knob rakamlarını aynen taşıma):\n"
                + "\n".join(f"- {r}" for r in rules)
                + "\nAmfi modeli MG-101 içinde birebir yoksa gain aralığına göre en yakın modeli seç. "
                "Base tone JSON'u verili; uyarlanmış tam spec JSON'u döndür."
            )
            try:
                tone = await llm.generate(prompt, base_tone=spec)
                result = {
                    "tone": tone,
                    "original": original,
                    "source": "library+llm",
                    "adaptation_notes": notes or ["Gitar profiline göre uyarlandı."],
                }
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"Uyarlama yapılamadı, kütüphane spec'i döndü ({exc})")
                result = {
                    "tone": spec,
                    "original": original,
                    "source": "library",
                    "adaptation_notes": ["Kütüphane spec'i (uyarlama atlandı)."],
                }
        if warnings:
            result["warning"] = "; ".join(warnings)
        return result

    rules, _notes = compensation(gear)
    prompt = (
        f"Tone Match (kütüphane dışı şarkı): '{song}' — {artist} ({part}, {tone_type}).\n"
        f"Kullanıcının gitarı: {_gear_text(gear)}; işlemci: NUX MG-101.\n"
        + ("Telafi kuralları:\n" + "\n".join(f"- {r}" for r in rules) + "\n" if rules else "")
        + "Bu parçanın belgelenmiş kurulumuna en yakın MG-101 spec'ini üret. "
        "Amfi MG-101 içinde yoksa gain aralığına göre eşle."
    )
    try:
        tone = await llm.generate(prompt)
        result = {
            "tone": tone,
            "original": None,
            "source": "llm",
            "adaptation_notes": ["Kütüphane dışı şarkı — LLM eşlemesi, kaynak doğrulanmadı."],
        }
    except Exception as exc:  # noqa: BLE001
        fallback_prompt = f"{song} {artist} {'lead solo' if part == 'lead' else 'rhythm'} {tone_type}"
        result = {
            "tone": recipes.fallback_tone(fallback_prompt),
            "original": None,
            "source": "recipe",
            "adaptation_notes": [],
            "warning": f"LLM kullanılamadı, hazır tarif kullanıldı ({exc})",
        }
    if warnings:
        result["warning"] = (result.get("warning", "") + "; " + "; ".join(warnings)).strip("; ")
    return result
