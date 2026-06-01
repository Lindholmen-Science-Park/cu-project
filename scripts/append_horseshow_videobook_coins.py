#!/usr/bin/env python3
"""Append videobook to horseshow.json rich-media manifest (spatial/360 preserved). Coins are engine-only."""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LOCALES = ["en", "sv", "fr", "es"]
MANIFEST = REPO / "kit-app-template-main/source/data/content/manifests/horseshow.json"


def load_interactions(locale: str) -> dict:
    path = REPO / "web-viewer-sample-main/src/i18n/locales" / f"{locale}.json"
    return json.loads(path.read_text(encoding="utf-8")).get("interactions", {})


def main() -> None:
    all_loc = {loc: load_interactions(loc) for loc in LOCALES}

    def loc_map(icon_id: str, field: str) -> dict:
        m = {}
        for loc in LOCALES:
            v = (all_loc[loc].get(icon_id) or {}).get(field)
            if v:
                m[loc] = v
        return m

    def loc_chapters() -> list:
        chapters_en = [
            ("queues", 0.0, "chapter_queues"),
            ("what_can_i_bring", 16.21, "chapter_what_can_i_bring"),
            ("tickets", 31.16, "chapter_tickets"),
            ("cloakroom", 42.16, "chapter_cloakroom"),
            ("find_your_seat", 55.20, "chapter_find_your_seat"),
        ]
        out = []
        for cid, ts, key in chapters_en:
            labels = {}
            for loc in LOCALES:
                labels[loc] = (all_loc[loc].get("icon_ipad") or {}).get(key, "")
            out.append({"id": cid, "timestampSeconds": ts, "label": labels})
        return out

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = manifest.get("data") or manifest.get("placements") or []
    existing = [p for p in rows if p.get("kind") in ("spatialSound", "video360")]

    videobook = {
        "id": "icon_ipad",
        "kind": "videobook",
        "enabled": True,
        "placement": {"mode": "anchor", "anchorId": "ipad", "offset": [0, 50, 0]},
        "trigger": {"radiusMeters": 3},
        "media": {"videoUrl": "security_4.mp4", "chapters": loc_chapters()},
        "presentation": {"strings": {"title": loc_map("icon_ipad", "title")}},
    }

    manifest["data"] = existing + [videobook]
    manifest.pop("placements", None)
    manifest["_comment"] = (
        "CMS rich media: spatial + 360 + videobook. Coins/POIs: engine.json only."
    )
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    n = len(manifest["data"])
    print(f"Wrote {n} items: {len(existing)} spatial/360, 1 videobook")


if __name__ == "__main__":
    main()
