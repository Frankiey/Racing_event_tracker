"""F1 bronze layer — fetch from Jolpica API + OpenF1."""

from pipeline.config import JOLPICA_BASE, OPENF1_BASE, BRONZE_DIR, SEASON_YEAR
from pipeline.utils import fetch_json, write_json


def fetch_year(year: int) -> dict:
    """Fetch one F1 season and write it to the bronze layer."""
    print(f"[F1] Fetching {year} season...")

    jolpica = fetch_json(f"{JOLPICA_BASE}/{year}/races.json")
    openf1_meetings = fetch_json(f"{OPENF1_BASE}/meetings?year={year}")
    openf1_sessions = fetch_json(f"{OPENF1_BASE}/sessions?year={year}")

    write_json(BRONZE_DIR / f"f1-{year}-jolpica.json", jolpica)
    write_json(BRONZE_DIR / f"f1-{year}-openf1-meetings.json", openf1_meetings)
    write_json(BRONZE_DIR / f"f1-{year}-openf1-sessions.json", openf1_sessions)

    return {
        "year": year,
        "jolpica": jolpica,
        "openf1_meetings": openf1_meetings,
        "openf1_sessions": openf1_sessions,
    }


def fetch() -> list[dict]:
    """Current season plus next, so a published calendar shows before Jan 1.

    ponytail: next season is best-effort; an outage there must not sink the current one.
    """
    seasons = []
    try:
        # Last season's circuits only: OpenF1 has no full names or coordinates, so until
        # Jolpica publishes this season they come from there.
        seasons.append({"circuits_only": True, "jolpica": fetch_json(f"{JOLPICA_BASE}/{SEASON_YEAR - 1}/races.json")})
    except Exception as e:
        print(f"  [F1] {SEASON_YEAR - 1} circuits not available: {e}")
    seasons.append(fetch_year(SEASON_YEAR))
    try:
        seasons.append(fetch_year(SEASON_YEAR + 1))
    except Exception as e:
        print(f"  [F1] {SEASON_YEAR + 1} not available: {e}")
    return seasons
