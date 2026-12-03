from datetime import date

from pydantic import BaseModel


class HourlyWeatherOut(BaseModel):
    hour: int
    time_iso: str
    temperature_c: float
    precipitation_probability: int
    weather_code: int
    weather_label: str
    rain_risk: bool


class CoveredAlternativeOut(BaseModel):
    center_id: int
    center_name: str
    pitch_config_id: int
    label: str
    format: int
    price_per_hour: float


class CenterWeatherOut(BaseModel):
    center_id: int
    center_name: str
    target_date: date
    available: bool
    has_rain_risk: bool
    cached: bool
    hours: list[HourlyWeatherOut]
    covered_alternatives: list[CoveredAlternativeOut]
