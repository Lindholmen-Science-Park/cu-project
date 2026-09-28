#!/usr/bin/env python3
"""One-off 2026–27 Frölunda home-game schedule importer.

Dry-run is the default. Pass --api-base and --token to persist the reviewed result.
The source URLs are intentionally pinned: update and re-review this script next season.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

CHL_URL = "https://www.chl.hockey/api/s3/live?q=live-events.json"
SHL_URL = (
    "https://www.shl.se/api/sports-v2/game-schedule?seasonUuid=ndcf81nlb3"
    "&seriesUuid=qQ9-bb0bzEWUk&gameTypeUuid=qQ9-af37Ti40B"
    "&teams%5B%5D=087a-087aTQv9u&gamePlace=home&played=all"
)
FROLUNDA_CHL_NAME = "Frölunda Gothenburg"
FROLUNDA_SHL_UUID = "087a-087aTQv9u"


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "goteverse-calendar-import/1"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def normalize_chl(payload: dict) -> list[dict]:
    games = []
    for raw in payload.get("data", []):
        teams = raw.get("teams") or {}
        home = teams.get("home") or {}
        away = teams.get("away") or {}
        if home.get("name") != FROLUNDA_CHL_NAME:
            continue
        games.append(
            {
                "id": f"CHL:{raw['_entityId']}",
                "competition": "CHL",
                "startsAt": raw["startDate"],
                "homeTeam": home["name"],
                "awayTeam": away["name"],
                "venue": (raw.get("venue") or {}).get("name") or "Unknown",
                "status": raw.get("status") or "unknown",
                "sourceUrl": "https://www.chl.hockey" + (raw.get("link") or {}).get("url", ""),
            }
        )
    return games


def normalize_shl(payload: dict) -> list[dict]:
    games = []
    for raw in payload.get("gameInfo", []):
        home = raw.get("homeTeamInfo") or {}
        away = raw.get("awayTeamInfo") or {}
        if home.get("uuid") != FROLUNDA_SHL_UUID:
            continue
        game = {
            "id": f"SHL:{raw['uuid']}",
            "competition": "SHL",
            "startsAt": raw["rawStartDateTime"],
            "homeTeam": _shl_team_name(home),
            "awayTeam": _shl_team_name(away),
            "venue": (raw.get("venueInfo") or {}).get("name") or "Unknown",
            "status": raw.get("state") or "unknown",
            "sourceUrl": "https://www.shl.se/",
        }
        if isinstance(home.get("score"), (int, float)) and isinstance(away.get("score"), (int, float)):
            game["score"] = {"home": home["score"], "away": away["score"]}
        games.append(game)
    return games


def _shl_team_name(team: dict) -> str:
    names = team.get("names") or {}
    return names.get("long") or names.get("full") or team.get("code") or "Unknown"


def upload(api_base: str, token: str, games: list[dict]) -> dict:
    request = urllib.request.Request(
        f"{api_base.rstrip('/')}/calendar/import",
        data=json.dumps({"games": games}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-base", help="Deployed API base URL; omit for dry-run")
    parser.add_argument("--token", help="Ingest token; required with --api-base")
    args = parser.parse_args()
    if bool(args.api_base) != bool(args.token):
        parser.error("--api-base and --token must be supplied together")
    try:
        games = normalize_chl(fetch_json(CHL_URL)) + normalize_shl(fetch_json(SHL_URL))
        games.sort(key=lambda game: (game["startsAt"], game["competition"], game["id"]))
        if not games:
            raise RuntimeError("source APIs returned no Frölunda home games")
        if args.api_base:
            print(json.dumps(upload(args.api_base, args.token, games), ensure_ascii=False, indent=2))
        else:
            print(json.dumps({"games": games}, ensure_ascii=False, indent=2))
            print(f"Dry-run only: normalized {len(games)} games; nothing uploaded.", file=sys.stderr)
        return 0
    except (KeyError, TypeError, urllib.error.URLError, RuntimeError) as exc:
        print(f"Calendar import failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
