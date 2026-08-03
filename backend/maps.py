# services/maps.py
"""
Location, navigation and nearby-places services.
Uses Google Maps APIs. Falls back gracefully when no key is set.
"""
import httpx
from config import cfg

GMAPS_BASE = "https://maps.googleapis.com/maps/api"


async def reverse_geocode(lat: float, lng: float) -> str:
    """Convert coordinates to a human-readable address."""
    if not cfg.GOOGLE_MAPS_API_KEY:
        return await _nominatim_reverse_geocode(lat, lng)

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{GMAPS_BASE}/geocode/json",
            params={"latlng": f"{lat},{lng}", "key": cfg.GOOGLE_MAPS_API_KEY},
            timeout=8.0,
        )
        data = resp.json()

    if data.get("results"):
        return data["results"][0]["formatted_address"]
    return await _nominatim_reverse_geocode(lat, lng)  # fallback if Google fails


async def _nominatim_reverse_geocode(lat: float, lng: float) -> str:
    """
    Free reverse geocoding via OpenStreetMap Nominatim.
    No API key needed. Returns real street name, neighborhood, city.
    """
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={"lat": lat, "lon": lng, "format": "json", "addressdetails": 1},
                headers={"User-Agent": "VisionAid/1.0"},
                timeout=8.0,
            )
            data = resp.json()

        addr = data.get("address", {})

        # Build address from most specific → least specific
        # Nominatim field priority for Tunisia and similar countries:
        parts = []

        # Street level
        if addr.get("road"):
            parts.append(addr["road"])

        # Neighborhood / quarter (most specific area name e.g. "Aouina", "El Menzah")
        for field in ("quarter", "neighbourhood", "suburb", "hamlet"):
            if addr.get(field):
                parts.append(addr[field])
                break  # only add one neighborhood label

        # District / delegation level (e.g. "Ariana Soghra", "La Marsa")
        for field in ("city_district", "municipality", "village", "town"):
            if addr.get(field):
                parts.append(addr[field])
                break

        # Governorate / state (e.g. "Ariana", "Tunis", "Ben Arous")
        if addr.get("state"):
            parts.append(addr["state"])

        # Only add broad city if nothing more specific was found
        if not parts and addr.get("city"):
            parts.append(addr["city"])

        if parts:
            return ", ".join(parts)

        # Last resort: Nominatim's own display_name (already human readable)
        return data.get("display_name", f"{lat:.4f}, {lng:.4f}")

    except Exception:
        return f"{lat:.4f}, {lng:.4f}"




async def get_directions(
    origin_lat: float,
    origin_lng: float,
    destination: str,
    mode: str = "walking",
) -> dict:
    """
    Returns a dict with:
      steps: list of {instruction, distance, duration}
      total_distance: str
      total_duration: str
      summary: one-sentence spoken summary
    """
    if not cfg.GOOGLE_MAPS_API_KEY:
        return _mock_directions(destination)

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{GMAPS_BASE}/directions/json",
            params={
                "origin": f"{origin_lat},{origin_lng}",
                "destination": destination,
                "mode": mode,
                "key": cfg.GOOGLE_MAPS_API_KEY,
            },
            timeout=10.0,
        )
        data = resp.json()

    if not data.get("routes"):
        return {"error": f"No route found to {destination}"}

    leg = data["routes"][0]["legs"][0]
    steps = [
        {
            "instruction": _strip_html(s["html_instructions"]),
            "distance":    s["distance"]["text"],
            "duration":    s["duration"]["text"],
        }
        for s in leg["steps"]
    ]
    total_dist = leg["distance"]["text"]
    total_dur  = leg["duration"]["text"]

    return {
        "steps": steps,
        "total_distance": total_dist,
        "total_duration": total_dur,
        "summary": (
            f"Route to {destination} found. "
            f"{len(steps)} steps, {total_dist}, about {total_dur} on foot. "
            f"First step: {steps[0]['instruction']}."
        ),
    }


async def search_nearby(
    lat: float,
    lng: float,
    query: str,
    radius: int = 1000,
) -> list[dict]:
    """Search for nearby places (pharmacy, café, hospital…)."""
    if not cfg.GOOGLE_MAPS_API_KEY:
        return _mock_nearby(query)

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{GMAPS_BASE}/place/nearbysearch/json",
            params={
                "location": f"{lat},{lng}",
                "radius": radius,
                "keyword": query,
                "key": cfg.GOOGLE_MAPS_API_KEY,
            },
            timeout=10.0,
        )
        data = resp.json()

    places = []
    for p in data.get("results", [])[:5]:
        places.append({
            "name":    p["name"],
            "address": p.get("vicinity", ""),
            "rating":  p.get("rating", "N/A"),
            "open":    p.get("opening_hours", {}).get("open_now", None),
            "lat":     p["geometry"]["location"]["lat"],
            "lng":     p["geometry"]["location"]["lng"],
        })
    return places


async def get_weather(lat: float, lng: float) -> str:
    """Return a spoken weather summary."""
    if not cfg.OPENWEATHER_API_KEY:
        return "Weather information is not available right now."

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "lat": lat,
                "lon": lng,
                "appid": cfg.OPENWEATHER_API_KEY,
                "units": "metric",
            },
            timeout=8.0,
        )
        data = resp.json()

    desc    = data["weather"][0]["description"]
    temp    = round(data["main"]["temp"])
    feels   = round(data["main"]["feels_like"])
    city    = data.get("name", "your location")
    wind    = round(data.get("wind", {}).get("speed", 0) * 3.6)  # m/s → km/h

    return (
        f"In {city}, it is currently {temp}°C and {desc}. "
        f"It feels like {feels}°C with wind at {wind} kilometers per hour."
    )


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _strip_html(text: str) -> str:
    import re
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _mock_directions(destination: str) -> dict:
    steps = [
        {"instruction": "Head north on Rue Didouche Mourad", "distance": "50 m", "duration": "1 min"},
        {"instruction": "Turn right onto Boulevard Mohamed Khemisti",  "distance": "200 m", "duration": "3 mins"},
        {"instruction": f"Your destination, {destination}, is on the left", "distance": "0 m", "duration": "0 mins"},
    ]
    return {
        "steps": steps,
        "total_distance": "250 m",
        "total_duration": "4 mins",
        "summary": (
            f"Route to {destination} found. 3 steps, 250 meters, about 4 minutes on foot. "
            f"First step: Head north on Rue Didouche Mourad."
        ),
    }


def _mock_nearby(query: str) -> list[dict]:
    return [
        {
            "name": f"Demo {query.title()} 1",
            "address": "123 Nearby Street",
            "rating": 4.2,
            "open": True,
            "lat": 36.74,
            "lng": 3.09,
        },
        {
            "name": f"Demo {query.title()} 2",
            "address": "456 Close Avenue",
            "rating": 3.8,
            "open": False,
            "lat": 36.735,
            "lng": 3.088,
        },
    ]
