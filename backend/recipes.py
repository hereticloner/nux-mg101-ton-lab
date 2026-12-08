"""Recipe loading and keyword fallback selection."""
from __future__ import annotations

import copy
import json
from pathlib import Path

RECIPES_DIR = Path(__file__).resolve().parent / "recipes"


def load_recipes() -> list[dict]:
    out = []
    for path in sorted(RECIPES_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        out.append({"id": f"recipe-{path.stem}", "name": data.get("name", path.stem), "tone": data})
    return out


KEYWORDS = [
    (["modern metal", "modern"], "metal-modern"),
    (["80", "thrash", "metal-80", "80s", "metal"], "metal-80s"),
    (["lead", "solo"], "lead-slo"),
    (["crunch", "rock"], "crunch-plexi"),
    (["ambient", "delay", "reverb"], "clean-jc120"),
    (["clean", "jazz", "blues"], "clean-jc120"),
]


def select_recipe(prompt: str) -> dict:
    text = (prompt or "").lower()
    stem = None
    for keys, target in KEYWORDS:
        if any(k in text for k in keys):
            stem = target
            break
    if stem is None:
        stem = "clean-jc120"
    for recipe in load_recipes():
        if recipe["id"] == f"recipe-{stem}":
            return recipe
    return load_recipes()[0]


def fallback_tone(prompt: str) -> dict:
    return copy.deepcopy(select_recipe(prompt)["tone"])
