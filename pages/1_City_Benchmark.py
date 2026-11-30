from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

from milan_tpi import (
    CATEGORY_TAGS,
    fetch_places_in_city,
    load_city_benchmark_file,
    resolve_city_relation,
    summarize_city_benchmarks,
)
from ui import render_footer

PROJECT_DIR = Path(__file__).resolve().parents[1]
DATASET_DIR = PROJECT_DIR / "dataset"
POPULATIONS_FILE = DATASET_DIR / "city_populations.csv"
MAX_CITIES_PER_FETCH = 5

st.set_page_config(page_title="City Benchmark | Milan Third Place Index", layout="wide")
st.title("Third-place city benchmark")
st.caption(
    "Compare overall mapped places, a population-adjusted index, population, "
    "category counts, and individual OSM activity types."
)
st.warning(
    "Population figures are the user-provided values in the CSV. Some describe "
    "municipal populations while others may describe wider urban areas; OSM "
    "administrative boundaries may not match those population geographies. "
    "Treat per-capita comparisons as exploratory."
)


@st.cache_data(ttl=30 * 24 * 60 * 60, show_spinner=False)
def cached_city_relation(city: str, country: str, search_name: str) -> int:
    return resolve_city_relation(city, country, search_name)


@st.cache_data(ttl=6 * 60 * 60, show_spinner=False)
def cached_city_places(relation_id: int, categories: tuple[str, ...]) -> list[dict]:
    return fetch_places_in_city(relation_id, list(categories))


try:
    population_data = pd.read_csv(POPULATIONS_FILE)
    required_columns = {
        "city",
        "country",
        "osm_country",
        "comparison_groups",
        "population",
        "osm_search_name",
    }
    if not required_columns.issubset(population_data.columns):
        raise ValueError(
            "The population CSV needs city, country, comparison_groups, population, "
            "and osm_search_name columns."
        )
    population_data["population"] = pd.to_numeric(
        population_data["population"], errors="raise"
    )
except (OSError, pd.errors.ParserError, ValueError) as error:
    st.error(f"Could not load {POPULATIONS_FILE.name}: {error}")
    render_footer()
    st.stop()

uploaded_archive = st.sidebar.file_uploader(
    "Upload a saved city benchmark (JSON)",
    type=("json",),
)
archive_cities = None
archive_places = None
if uploaded_archive is not None:
    try:
        archive_cities, archive_places = load_city_benchmark_file(
            uploaded_archive.getvalue()
        )
        st.sidebar.caption(
            f"Loaded saved records for {len(archive_cities)} cities."
        )
    except ValueError as error:
        st.sidebar.error(f"Could not read the benchmark archive: {error}")

if archive_cities is not None:
    available_cities = archive_cities
else:
    available_cities = population_data.to_dict(orient="records")

all_groups = sorted(
    {
        group.strip()
        for city in available_cities
        for group in str(city["comparison_groups"]).split(";")
        if group.strip()
    }
)
with st.sidebar:
    selected_groups = st.multiselect(
        "Population list",
        options=all_groups,
        default=all_groups,
    )

group_cities = [
    city
    for city in available_cities
    if set(str(city["comparison_groups"]).split(";")) & set(selected_groups)
]
city_names = [str(city["city"]) for city in group_cities]
default_cities = [
    city for city in ("Milano", "Roma") if city in city_names
]
if len(default_cities) < 2:
    default_cities = city_names[:2]

with st.sidebar:
    selected_city_names = st.multiselect(
        "Cities to compare",
        options=city_names,
        default=default_cities,
    )
    selected_categories = st.multiselect(
        "Third-place categories",
        options=list(CATEGORY_TAGS),
        default=list(CATEGORY_TAGS),
    )

if archive_cities is None:
    fetch_disabled = (
        len(selected_city_names) < 2
        or len(selected_city_names) > MAX_CITIES_PER_FETCH
        or not selected_categories
    )
    if len(selected_city_names) > MAX_CITIES_PER_FETCH:
        st.sidebar.warning(
            f"Fetch at most {MAX_CITIES_PER_FETCH} cities at a time to limit load "
            "on the public geocoding and Overpass services."
        )
    if st.sidebar.button(
        "Fetch selected cities",
        type="primary",
        disabled=fetch_disabled,
    ):
        selected_city_rows = [
            city for city in group_cities if str(city["city"]) in selected_city_names
        ]
        fetched_cities = []
        fetched_places = []
        categories_key = tuple(selected_categories)
        with st.spinner(
            "Resolving city boundaries and querying OpenStreetMap. "
            "Requests are spaced to respect public-service limits..."
        ):
            for index, city in enumerate(selected_city_rows):
                if index:
                    time.sleep(1.1)
                try:
                    relation_id = cached_city_relation(
                        str(city["city"]),
                        str(city["osm_country"]),
                        str(city["osm_search_name"]),
                    )
                    places = cached_city_places(relation_id, categories_key)
                except requests.RequestException as error:
                    st.error(f"{city['city']}: OSM request failed: {error}")
                    break
                except ValueError as error:
                    st.warning(f"{city['city']}: {error}")
                    continue

                city_row = dict(city)
                city_row["osm_relation_id"] = relation_id
                fetched_cities.append(city_row)
                for place in places:
                    fetched_places.append({**place, "city": str(city["city"])})

        if len(fetched_cities) >= 2:
            st.session_state["city_benchmark"] = {
                "cities": fetched_cities,
                "places": fetched_places,
                "categories": list(selected_categories),
            }
        elif fetched_cities:
            st.warning("Only one city was retrieved; compare at least two cities.")
        else:
            st.error("No city data was retrieved. Try again later or upload a saved archive.")
else:
    st.info("Using the uploaded archive; no OSM request will be made.")

if archive_cities is not None:
    benchmark_cities = archive_cities
    benchmark_places = archive_places or []
elif "city_benchmark" in st.session_state:
    benchmark_data = st.session_state["city_benchmark"]
    benchmark_cities = benchmark_data["cities"]
    benchmark_places = benchmark_data["places"]
else:
    benchmark_cities = []
    benchmark_places = []

chosen_cities = [
    city
    for city in benchmark_cities
    if str(city["city"]) in selected_city_names
]
chosen_places = [
    place
    for place in benchmark_places
    if place.get("city") in {str(city["city"]) for city in chosen_cities}
]

if len(chosen_cities) < 2:
    st.info(
        "Choose at least two cities and fetch their OSM places, or upload a saved "
        "city benchmark archive."
    )
    render_footer()
    st.stop()

summary, category_counts, activity_counts = summarize_city_benchmarks(
    chosen_cities, chosen_places
)

metric_columns = st.columns(4)
metric_columns[0].metric("Cities compared", len(summary))
metric_columns[1].metric("Mapped OSM places", f"{int(summary['total_places'].sum()):,}")
metric_columns[2].metric(
    "Highest places / 1,000",
    f"{summary['places_per_1000_residents'].max():.2f}",
)
metric_columns[3].metric(
    "Highest benchmark index",
    f"{summary['overall_index'].max():.1f}",
)

st.caption(
    "Overall index = percentile rank of places per 1,000 residents among the "
    "currently selected cities. It changes when the comparison set changes; it is "
    "not the US Third Place Index score."
)
st.subheader("Overall comparison")
st.dataframe(
    summary.sort_values("overall_index", ascending=False),
    width="stretch",
    hide_index=True,
)
st.bar_chart(summary.set_index("city")[["overall_index"]])

category_tab, activity_tab = st.tabs(["Categories", "Individual activities"])
with category_tab:
    st.dataframe(category_counts, width="stretch", hide_index=True)
with activity_tab:
    st.dataframe(activity_counts, width="stretch", hide_index=True)

download_col1, download_col2, download_col3 = st.columns(3)
download_col1.download_button(
    "Download overall comparison",
    summary.to_csv(index=False).encode("utf-8"),
    file_name="city_benchmark_overall.csv",
    mime="text/csv",
)
download_col2.download_button(
    "Download category counts",
    category_counts.to_csv(index=False).encode("utf-8"),
    file_name="city_benchmark_categories.csv",
    mime="text/csv",
)
download_col3.download_button(
    "Download activity counts",
    activity_counts.to_csv(index=False).encode("utf-8"),
    file_name="city_benchmark_activities.csv",
    mime="text/csv",
)

archive_payload = {
    "format": "milan-city-benchmark-v1",
    "created_at": datetime.now().astimezone().isoformat(),
    "source": "OpenStreetMap via Nominatim and Overpass API",
    "attribution": "© OpenStreetMap contributors, ODbL",
    "cities": benchmark_cities,
    "places": benchmark_places,
}
archive_json = json.dumps(archive_payload, ensure_ascii=False, indent=2).encode("utf-8")
st.download_button(
    "Download reusable city benchmark data (JSON)",
    archive_json,
    file_name="milan_city_benchmark.json",
    mime="application/json",
)

if st.button("Save city benchmark data to dataset/"):
    saved_at = datetime.now().astimezone()
    saved_file = DATASET_DIR / f"city_benchmark_{saved_at:%Y%m%d_%H%M%S_%f}.json"
    try:
        saved_file.write_bytes(archive_json)
    except OSError as error:
        st.error(f"Could not save benchmark data to {saved_file}: {error}")
    else:
        st.success(f"Saved city benchmark data to {saved_file}.")

render_footer()
