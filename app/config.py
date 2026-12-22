"""Configuration constants and environment settings for Twiggy Genie."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "twiggy_genie_v1"
DB_PATH = Path(os.environ.get("TWIGGY_DB_PATH", str(BASE_DIR / "twiggy.db")))
STATIC_DIR = BASE_DIR / "static"

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

HIGH_VALUE_THRESHOLD_INR = 2000
CONFIRMATION_TTL_SECONDS = 600  # 10 minutes

# Approximate city center coordinates for default user addresses
CITY_COORDS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}

ORDER_STATUS_FLOW = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]

# Seconds between simulated status transitions
SIMULATOR_STEP_SECONDS = float(os.environ.get("SIMULATOR_STEP_SECONDS", "8.0"))
