"""Synthetic geography helpers (no paid mapping APIs required)."""

from __future__ import annotations

import math
import random
from decimal import Decimal

CITY_COORDINATES: dict[str, tuple[float, float]] = {
    "Riyadh": (24.7136, 46.6753),
    "Jeddah": (21.4858, 39.1925),
    "Dammam": (26.4207, 50.0888),
    "Mecca": (21.3891, 39.8579),
    "Medina": (24.5247, 39.5692),
    "Khobar": (26.2172, 50.1971),
    "Abha": (18.2164, 42.5053),
    "Tabuk": (28.3838, 36.5550),
}


def jittered_coordinates(city: str, rng: random.Random | None = None, radius_deg: float = 0.12) -> tuple[Decimal, Decimal]:
    base_lat, base_lon = CITY_COORDINATES.get(city, CITY_COORDINATES["Riyadh"])
    generator = rng or random
    lat = base_lat + generator.uniform(-radius_deg, radius_deg)
    lon = base_lon + generator.uniform(-radius_deg, radius_deg)
    return Decimal(f"{lat:.6f}"), Decimal(f"{lon:.6f}")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))
