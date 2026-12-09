"""Parse a `.mg101patch` record back into a tone spec.

Inverse of `renderer.render_tone` layout (8402 B: name, BPM, per-block
selector bytes at offsets 4-14, knob bytes at catalog `file_offset`s).
"""
from __future__ import annotations

import renderer


class PatchError(ValueError):
    """Patch bytes do not match the expected record layout."""


def parse_tone(data: bytes) -> dict:
    size = renderer.PROFILE["recordSize"]
    if len(data) != size:
        raise PatchError(f"dosya {len(data)} B; {size} B bekleniyordu")

    field = renderer.PROFILE["patchName"]
    raw = data[field["offset"]:field["offset"] + field["length"]]
    name = raw.split(b"\0")[0].decode("latin-1").strip() or "TONE"

    bpm = (data[renderer.PROFILE["bpm"]["msbOffset"]] << 7) | data[renderer.PROFILE["bpm"]["lsbOffset"]]
    lo, hi = renderer.PROFILE["bpm"]["minimum"], renderer.PROFILE["bpm"]["maximum"]
    if not lo <= bpm <= hi:
        bpm = 120

    blocks_by_id = {b["id"]: b for b in renderer.PROFILE["blocks"]}
    blocks: dict = {}
    for block in renderer.ORDER:
        sel = data[blocks_by_id[block]["selectorOffset"]]
        mid = sel & 0x3F
        on = not bool(sel & 0x40)
        models = renderer.BLOCKS[block]["models"]
        if str(mid) not in models:
            mid = 1 if "1" in models else int(next(iter(models)))
        model = models[str(mid)]
        knobs = {}
        for param in model["parameters"]:
            if block == "cab" and param["name"] == "parameter_5":
                continue
            offset = param.get("file_offset")
            if offset is None:
                continue
            knobs[param["name"]] = data[offset]
        if block == "sr":
            blocks[block] = {"knobs": knobs}
        else:
            blocks[block] = {"on": on, "model": model["display_name"], "knobs": knobs}

    return {"name": name, "bpm": bpm, "blocks": blocks}
