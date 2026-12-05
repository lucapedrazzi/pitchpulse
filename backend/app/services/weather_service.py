from datetime import date, datetime, timedelta, timezone

import httpx

CACHE_TTL_SECONDS = 1800  # Cache di 30 minuti per evitare chiamate ripetute verso Open-Meteo
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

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


async def fetch_hourly_weather(
    latitude: float,
    longitude: float,
    target_date: date,
    next_24h: bool = False,
) -> tuple[bool, bool, list[dict]]:
    """
    Recupera le previsioni orarie da Open-Meteo API con cache TTL.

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

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "temperature_2m,precipitation_probability,weather_code",
        "start_date": start_str,
        "end_date": end_str,
        "timezone": "UTC",
    }

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            response = await client.get(OPEN_METEO_URL, params=params)
        if response.status_code != 200:
            return False, False, []
        data = response.json()
        hourly = data.get("hourly") or {}
        times = hourly.get("time") or []
        temps = hourly.get("temperature_2m") or []
        probs = hourly.get("precipitation_probability") or []
        codes = hourly.get("weather_code") or []
    except (httpx.HTTPError, ValueError):
        return False, False, []

    hours: list[dict] = []
    for idx, time_iso in enumerate(times):
        try:
            parsed_dt = datetime.fromisoformat(time_iso)
        except ValueError:
            continue
        if parsed_dt.tzinfo is None:
            parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)
        else:
            parsed_dt = parsed_dt.astimezone(timezone.utc)

        if next_24h:
            if not (start_utc <= parsed_dt <= end_utc):
                continue
        elif not (9 <= parsed_dt.hour <= 22):
            continue

        temp_c = float(temps[idx]) if idx < len(temps) and temps[idx] is not None else 0.0
        precip_prob = int(probs[idx]) if idx < len(probs) and probs[idx] is not None else 0
        weather_code = int(codes[idx]) if idx < len(codes) and codes[idx] is not None else 0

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

    _weather_cache[cache_key] = (now, hours)
    return True, False, hours
