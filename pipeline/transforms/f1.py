"""F1 bronze → silver transform."""

from pipeline.config import SEASON_YEAR
from pipeline.session_taxonomy import get_session_type_map
from pipeline.utils import to_iso

from .common import PLACEHOLDER_TIME, build_circuit, build_event, derive_event_dates


# OpenF1 returns ISO 3166-1 alpha-3 codes; convert to alpha-2
ALPHA3_TO_ALPHA2: dict[str, str] = {
    "AUS": "AU", "CHN": "CN", "JPN": "JP", "BHR": "BH", "SAU": "SA",
    "MON": "MC", "ESP": "ES", "AUT": "AT", "GBR": "GB", "HUN": "HU",
    "NED": "NL", "ITA": "IT", "AZE": "AZ", "SGP": "SG", "USA": "US",
    "MEX": "MX", "BRA": "BR", "QAT": "QA", "ARE": "AE", "CAN": "CA",
    "BEL": "BE", "BRN": "BH",  # OpenF1 uses non-standard "BRN" for Bahrain
    "KSA": "SA", "POR": "PT", "TUR": "TR", "UAE": "AE",  # more OpenF1 non-standard codes
}

# Fallback: Jolpica country name → alpha-2 (for events with no OpenF1 match)
COUNTRY_NAME_TO_ALPHA2: dict[str, str] = {
    "Australia": "AU", "China": "CN", "Japan": "JP", "Bahrain": "BH",
    "Saudi Arabia": "SA", "Monaco": "MC", "Spain": "ES", "Austria": "AT",
    "UK": "GB", "Hungary": "HU", "Netherlands": "NL", "Belgium": "BE",
    "Italy": "IT", "Azerbaijan": "AZ", "Singapore": "SG", "USA": "US",
    "Mexico": "MX", "Brazil": "BR", "Qatar": "QA", "UAE": "AE",
    "Canada": "CA",
}

SESSION_MAP = get_session_type_map("f1")


def transform(bronze: dict) -> list[dict]:
    """Transform Jolpica + OpenF1 bronze data into silver events."""
    jolpica = bronze["jolpica"]
    openf1_meetings = bronze.get("openf1_meetings", [])

    races = jolpica.get("MRData", {}).get("RaceTable", {}).get("Races", [])
    year = jolpica.get("MRData", {}).get("RaceTable", {}).get("season", SEASON_YEAR)

    # Lookup OpenF1 meetings by location for enrichment
    meeting_by_location = {
        m.get("location", "").lower(): m for m in (openf1_meetings or [])
    }

    events = []
    for race in races:
        sessions = []

        for key, session_type in SESSION_MAP.items():
            if key in race:
                sessions.append({
                    "type": session_type,
                    "startTimeUTC": f"{race[key]['date']}T{race[key]['time']}",
                })

        # Race itself is top-level date + time
        if race.get("date") and race.get("time"):
            sessions.append({
                "type": "Race",
                "startTimeUTC": f"{race['date']}T{race['time']}",
            })

        sessions.sort(key=lambda s: s["startTimeUTC"])

        locality = (race.get("Circuit", {}).get("Location", {}).get("locality") or "").lower()
        of1 = meeting_by_location.get(locality, {})

        loc = race.get("Circuit", {}).get("Location", {})
        country_name = loc.get("country", "")
        raw_cc = of1.get("country_code", "")
        country_code = (
            ALPHA3_TO_ALPHA2.get(raw_cc, raw_cc)
            or COUNTRY_NAME_TO_ALPHA2.get(country_name, "")
        )

        date_start, date_end = derive_event_dates(
            sessions,
            race.get("date", ""),
            race.get("date", ""),
            country_code=country_code,
        )

        events.append(
            build_event(
                series_id="f1",
                year=year,
                round_number=int(race["round"]),
                event_name=race.get("raceName", ""),
                circuit=build_circuit(
                    name=race.get("Circuit", {}).get("circuitName", ""),
                    city=loc.get("locality", ""),
                    country=country_name,
                    country_code=country_code,
                    lat=loc.get("lat"),
                    lng=loc.get("long"),
                ),
                circuitImage=of1.get("circuit_image"),
                sessions=sessions,
                date_start=date_start,
                date_end=date_end,
            )
        )

    return events


# OpenF1 session_name → silver session type. "Day N" is pre-season testing.
OPENF1_SESSION_MAP = {
    "Practice 1": "FP1", "Practice 2": "FP2", "Practice 3": "FP3",
    "Qualifying": "Qualifying", "Sprint Qualifying": "Sprint Qualifying",
    "Sprint Shootout": "Sprint Qualifying", "Sprint": "Sprint", "Race": "Race",
}


# OpenF1 location → Jolpica locality, where they spell the same venue differently.
OPENF1_LOCATION_ALIASES = {
    "miami gardens": "miami", "montréal": "montreal",
    "spa-francorchamps": "spa", "yas marina": "abu dhabi",
}

# OpenF1 circuit_short_name → canonical circuit name, for venues absent from the
# current Jolpica season (canonical names get coords from pipeline/circuits.py).
OPENF1_CIRCUIT_NAMES = {
    "Sakhir": "Bahrain International Circuit",
    "Jeddah": "Jeddah Corniche Circuit",
    "Algarve International Circuit": "Autódromo Internacional do Algarve",
    "Istanbul": "Istanbul Park",
}


def _is_testing(meeting: dict) -> bool:
    return "testing" in (meeting.get("meeting_name") or "").lower()


def _has_filler_times(test: dict, meetings: list[dict]) -> bool:
    """Until testing hours are announced OpenF1 fills in made-up ones, recognisable by a UTC
    offset that disagrees with the same circuit's race weekend (2027 Bahrain: +4 vs +3)."""
    return any(
        m.get("gmt_offset") != test.get("gmt_offset")
        for m in meetings
        if not _is_testing(m) and m.get("circuit_key") == test.get("circuit_key")
    )


def _openf1_event(meeting: dict, sessions: list[dict], year, round_number: int,
                  known_circuits: dict[str, dict], event_id: str | None = None) -> dict:
    """Build a silver event from an OpenF1 meeting and its sessions."""
    silver_sessions = sorted(
        (
            {
                "type": OPENF1_SESSION_MAP.get(s.get("session_name", ""),
                                               f"Test {s['session_name']}" if _is_testing(meeting) else s.get("session_name", "")),
                "startTimeUTC": to_iso(s["date_start"]),
                **({"endTimeUTC": to_iso(s["date_end"])} if s.get("date_end") else {}),
            }
            for s in sessions
            if s.get("date_start") and not s.get("is_cancelled")
        ),
        key=lambda s: s["startTimeUTC"],
    )
    raw_cc = meeting.get("country_code", "")
    country_code = ALPHA3_TO_ALPHA2.get(raw_cc) or COUNTRY_NAME_TO_ALPHA2.get(meeting.get("country_name", ""), "")
    # Reuse the Jolpica circuit (canonical name + coords) when we've seen the venue before.
    location = (meeting.get("location") or "").lower()
    short_name = meeting.get("circuit_short_name", "")
    circuit = known_circuits.get(OPENF1_LOCATION_ALIASES.get(location, location)) or build_circuit(
        name=OPENF1_CIRCUIT_NAMES.get(short_name, short_name),
        city=meeting.get("location", ""),
        country=meeting.get("country_name", ""),
        country_code=country_code,
    )
    date_start, date_end = derive_event_dates(
        silver_sessions, meeting.get("date_start", "")[:10], meeting.get("date_end", "")[:10],
        country_code=country_code,
    )
    event = build_event(
        series_id="f1",
        year=year,
        round_number=round_number,
        event_name=meeting.get("meeting_name", ""),
        circuit=dict(circuit),
        circuitImage=meeting.get("circuit_image"),
        sessions=silver_sessions,
        date_start=date_start,
        date_end=date_end,
    )
    if event_id:
        event["id"] = event_id
    return event


def transform_seasons(seasons: list[dict]) -> list[dict]:
    """Transform one or more fetched seasons (see fetchers.f1.fetch).

    Jolpica stays the source for race weekends; OpenF1 fills in when Jolpica has not
    published a season yet, and always supplies pre-season testing (Jolpica has none).
    Testing gets round 0 with a "-test" id.
    """
    events: list[dict] = []
    known_circuits: dict[str, dict] = {}
    for bronze in seasons:
        if bronze.get("circuits_only"):
            known_circuits.update((ev["circuit"]["city"].lower(), ev["circuit"]) for ev in transform(bronze))
            continue
        year = bronze.get("year", SEASON_YEAR)
        meetings = bronze.get("openf1_meetings") or []
        sessions_by_meeting: dict = {}
        for s in bronze.get("openf1_sessions") or []:
            sessions_by_meeting.setdefault(s.get("meeting_key"), []).append(s)

        if bronze.get("jolpica", {}).get("MRData", {}).get("RaceTable", {}).get("Races"):
            season_events = transform(bronze)
            for ev in season_events:
                known_circuits[ev["circuit"]["city"].lower()] = ev["circuit"]
        else:
            race_meetings = sorted((m for m in meetings if not _is_testing(m)), key=lambda m: m.get("date_start", ""))
            season_events = [
                _openf1_event(m, sessions_by_meeting.get(m.get("meeting_key"), []), year, i, known_circuits)
                for i, m in enumerate(race_meetings, start=1)
            ]

        tests = sorted((m for m in meetings if _is_testing(m)), key=lambda m: m.get("date_start", ""))
        for i, m in enumerate(tests, start=1):
            suffix = "" if len(tests) == 1 else f"{i}"
            season_events.append(_openf1_event(
                m, sessions_by_meeting.get(m.get("meeting_key"), []), year, 0, known_circuits,
                event_id=f"f1-{year}-test{suffix}",
            ))
            if _has_filler_times(m, meetings):
                test = season_events[-1]
                test["sessions"] = [{"type": s["type"], "startTimeUTC": PLACEHOLDER_TIME} for s in test["sessions"]]
        events.extend(season_events)
    return events
