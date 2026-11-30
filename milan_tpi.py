from __future__ import annotations

import io
import json
import math
import re
from collections import Counter
from typing import Any

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point, shape

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_HEADERS = {
    "Accept": "application/json",
    "Content-Type": "text/plain",
    "User-Agent": "MilanThirdPlaceIndex/0.1 (Streamlit research prototype)",
    "Referer": "http://localhost:8501/",
}
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "MilanThirdPlaceIndex/0.1 (Streamlit research prototype)",
    "Referer": "http://localhost:8501/",
}

CATEGORY_TAGS: dict[str, dict[str, tuple[str, ...]]] = {
    "Traditional (Food & Beverage)": {
        "amenity": (
            "cafe",
            "ice_cream",
            "restaurant",
            "food_court",
            "bar",
            "pub",
            "biergarten",
        ),
        "shop": ("coffee",),
    },
    "Traditional (Retail & Services)": {
        "shop": ("hairdresser", "beauty", "books"),
        "amenity": ("marketplace",),
    },
    "Community Spaces": {
        "amenity": (
            "library",
            "community_centre",
            "social_facility",
            "place_of_worship",
        ),
        "place": ("square",),
        "leisure": ("park", "plaza", "garden", "community_garden"),
        "landuse": ("village_green",),
    },
    "Cultural Venues": {
        "amenity": ("theatre", "cinema", "arts_centre"),
    },
    "Modern Third Places": {
        "shop": ("mall", "department_store"),
        "leisure": (
            "fitness_centre",
            "sports_centre",
            "amusement_arcade",
            "bowling_alley",
            "escape_game",
        ),
        "amenity": ("gym", "coworking_space", "hackerspace", "game_cafe"),
        "craft": ("workshop",),
    },
}

ACTIVITY_LABELS = {
    ("amenity", "cafe"): "Cafes",
    ("shop", "coffee"): "Coffee Shops",
    ("amenity", "ice_cream"): "Ice Cream",
    ("amenity", "restaurant"): "Restaurants",
    ("amenity", "food_court"): "Food Courts",
    ("amenity", "bar"): "Bars",
    ("amenity", "pub"): "Pubs",
    ("amenity", "biergarten"): "Beer Gardens",
    ("shop", "hairdresser"): "Hair Salons",
    ("shop", "beauty"): "Beauty Shops",
    ("shop", "books"): "Bookstores",
    ("amenity", "marketplace"): "Marketplaces",
    ("amenity", "library"): "Libraries",
    ("amenity", "community_centre"): "Community Centers",
    ("amenity", "social_facility"): "Social Facilities",
    ("amenity", "place_of_worship"): "Places of Worship",
    ("leisure", "park"): "Parks",
    ("place", "square"): "Public Squares",
    ("leisure", "plaza"): "Plazas",
    ("leisure", "garden"): "Gardens",
    ("landuse", "village_green"): "Village Greens",
    ("leisure", "community_garden"): "Community Gardens",
    ("amenity", "theatre"): "Theaters",
    ("amenity", "cinema"): "Cinemas",
    ("amenity", "arts_centre"): "Arts Centers",
    ("shop", "mall"): "Shopping Malls",
    ("shop", "department_store"): "Department Stores",
    ("leisure", "fitness_centre"): "Fitness Centers",
    ("leisure", "sports_centre"): "Sports Centers",
    ("amenity", "gym"): "Gyms",
    ("amenity", "coworking_space"): "Coworking Spaces",
    ("amenity", "hackerspace"): "Hackerspaces",
    ("craft", "workshop"): "Craft Workshops",
    ("leisure", "amusement_arcade"): "Amusement Arcades",
    ("amenity", "game_cafe"): "Game Cafes",
    ("leisure", "bowling_alley"): "Bowling Alleys",
    ("leisure", "escape_game"): "Escape Rooms",
}


def normalize_identifier(value: Any) -> str | None:
    """Normalize integer-like IDs consistently across GeoJSON and tabular data."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    try:
        numeric_value = float(text)
    except ValueError:
        return text or None
    if math.isfinite(numeric_value) and numeric_value.is_integer():
        return str(int(numeric_value))
    return text or None


def load_sections(geojson_text: str, id_column: str) -> gpd.GeoDataFrame:
    """Load WGS84 neighborhood polygons and normalize their identifier."""
    data = json.loads(geojson_text)
    if data.get("type") != "FeatureCollection":
        raise ValueError("Expected a GeoJSON FeatureCollection of neighborhood polygons.")

    records: list[dict[str, Any]] = []
    for feature in data.get("features", []):
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry")
        section_id = normalize_identifier(properties.get(id_column))
        if not geometry or section_id is None:
            continue
        records.append(
            {
                **properties,
                "section_id": section_id,
                "geometry": shape(geometry),
            }
        )

    if not records:
        raise ValueError(f"No polygon features with an '{id_column}' property found.")

    sections = gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:4326")
    sections = sections[
        sections.geometry.notna()
        & ~sections.geometry.is_empty
        & sections.geometry.geom_type.isin(("Polygon", "MultiPolygon"))
    ].copy()
    if sections.empty:
        raise ValueError("The GeoJSON contains no usable polygon geometries.")
    if sections["section_id"].duplicated().any():
        raise ValueError("The selected section identifier must be unique.")

    bounds = sections.total_bounds
    if (bounds[0] < -180 or bounds[2] > 180 or bounds[1] < -90 or bounds[3] > 90):
        raise ValueError(
            "Coordinates must be longitude/latitude (EPSG:4326). "
            "Reproject the layer before exporting it as GeoJSON."
        )
    return sections.reset_index(drop=True)


def load_neighborhood_stats(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Select the latest valid NIL population statistics and normalize its IDs."""
    stats = pd.DataFrame(records)
    required = {"Anno", "NIL", "Totale", "Uomini", "Donne", "Minori", "Stranieri", "65 e +"}
    missing = required.difference(stats.columns)
    if missing:
        raise ValueError(
            "Neighborhood statistics are missing required columns: "
            + ", ".join(sorted(missing))
        )

    stats["year"] = pd.to_numeric(stats["Anno"], errors="coerce")
    stats["section_id"] = stats["NIL"].map(normalize_identifier)
    stats = stats[stats["section_id"].notna() & stats["year"].notna()].copy()
    if stats.empty:
        raise ValueError("No statistics rows with a valid year and NIL identifier.")

    latest_year = int(stats["year"].max())
    stats = stats[stats["year"] == latest_year].copy()
    stats = stats[
        ["section_id", "year", "Totale", "Uomini", "Donne", "Minori", "Stranieri", "65 e +"]
    ].rename(
        columns={
            "year": "population_year",
            "Totale": "population",
            "Uomini": "men",
            "Donne": "women",
            "Minori": "minors",
            "Stranieri": "foreign_residents",
            "65 e +": "age_65_plus",
        }
    )
    if stats["section_id"].duplicated().any():
        raise ValueError("The latest statistics contain duplicate NIL identifiers.")
    for column in stats.columns.difference(["section_id"]):
        stats[column] = pd.to_numeric(stats[column], errors="coerce")
    return stats


def build_overpass_query(
    bounds: tuple[float, float, float, float], categories: list[str]
) -> str:
    """Build a bounded Overpass query for the selected OSM tag groups."""
    south, west, north, east = bounds
    if not categories:
        raise ValueError("Select at least one third-place category.")

    selectors: list[str] = []
    for category in categories:
        for key, values in CATEGORY_TAGS[category].items():
            regex = "|".join(re.escape(value) for value in values)
            selectors.append(
                f'nwr["{key}"~"^({regex})$"]({south},{west},{north},{east});'
            )

    return "[out:json][timeout:180];(" + "".join(selectors) + ");out center tags;"


def build_city_overpass_query(relation_id: int, categories: list[str]) -> str:
    """Build an Overpass query scoped to one resolved administrative relation."""
    if relation_id <= 0:
        raise ValueError("The OSM relation identifier must be positive.")
    if not categories:
        raise ValueError("Select at least one third-place category.")

    selectors: list[str] = []
    for category in categories:
        for key, values in CATEGORY_TAGS[category].items():
            regex = "|".join(re.escape(value) for value in values)
            selectors.append(
                f'nwr["{key}"~"^({regex})$"](area.cityArea);'
            )
    return (
        f"[out:json][timeout:180];rel({relation_id});"
        "map_to_area->.cityArea;("
        + "".join(selectors)
        + ");out center tags;"
    )


def resolve_city_relation(city_name: str, country: str, search_name: str) -> int:
    """Resolve a city to an OSM administrative relation via Nominatim."""
    response = requests.get(
        NOMINATIM_URL,
        params={
            "city": search_name,
            "country": country,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": 5,
        },
        headers=NOMINATIM_HEADERS,
        timeout=30,
    )
    response.raise_for_status()
    results = response.json()
    relations = [
        result
        for result in results
        if result.get("osm_type") == "relation" and result.get("osm_id")
    ]
    administrative = [
        result
        for result in relations
        if result.get("category") == "boundary"
        or result.get("class") == "boundary"
        or result.get("type") == "administrative"
    ]
    candidates = administrative or relations
    if not candidates:
        raise ValueError(
            f"Nominatim did not find an OSM administrative relation for "
            f"{city_name}, {country}. Try a different city spelling or upload "
            "a saved benchmark dataset."
        )
    return int(candidates[0]["osm_id"])


def _request_overpass(query: str, endpoint: str) -> dict[str, Any]:
    response = requests.post(
        endpoint,
        data=query,
        headers=OVERPASS_HEADERS,
        timeout=210,
    )
    if response.status_code >= 400:
        detail = " ".join(response.text.split())[:400]
        if response.status_code == 406:
            message = (
                "Overpass rejected the request (HTTP 406). The request now includes "
                "an identifying User-Agent and JSON Accept header."
            )
        elif response.status_code in {429, 502, 503, 504}:
            message = (
                f"Overpass is temporarily busy or rate-limiting requests "
                f"(HTTP {response.status_code}). Wait a little before trying again."
            )
        else:
            message = f"Overpass returned HTTP {response.status_code}."
        if detail:
            message += f" Server response: {detail}"
        raise requests.HTTPError(message, response=response)
    response.raise_for_status()
    return response.json()


def _parse_places(
    payload: dict[str, Any], categories: list[str]
) -> list[dict[str, Any]]:
    """Normalize matching OSM objects and select one deterministic activity tag."""
    selected_tags = [
        (category, key, value)
        for category, tag_groups in CATEGORY_TAGS.items()
        if category in categories
        for key, values in tag_groups.items()
        for value in values
    ]
    places: list[dict[str, Any]] = []
    for element in payload.get("elements", []):
        tags = element.get("tags", {})
        match = next(
            (
                (category, key, value)
                for category, key, value in selected_tags
                if tags.get(key) == value
            ),
            None,
        )
        if match is None:
            continue
        category, key, value = match
        location = (
            element
            if "lat" in element and "lon" in element
            else element.get("center", {})
        )
        if "lat" not in location or "lon" not in location:
            continue

        places.append(
            {
                "osm_id": f"{element.get('type', 'unknown')}/{element.get('id')}",
                "name": tags.get("name", "Unnamed OSM place"),
                "category": category,
                "activity": ACTIVITY_LABELS[(key, value)],
                "osm_tag": f"{key}={value}",
                "longitude": float(location["lon"]),
                "latitude": float(location["lat"]),
            }
        )
    return places


def fetch_places_in_city(
    relation_id: int,
    categories: list[str],
    endpoint: str = OVERPASS_URL,
) -> list[dict[str, Any]]:
    """Fetch third places from a single OSM administrative city area."""
    query = build_city_overpass_query(relation_id, categories)
    return _parse_places(_request_overpass(query, endpoint), categories)


def fetch_places(
    bounds: tuple[float, float, float, float],
    categories: list[str],
    endpoint: str = OVERPASS_URL,
) -> list[dict[str, Any]]:
    """Fetch matching OSM objects from Overpass and normalize them to points."""
    query = build_overpass_query(bounds, categories)
    return _parse_places(_request_overpass(query, endpoint), categories)


def load_places_file(filename: str, content: bytes) -> list[dict[str, Any]]:
    """Load previously exported place records from the app's CSV or JSON format."""
    suffix = filename.lower().rsplit(".", maxsplit=1)[-1]
    if suffix == "csv":
        try:
            records = pd.read_csv(io.BytesIO(content)).to_dict(orient="records")
        except pd.errors.EmptyDataError as error:
            raise ValueError("The uploaded places CSV is empty.") from error
    elif suffix == "json":
        try:
            payload = json.loads(content.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("The uploaded places JSON is invalid.") from error
        records = payload.get("places") if isinstance(payload, dict) else payload
        if not isinstance(records, list):
            raise ValueError("The JSON must contain a list of places.")
    else:
        raise ValueError("Upload a saved places file in CSV or JSON format.")

    if not records:
        raise ValueError("The uploaded file contains no place records.")

    places: list[dict[str, Any]] = []
    for row_number, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise ValueError(f"Place record {row_number} must be an object.")
        try:
            raw_osm_id = record["osm_id"]
            if raw_osm_id is None or pd.isna(raw_osm_id):
                raise ValueError("Missing OSM ID.")
            osm_id = str(raw_osm_id).strip()
            category = str(record["category"]).strip()
            longitude = float(record["longitude"])
            latitude = float(record["latitude"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                f"Place record {row_number} needs osm_id, category, longitude, and latitude."
            ) from error
        if not osm_id or category not in CATEGORY_TAGS:
            raise ValueError(f"Place record {row_number} has an invalid ID or category.")
        if (
            not math.isfinite(longitude)
            or not math.isfinite(latitude)
            or not -180 <= longitude <= 180
            or not -90 <= latitude <= 90
        ):
            raise ValueError(f"Place record {row_number} has invalid coordinates.")

        name = record.get("name", "Unnamed OSM place")
        if name is None or pd.isna(name):
            name = "Unnamed OSM place"
        activity = record.get("activity", "Unknown activity")
        osm_tag = record.get("osm_tag", "unknown")
        place = {
            "osm_id": osm_id,
            "name": str(name),
            "category": category,
            "activity": str(activity),
            "osm_tag": str(osm_tag),
            "longitude": longitude,
            "latitude": latitude,
        }
        if record.get("city") is not None and not pd.isna(record["city"]):
            place["city"] = str(record["city"])
        places.append(place)
    return places


def load_city_benchmark_file(content: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load a saved city benchmark archive for offline comparison."""
    try:
        payload = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("The uploaded city benchmark JSON is invalid.") from error
    if not isinstance(payload, dict) or payload.get("format") != "milan-city-benchmark-v1":
        raise ValueError("This is not a supported Milan city benchmark archive.")

    cities = payload.get("cities")
    raw_places = payload.get("places")
    if not isinstance(cities, list) or not cities or not isinstance(raw_places, list):
        raise ValueError("The archive must contain city metadata and place records.")
    for row_number, city in enumerate(cities, start=1):
        if not isinstance(city, dict) or not all(
            field in city for field in ("city", "country", "population", "comparison_groups")
        ):
            raise ValueError(f"City metadata row {row_number} is incomplete.")
        if int(city["population"]) <= 0:
            raise ValueError(f"City metadata row {row_number} has invalid population.")

    places = load_places_file(
        "places.json", json.dumps(raw_places, ensure_ascii=False).encode("utf-8")
    ) if raw_places else []
    city_names = {str(city["city"]) for city in cities}
    if any(place.get("city") not in city_names for place in places):
        raise ValueError("Every saved place must reference a city in the archive.")
    return cities, places


def summarize_city_benchmarks(
    cities: list[dict[str, Any]], places: list[dict[str, Any]]
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build overall, category, and individual-activity tables for selected cities."""
    if len(cities) < 2:
        raise ValueError("Select at least two cities to calculate a comparison index.")

    summary_rows: list[dict[str, Any]] = []
    category_rows: list[dict[str, Any]] = []
    activity_rows: list[dict[str, Any]] = []
    for city in cities:
        name = str(city["city"])
        city_places = [place for place in places if place.get("city") == name]
        category_counts = Counter(place["category"] for place in city_places)
        activity_counts = Counter(place.get("activity", "Unknown activity") for place in city_places)
        population = int(city["population"])
        total_places = len(city_places)
        summary_rows.append(
            {
                "city": name,
                "country": city["country"],
                "comparison_groups": city["comparison_groups"],
                "population": population,
                "total_places": total_places,
                "places_per_1000_residents": total_places / population * 1000,
            }
        )
        category_rows.append(
            {
                "city": name,
                **{category: category_counts[category] for category in CATEGORY_TAGS},
            }
        )
        activity_rows.append(
            {
                "city": name,
                **{
                    activity: activity_counts[activity]
                    for activity in ACTIVITY_LABELS.values()
                },
                "Unknown activity": activity_counts["Unknown activity"],
            }
        )

    summary = pd.DataFrame(summary_rows)
    summary["overall_index"] = (
        summary["places_per_1000_residents"].rank(method="average", pct=True) * 100
    ).round(1)
    summary["places_per_1000_residents"] = summary["places_per_1000_residents"].round(2)
    return summary, pd.DataFrame(category_rows), pd.DataFrame(activity_rows)


def score_sections(
    sections: gpd.GeoDataFrame, places: list[dict[str, Any]]
) -> tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """Count in-boundary venues per section and calculate percentile scores."""
    result = sections.copy()
    result["total_places"] = 0
    for category in CATEGORY_TAGS:
        result[category] = 0

    if places:
        points = gpd.GeoDataFrame(
            places,
            geometry=[Point(place["longitude"], place["latitude"]) for place in places],
            crs="EPSG:4326",
        )
        matched = gpd.sjoin(
            points,
            sections[["section_id", "geometry"]],
            how="inner",
            predicate="within",
        )
        if not matched.empty:
            counts = (
                matched.groupby(["section_id", "category"])
                .size()
                .unstack(fill_value=0)
            )
            for category in CATEGORY_TAGS:
                if category in counts.columns:
                    section_counts = counts[category]
                    result[category] = (
                        result["section_id"].map(section_counts).fillna(0).astype(int)
                    )
            result["total_places"] = result[list(CATEGORY_TAGS)].sum(axis=1)

    result["third_place_percentile"] = (
        result["total_places"].rank(method="average", pct=True) * 100
    ).round(1)
    projected = result.to_crs("EPSG:32632")
    result["area_km2"] = (projected.geometry.area / 1_000_000).round(3)
    result["places_per_km2"] = (
        result["total_places"] / result["area_km2"].replace(0, pd.NA)
    ).fillna(0).round(2)

    export_places = pd.DataFrame(places)
    return result, export_places


def overpass_bounds(sections: gpd.GeoDataFrame) -> tuple[float, float, float, float]:
    """Return Overpass bounds in south, west, north, east order."""
    west, south, east, north = sections.total_bounds
    return south, west, north, east


def map_features(
    sections: gpd.GeoDataFrame, metric: str
) -> tuple[dict[str, Any], float, float]:
    """Prepare GeoJSON features with a simple score-based fill color."""
    frame = sections.copy()
    values = frame[metric].astype(float)
    minimum, maximum = float(values.min()), float(values.max())
    span = maximum - minimum
    colors = []
    for value in values:
        ratio = (value - minimum) / span if span else 0.5
        colors.append(
            [
                round(238 - 180 * ratio),
                round(245 - 90 * ratio),
                round(255 - 5 * ratio),
                190,
            ]
        )
    frame["fill_color"] = colors
    west, south, east, north = frame.total_bounds
    return json.loads(frame.to_json()), (south + north) / 2, (west + east) / 2


def category_counts() -> dict[str, int]:
    """Return the number of OSM tag values queried in each group."""
    return {
        category: sum(len(values) for values in tag_groups.values())
        for category, tag_groups in CATEGORY_TAGS.items()
    }
