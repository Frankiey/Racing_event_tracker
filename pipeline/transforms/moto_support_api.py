"""Moto2 and Moto3 bronze → silver transform."""

from pipeline.config import SEASON_YEAR
from pipeline.session_taxonomy import get_session_type_map

from .common import (
    PLACEHOLDER_TIME,
    build_circuit,
    build_event,
    build_mapped_sessions,
    build_single_session,
    convert_sessions_from_local_time,
    derive_event_dates,
    realign_sessions_to_event_start,
)


_SESSION_TYPES = get_session_type_map("motogp")
_SERIES_LABELS = {
    "moto2": "Moto2",
    "moto3": "Moto3",
}


def transform(bronze_events: list, series_id: str, year: int = SEASON_YEAR) -> list[dict]:
    """Transform Pulselive support-class events into silver-layer format."""
    label = _SERIES_LABELS[series_id]
    events: list[dict] = []

    for index, event in enumerate(bronze_events or [], start=1):
        raw_sessions = event.get("_sessions", [])
        country_code = (event.get("country") or {}).get("iso", "")
        sessions = build_mapped_sessions(
            convert_sessions_from_local_time(raw_sessions, country_code),
            _SESSION_TYPES,
            number_repeats=True,
        ) or build_single_session(PLACEHOLDER_TIME)  # timetable not published yet

        sessions = realign_sessions_to_event_start(sessions, event.get("date_start", ""), country_code, event.get("status"))

        circuit = event.get("circuit") or {}
        country = event.get("country") or {}
        date_start, date_end = derive_event_dates(
            sessions,
            event.get("date_start", ""),
            event.get("date_end", ""),
            country_code=country_code,
        )

        events.append(
            build_event(
                series_id=series_id,
                year=year,
                round_number=index,
                event_name=_build_event_name(label, event.get("name") or event.get("short_name") or f"Round {index}"),
                circuit=build_circuit(
                    name=circuit.get("name", ""),
                    city=(circuit.get("place") or "").strip(),
                    country=circuit.get("nation", ""),
                    country_code=country.get("iso", ""),
                    lat=circuit.get("lat"),
                    lng=circuit.get("lng"),
                ),
                sessions=sessions,
                date_start=date_start,
                date_end=date_end,
            )
        )

    return events


def _build_event_name(series_label: str, motogp_event_name: str) -> str:
    return f"{series_label} {motogp_event_name.title()}".strip()