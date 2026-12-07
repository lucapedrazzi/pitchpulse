from datetime import date, datetime, timedelta, timezone

import httpx

CACHE_TTL_SECONDS = 1800  # Cache di 30 minuti per evitare chiamate ripetute verso API esterne
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
MET_NO_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
WEATHER_HTTP_HEADERS = {
    "User-Agent": "PitchPulse/1.0 (+https://pitchpulse-20jy.onrender.com)",
    "Accept": "application/json",
}

# Chiave: (lat arrotondata, lon arrotondata, bucket cache) -> (timestamp salvataggio, lista ore)
_weather_cache: dict[tuple[float, float, str], tuple[datetime, list[dict]]] = {}


def describe_wmo_code(code: int) -> str:
    """Converte il codice meteo standard WMO in un'etichetta leggibile in italiano."""
    if code == 0:
        return "Sereno"
    if 1 <= code <= 3:
        return "Parzialmente nuvoloso"
    if code in (45, 48):
        return "Nebbia"
    if 51 <= code <= 57:
        return "Pioviggine"
    if 61 <= code <= 67:
        return "Pioggia"
    if 71 <= code <= 77:
        return "Neve"
    if 80 <= code <= 82:
        return "Rovesci"
    if 95 <= code <= 99:
        return "Temporale"
    return "Variabile"


def _met_symbol_to_wmo(symbol_code: str, precip_mm: float = 0.0) -> tuple[int, int]:
    """Mappa symbol_code di MET Norway Locationforecast 2.0 in (wmo_code, precip_prob)."""
    base = (symbol_code or "").split("_")[0].lower()
    if base == "clearsky":
        wmo, prob = 0, 0
    elif base == "fair":
        wmo, prob = 1, 5
    elif base == "partlycloudy":
        wmo, prob = 2, 10
    elif base == "cloudy":
        wmo, prob = 3, 20
    elif base == "fog":
        wmo, prob = 45, 10
    elif "thunder" in base:
        wmo, prob = 95, 85
    elif "snow" in base or "sleet" in base:
        wmo, prob = (75 if "heavy" in base else 73), 80
    elif "rainshowers" in base:
        wmo, prob = (81 if "heavy" in base else 80), 75
    elif "drizzle" in base:
        wmo, prob = 51, 50
    elif "rain" in base:
        wmo, prob = (63 if "heavy" in base else 61), (85 if "heavy" in base else 70)
    else:
        wmo, prob = 2, 15

    if precip_mm >= 0.2 and prob < 65:
        prob = min(95, max(65, int(precip_mm * 30 + 50)))
    return wmo, prob


def _parse_utc_iso(time_iso: str) -> datetime | None:
    try:
        parsed_dt = datetime.fromisoformat(time_iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed_dt.tzinfo is None:
        return parsed_dt.replace(tzinfo=timezone.utc)
    return parsed_dt.astimezone(timezone.utc)


def _filter_hour_entry(
    parsed_dt: datetime,
    target_date: date,
    next_24h: bool,
    start_utc: datetime | None,
    end_utc: datetime | None,
) -> bool:
    if next_24h and start_utc is not None and end_utc is not None:
        return start_utc <= parsed_dt <= end_utc
    return parsed_dt.date() == target_date and 9 <= parsed_dt.hour <= 22


async def _fetch_open_meteo_entries(
    client: httpx.AsyncClient,
    latitude: float,
    longitude: float,
    start_str: str,
    end_str: str,
) -> list[tuple[datetime, str, float, int, int]]:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "temperature_2m,precipitation_probability,weather_code",
        "start_date": start_str,
        "end_date": end_str,
        "timezone": "UTC",
    }
    try:
        response = await client.get(OPEN_METEO_URL, params=params, headers=WEATHER_HTTP_HEADERS)
    except httpx.HTTPError:
        return []
    if response.status_code != 200:
        return []
    try:
        data = response.json()
    except ValueError:
        return []

    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    probs = hourly.get("precipitation_probability") or []
    codes = hourly.get("weather_code") or []

    entries: list[tuple[datetime, str, float, int, int]] = []
    for idx, time_iso in enumerate(times):
        parsed_dt = _parse_utc_iso(time_iso)
        if parsed_dt is None:
            continue
        temp_c = float(temps[idx]) if idx < len(temps) and temps[idx] is not None else 0.0
        precip_prob = int(probs[idx]) if idx < len(probs) and probs[idx] is not None else 0
        weather_code = int(codes[idx]) if idx < len(codes) and codes[idx] is not None else 0
        entries.append((parsed_dt, time_iso, temp_c, precip_prob, weather_code))
    return entries


async def _fetch_met_no_entries(
    client: httpx.AsyncClient,
    latitude: float,
    longitude: float,
) -> list[tuple[datetime, str, float, int, int]]:
    """Fallback su MET Norway API quando Open-Meteo limita o blocca gli IP condivisi cloud."""
    try:
        response = await client.get(
            MET_NO_URL,
            params={"lat": round(latitude, 4), "lon": round(longitude, 4)},
            headers=WEATHER_HTTP_HEADERS,
        )
    except httpx.HTTPError:
        return []
    if response.status_code != 200:
        return []
    try:
        data = response.json()
    except ValueError:
        return []

    timeseries = (data.get("properties") or {}).get("timeseries") or []
    entries: list[tuple[datetime, str, float, int, int]] = []
    for item in timeseries:
        raw_time = item.get("time")
        if not raw_time:
            continue
        parsed_dt = _parse_utc_iso(raw_time)
        if parsed_dt is None:
            continue
        block = item.get("data") or {}
        instant = (block.get("instant") or {}).get("details") or {}
        horizon = block.get("next_1_hours") or block.get("next_6_hours") or {}
        symbol_code = (horizon.get("summary") or {}).get("symbol_code") or ""
        precip_mm = float((horizon.get("details") or {}).get("precipitation_amount") or 0.0)
        temp_c = float(instant.get("air_temperature") or 0.0)
        weather_code, precip_prob = _met_symbol_to_wmo(symbol_code, precip_mm)
        entries.append(
            (
                parsed_dt,
                parsed_dt.strftime("%Y-%m-%dT%H:00"),
                temp_c,
                precip_prob,
                weather_code,
            )
        )
    return entries


def _build_hours_payload(
    raw_entries: list[tuple[datetime, str, float, int, int]],
    target_date: date,
    next_24h: bool,
    start_utc: datetime | None,
    end_utc: datetime | None,
) -> list[dict]:
    hours: list[dict] = []
    for parsed_dt, time_iso, temp_c, precip_prob, weather_code in raw_entries:
        if not _filter_hour_entry(parsed_dt, target_date, next_24h, start_utc, end_utc):
            continue
        hours.append(
            {
                "hour": parsed_dt.hour,
                "time_iso": time_iso,
                "temperature_c": temp_c,
                "precipitation_probability": precip_prob,
                "weather_code": weather_code,
                "weather_label": describe_wmo_code(weather_code),
                "rain_risk": precip_prob >= 60 or weather_code >= 61,
            }
        )
    return hours


async def fetch_hourly_weather(
    latitude: float,
    longitude: float,
    target_date: date,
    next_24h: bool = False,
) -> tuple[bool, bool, list[dict]]:
    """
    Recupera le previsioni orarie da Open-Meteo API con fallback automatico su MET Norway.

    - next_24h=True: finestra scorrevole di 24 ore dall'ora UTC corrente (stile meteo iOS).
    - next_24h=False: fascia di gioco 09:00-22:00 UTC della data richiesta.
    """
    now = datetime.now(timezone.utc)
    if next_24h:
        start_utc = now.replace(minute=0, second=0, microsecond=0)
        end_utc = start_utc + timedelta(hours=24)
        start_str = start_utc.date().isoformat()
        end_str = end_utc.date().isoformat()
        cache_bucket = f"next24h:{start_utc.strftime('%Y-%m-%dT%H')}"
    else:
        start_utc = None
        end_utc = None
        start_str = target_date.isoformat()
        end_str = start_str
        cache_bucket = start_str

    cache_key = (round(latitude, 3), round(longitude, 3), cache_bucket)

    cached_entry = _weather_cache.get(cache_key)
    if cached_entry is not None:
        cached_at, cached_hours = cached_entry
        if (now - cached_at).total_seconds() < CACHE_TTL_SECONDS:
            return True, True, cached_hours

    async with httpx.AsyncClient(timeout=8.0) as client:
        open_meteo_entries = await _fetch_open_meteo_entries(
            client, latitude, longitude, start_str, end_str
        )
        hours = _build_hours_payload(
            open_meteo_entries, target_date, next_24h, start_utc, end_utc
        )
        if not hours:
            met_no_entries = await _fetch_met_no_entries(client, latitude, longitude)
            hours = _build_hours_payload(
                met_no_entries, target_date, next_24h, start_utc, end_utc
            )

    if not hours:
        if cached_entry is not None:
            return True, True, cached_entry[1]
        return False, False, []

    _weather_cache[cache_key] = (now, hours)
    return True, False, hours
