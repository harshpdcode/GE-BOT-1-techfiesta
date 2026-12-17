"""Open-Meteo weather client (1h cache) and published/indicative disease weather-risk rules."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.models import WeatherCache
from apps.api.services.knowledge_service import get_knowledge_store


def compute_indo_blightcast_p_days(hourly_temps: list[float], hourly_rhs: list[float], hourly_times: list[str]) -> dict[str, Any]:
    """Compute 7-day Physiological Days (P-days) and night-time RH (18:00-06:00).

    Per ICAR-CPRI Indo-Blightcast abstract (DOI 10.1080/09670874.2016.1210839):
    Late blight is predicted within 15 days when 7-day moving sum of P-days > 52.5
    and 7-day moving sum of night-time RH > 525.
    """
    # Group hourly points into calendar dates
    daily_temps: dict[str, list[float]] = {}
    daily_night_rh: dict[str, list[float]] = {}
    for ts, t, rh in zip(hourly_times, hourly_temps, hourly_rhs):
        if t is None or rh is None:
            continue
        day = ts[:10]
        hour = int(ts[11:13]) if len(ts) >= 13 else 12
        daily_temps.setdefault(day, []).append(float(t))
        if hour >= 18 or hour < 6:
            daily_night_rh.setdefault(day, []).append(float(rh))

    days_sorted = sorted(daily_temps.keys())[-7:]
    p_days_sum = 0.0
    night_rh_sum = 0.0

    def _p_func(temp: float) -> float:
        # Sands et al. cardinal response approximated cleanly (Tmin=7C, Topt=21C, Tmax=30C)
        if temp <= 7.0 or temp >= 30.0:
            return 0.0
        if temp <= 21.0:
            return 10.0 * (1.0 - ((temp - 21.0) / 14.0) ** 2)
        return 10.0 * (1.0 - ((temp - 21.0) / 9.0) ** 2)

    for d in days_sorted:
        ts_day = daily_temps[d]
        tmin, tmax = min(ts_day), max(ts_day)
        tmean = sum(ts_day) / len(ts_day)
        # Standard 8-point sinusoidal weighting P-day approximation
        daily_p = (5.0 * _p_func(tmin) + 8.0 * _p_func(0.67 * tmin + 0.33 * tmax) + 8.0 * _p_func(0.33 * tmin + 0.67 * tmax) + 3.0 * _p_func(tmean)) / 24.0
        p_days_sum += daily_p
        n_rh_list = daily_night_rh.get(d, [65.0])
        night_rh_sum += sum(n_rh_list) / len(n_rh_list)

    triggered = p_days_sum > 52.5 and night_rh_sum > 525.0
    score = min(1.0, max(0.0, 0.5 * (p_days_sum / 52.5) + 0.5 * (night_rh_sum / 525.0)) - 0.15)
    if triggered:
        score = max(score, 0.85)
    return {
        "p_days_7d": round(p_days_sum, 2),
        "night_rh_7d": round(night_rh_sum, 1),
        "triggered": triggered,
        "score": round(score, 3),
    }


def _compute_observed_window(hourly: dict[str, list[Any]], window_hours: int = 168) -> dict[str, list[Any]]:
    times = hourly.get("time", [])
    temps = hourly.get("temperature_2m", [])
    rhs = hourly.get("relative_humidity_2m", [])
    precips = hourly.get("precipitation", [])
    dewpts = hourly.get("dew_point_2m", [])
    # Past 7 days occupy first ~168 points when past_days=7 & forecast_days=5
    n = min(len(times), window_hours)
    return {
        "time": times[:n],
        "temperature_2m": temps[:n],
        "relative_humidity_2m": rhs[:n],
        "precipitation": precips[:n],
        "dew_point_2m": dewpts[:n],
    }


async def fetch_weather(db: Session, lat: float, lon: float) -> dict[str, Any]:
    """Fetch Open-Meteo 7d observed + 5d forecast with 1h SQLite cache and offline fallback."""
    settings = get_settings()
    key = f"{round(lat, 2):.2f},{round(lon, 2):.2f}"
    cached = db.query(WeatherCache).filter(WeatherCache.cache_key == key).first()
    now = datetime.now(timezone.utc)
    if cached:
        fetched = cached.fetched_at if cached.fetched_at.tzinfo else cached.fetched_at.replace(tzinfo=timezone.utc)
        if (now - fetched) < timedelta(seconds=settings.weather_cache_ttl_seconds):
            payload = json.loads(cached.payload_json)
            payload["from_cache"] = True
            return payload

    url = f"{settings.open_meteo_base_url.rstrip('/')}/forecast"
    params = {
        "latitude": round(lat, 4),
        "longitude": round(lon, 4),
        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_gusts_10m,wind_direction_10m",
        "hourly": "temperature_2m,relative_humidity_2m,precipitation,precipitation_probability,dew_point_2m,wind_speed_10m,wind_gusts_10m,wind_direction_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max,wind_direction_10m_dominant",
        "past_days": 7,
        "forecast_days": 5,
        "timezone": "auto",
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        data["attribution"] = "Weather data by Open-Meteo.com"
        data["attribution_url"] = "https://open-meteo.com/en/docs"
        data["fetched_at"] = now.isoformat()
        data["source"] = "external_api"
        data["status"] = "live"
        data["from_cache"] = False
        if cached:
            cached.payload_json = json.dumps(data)
            cached.fetched_at = now
        else:
            db.add(WeatherCache(cache_key=key, lat=lat, lon=lon, payload_json=json.dumps(data), fetched_at=now))
        db.commit()
        return data
    except Exception:
        if cached:
            payload = json.loads(cached.payload_json)
            payload["status"] = "stale_cache"
            payload["from_cache"] = True
            return payload
        return {
            "status": "weather_unavailable",
            "source": "external_api",
            "attribution": "Weather data by Open-Meteo.com",
            "attribution_url": "https://open-meteo.com/en/docs",
            "current": {},
            "daily": {},
            "hourly": {"time": [], "temperature_2m": [], "relative_humidity_2m": [], "precipitation": [], "dew_point_2m": []},
        }


async def fetch_annual_rainfall_normal_mm(db: Session, lat: float, lon: float) -> dict[str, Any]:
    """Fetch last full year observed rainfall sum from Open-Meteo archive API with DB cache."""
    key = f"rain_norm:{round(lat, 2):.2f},{round(lon, 2):.2f}"
    cached = db.query(WeatherCache).filter(WeatherCache.cache_key == key).first()
    now = datetime.now(timezone.utc)
    if cached:
        fetched = cached.fetched_at if cached.fetched_at.tzinfo else cached.fetched_at.replace(tzinfo=timezone.utc)
        if (now - fetched) < timedelta(days=7):
            return json.loads(cached.payload_json)

    yr = now.year - 1
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": round(lat, 4),
        "longitude": round(lon, 4),
        "start_date": f"{yr}-01-01",
        "end_date": f"{yr}-12-31",
        "daily": "precipitation_sum",
        "timezone": "auto",
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        sums = [float(x) for x in data.get("daily", {}).get("precipitation_sum", []) if x is not None]
        out = {
            "annual_rainfall_mm": round(sum(sums), 1),
            "year": yr,
            "source": "external_api",
            "source_name": "Open-Meteo Historical Weather Archive",
            "attribution_url": "https://open-meteo.com/en/docs/historical-weather-api",
        }
        if cached:
            cached.payload_json = json.dumps(out)
            cached.fetched_at = now
        else:
            db.add(WeatherCache(cache_key=key, lat=lat, lon=lon, payload_json=json.dumps(out), fetched_at=now))
        db.commit()
        return out
    except Exception:
        if cached:
            return json.loads(cached.payload_json)
        return {"annual_rainfall_mm": None, "source": "weather_unavailable"}


def extract_forecast_summary(weather_payload: dict[str, Any]) -> dict[str, Any]:
    """Build current + 5-day forecast summary including wind speed, gusts, direction, and 48h heavy rain flag."""
    cur = weather_payload.get("current", {}) or {}
    daily = weather_payload.get("daily", {}) or {}
    hourly = weather_payload.get("hourly", {}) or {}

    days = []
    dates = daily.get("time", [])
    tmaxs = daily.get("temperature_2m_max", [])
    tmins = daily.get("temperature_2m_min", [])
    rains = daily.get("precipitation_sum", [])
    rprobs = daily.get("precipitation_probability_max", [])
    wspeeds = daily.get("wind_speed_10m_max", [])
    wgusts = daily.get("wind_gusts_10m_max", [])
    wdirs = daily.get("wind_direction_10m_dominant", [])

    # Show last 5 days of daily array (forecast_days=5 -> last 5 entries)
    start_idx = max(0, len(dates) - 5)
    for i in range(start_idx, len(dates)):
        days.append({
            "date": dates[i],
            "temp_max_c": tmaxs[i] if i < len(tmaxs) else None,
            "temp_min_c": tmins[i] if i < len(tmins) else None,
            "rain_mm": rains[i] if i < len(rains) else None,
            "rain_prob_pct": rprobs[i] if i < len(rprobs) else None,
            "wind_max_kmh": wspeeds[i] if i < len(wspeeds) else None,
            "wind_gust_kmh": wgusts[i] if i < len(wgusts) else None,
            "wind_dir_deg": wdirs[i] if i < len(wdirs) else None,
        })

    rain_next_48h = round(sum(float(x or 0.0) for x in rains[start_idx : start_idx + 2]), 1) if rains else 0.0
    return {
        "source": weather_payload.get("source", "external_api"),
        "status": weather_payload.get("status", "unknown"),
        "fetched_at": weather_payload.get("fetched_at"),
        "attribution": "Weather data by Open-Meteo.com",
        "attribution_url": "https://open-meteo.com/en/docs",
        "current": {
            "temp_c": cur.get("temperature_2m"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "precip_mm": cur.get("precipitation"),
            "wind_speed_kmh": cur.get("wind_speed_10m"),
            "wind_gusts_kmh": cur.get("wind_gusts_10m"),
            "wind_dir_deg": cur.get("wind_direction_10m"),
        },
        "forecast_5d": days,
        "rain_next_48h_mm": rain_next_48h,
    }


def evaluate_weather_risk(weather_payload: dict[str, Any], crop_id: str | None = None, threat_id: str | None = None) -> dict[str, Any]:
    """Evaluate applicable published/indicative or generic weather rule against observed 7d window."""
    kb = get_knowledge_store()
    kb.ensure_loaded()
    rules = kb.weather_rules.get("rules", [])

    if weather_payload.get("status") == "weather_unavailable" or not weather_payload.get("hourly", {}).get("time"):
        return {
            "weather_favourability": 0.35,
            "rule_id": "weather_unavailable",
            "rule_name": "Offline weather fallback",
            "validation_status": "weather_unavailable",
            "published_accuracy": "unavailable offline",
            "citation_url": "https://open-meteo.com/en/docs",
            "applicability_note": "Live Open-Meteo weather was unreachable; assuming cautious neutral weather score.",
            "attribution": "Weather data by Open-Meteo.com",
            "summary": {"humid_hours_7d": None, "wet_hours_7d": None, "rain_7d_mm": None, "mean_temp_c": None},
            "reason": None,
        }

    obs = _compute_observed_window(weather_payload["hourly"], window_hours=168)
    temps = [float(x) for x in obs["temperature_2m"] if x is not None]
    rhs = [float(x) for x in obs["relative_humidity_2m"] if x is not None]
    precips = [float(x) for x in obs["precipitation"] if x is not None]
    dewpts = [float(x) for x in obs["dew_point_2m"] if x is not None]
    times = obs["time"]

    mean_temp = round(sum(temps) / len(temps), 1) if temps else None
    rain_7d = round(sum(precips), 1) if precips else 0.0
    rh90_hours = sum(1 for r in rhs if r >= 90.0)
    rh80_hours = sum(1 for r in rhs if r >= 80.0)
    wet_hours = 0
    for t, r, p, td in zip(temps, rhs, precips, dewpts if dewpts else [0.0] * len(temps)):
        if r >= 90.0 or p > 0.1 or (dewpts and (t - td) <= 2.0):
            if 15.0 <= t <= 32.0:
                wet_hours += 1

    # Select rule: exact threat_id -> matching crop_id -> generic fallback
    chosen = None
    if threat_id:
        chosen = next((r for r in rules if r["threat_id"] == threat_id), None)
    if not chosen and crop_id:
        chosen = next((r for r in rules if crop_id in r.get("crop_ids", [])), None)
    if not chosen:
        chosen = next(r for r in rules if r["rule_id"] == "generic_foliar_disease_favourable")

    score = 0.25
    reason = None
    extra: dict[str, Any] = {}

    if chosen["rule_id"] == "indo_blightcast_potato_late_blight":
        blight = compute_indo_blightcast_p_days(temps, rhs, times)
        score = blight["score"]
        extra = blight
        if blight["triggered"]:
            reason = f"Indo-Blightcast 7-day P-days ({blight['p_days_7d']}) & night RH sum ({blight['night_rh_7d']}) exceeded thresholds"
        elif score >= 0.55:
            reason = f"Moderate night humidity for 7 days (night RH sum {blight['night_rh_7d']})"
    else:
        th = chosen.get("thresholds", {})
        tmin = float(th.get("temp_opt_min_c", th.get("temp_band_min_c", 15.0)))
        tmax = float(th.get("temp_opt_max_c", th.get("temp_band_max_c", 32.0)))
        rh_min = float(th.get("rh_min_pct", th.get("rh_wet_proxy_pct", 85.0)))
        opt_hours = sum(1 for t, r in zip(temps, rhs) if tmin <= t <= tmax and r >= rh_min)
        target_hours = float(th.get("wet_hours_7d_high", th.get("humid_hours_7d_high", th.get("high_risk_wet_hours_7d", 30))))
        hour_ratio = min(1.0, opt_hours / max(1.0, target_hours))
        rain_boost = 0.2 if rain_7d >= float(th.get("rain_7d_mm_min", 5.0)) else 0.0
        score = min(1.0, round(0.15 + 0.75 * hour_ratio + rain_boost, 3))
        if score >= 0.6:
            reason = f"Humid weather ({rh80_hours}h with RH>=80%, {rain_7d} mm rain in last 7 days)"
        elif wet_hours >= 12:
            reason = f"Extended leaf-wetness proxy ({wet_hours}h in last 7 days)"

    return {
        "weather_favourability": round(float(score), 3),
        "rule_id": chosen["rule_id"],
        "rule_name": chosen["rule_name"],
        "validation_status": chosen["validation_status"],
        "published_accuracy": chosen.get("published_accuracy", "generic, not validated"),
        "citation_url": chosen.get("citation_url", "https://open-meteo.com/en/docs"),
        "applicability_note": chosen.get("applicability_note", ""),
        "attribution": "Weather data by Open-Meteo.com",
        "summary": {
            "mean_temp_c": mean_temp,
            "rain_7d_mm": rain_7d,
            "rh80_hours_7d": rh80_hours,
            "rh90_hours_7d": rh90_hours,
            "wet_hours_7d": wet_hours,
            **extra,
        },
        "reason": reason,
    }


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))
