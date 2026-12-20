"""MotoGP-family calendar from the Pulselive events endpoint.

The results API only gets a season's Grands Prix shortly before they happen; this endpoint
has the whole calendar once announced, plus each round's timetable when it is published.
"""

from functools import lru_cache

from pipeline.circuits import CIRCUIT_COORDS
from pipeline.config import MOTOGP_BASE
from pipeline.utils import fetch_json

# Timetable codes the session taxonomy doesn't map (it covers the results API's codes).
_SESSION_CODES = {"SPQ": "Sprint Qualifying"}


@lru_cache(maxsize=4)  # shared by the three classes
def _fetch_events(year: int) -> list:
    return fetch_json(f"{MOTOGP_BASE}/events?seasonYear={year}") or []


def with_full_calendar(race_events: list, year: int, category: str) -> list:
    """Return race_events, or the announced calendar if that has more Grands Prix.

    category: MGP, MT2 or MT3. Output has the results API's shape, with "_sessions" set.
    """
    grands_prix = sorted(
        (e for e in _fetch_events(year) if e.get("kind") == "GP"), key=lambda e: e["date_start"]
    )
    if len(race_events) >= len(grands_prix):
        return race_events
    return [_to_results_shape(e, category) for e in grands_prix]


def _to_results_shape(event: dict, category: str) -> dict:
    circuit = event.get("circuit") or {}
    # This endpoint gives postal cities ("Tambon Isan") and rough coordinates, so known
    # venues are left for enrich_circuit to fill in.
    known = circuit.get("name") in CIRCUIT_COORDS
    return {
        "name": (event.get("name") or "").strip(),
        "date_start": event["date_start"][:10],
        "date_end": event["date_end"][:10],
        "status": event.get("status"),
        "country": {"iso": event.get("country") or circuit.get("iso_code", "")},
        "circuit": {
            "name": circuit.get("name", ""),
            "place": "" if known else circuit.get("city", ""),
            "nation": circuit.get("country", ""),
            "lat": None if known else circuit.get("lat"),
            "lng": None if known else circuit.get("lng"),
        },
        "_sessions": [
            {"type": _SESSION_CODES.get(b.get("shortname"), b.get("shortname")), "date": b["date_start"]}
            for b in event.get("broadcasts") or []
            if b.get("type") == "SESSION" and (b.get("category") or {}).get("acronym") == category
        ],
    }
