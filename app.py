from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pydeck as pdk
import requests
import streamlit as st

from milan_tpi import (
    CATEGORY_TAGS,
    fetch_places,
    load_places_file,
    load_neighborhood_stats,
    load_sections,
    map_features,
    overpass_bounds,
    score_sections,
)
from ui import render_footer

DATASET_DIR = Path(__file__).parent / "dataset"
BOUNDARY_FILE = DATASET_DIR / "nil.geojson"
STATISTICS_FILE = DATASET_DIR / "ds205_dati_quartieri_2011_2024_.json"

st.set_page_config(page_title="Milan Third Place Index", page_icon="📍", layout="wide")
st.title("Milan Third Place Index")
st.caption(
    "An exploratory view of community gathering places across Milan's 88 "
    "NIL neighborhoods."
)
st.info(
    "Independent prototype inspired by the Third Place Index methodology. "
    "Place data comes from OpenStreetMap contributors (ODbL); coverage does not "
    "measure venue quality, affordability, or accessibility."
)

with st.sidebar:
    st.header("Data")
    st.caption("Boundaries: Milan NIL GeoJSON · Population context: 2024 neighborhood data")
    st.markdown("[OpenStreetMap contributors](https://www.openstreetmap.org/copyright)")

try:
    sections = load_sections(BOUNDARY_FILE.read_text(encoding="utf-8"), "ID_NIL")
    statistics = load_neighborhood_stats(
        json.loads(STATISTICS_FILE.read_text(encoding="utf-8"))
    )
    sections = sections.merge(
        statistics,
        on="section_id",
        how="left",
        validate="one_to_one",
    )
except (OSError, json.JSONDecodeError, ValueError) as error:
    st.error(f"Could not load the bundled Milan datasets: {error}")
    render_footer()
    st.stop()

st.caption(f"Loaded {len(sections):,} Milan NIL neighborhoods.")
selected_categories = st.sidebar.multiselect(
    "Place categories",
    options=list(CATEGORY_TAGS),
    default=list(CATEGORY_TAGS),
)

uploaded_places_file = st.sidebar.file_uploader(
    "Upload previously saved places (CSV or JSON)",
    type=("csv", "json"),
)
uploaded_places = None
if uploaded_places_file is not None:
    try:
        uploaded_places = load_places_file(
            uploaded_places_file.name, uploaded_places_file.getvalue()
        )
        st.sidebar.caption(f"Loaded {len(uploaded_places):,} place records.")
    except (ValueError, pd.errors.ParserError) as error:
        st.sidebar.error(f"Could not read the places file: {error}")


def score_and_store_places(places, categories):
    scored, export_places = score_sections(sections, places)
    scored["places_per_1000_residents"] = (
        scored["total_places"] / scored["population"].replace(0, pd.NA) * 1000
    ).fillna(0).round(2)
    st.session_state["scored_sections"] = scored
    st.session_state["export_places"] = export_places
    st.session_state["selected_categories"] = categories


if uploaded_places is not None and st.sidebar.button(
    "Analyze uploaded places", key="analyze_uploaded_places"
):
    try:
        uploaded_categories = sorted({place["category"] for place in uploaded_places})
        score_and_store_places(uploaded_places, uploaded_categories)
    except ValueError as error:
        st.error(f"Unable to calculate the index from the uploaded file: {error}")

if st.sidebar.button(
    "Fetch OSM places and calculate index",
    type="primary",
    disabled=not selected_categories,
):
    try:
        with st.spinner("Querying OpenStreetMap and calculating section scores..."):
            places = fetch_places(overpass_bounds(sections), selected_categories)
            score_and_store_places(places, selected_categories)
    except requests.RequestException as error:
        st.error(f"OpenStreetMap query failed: {error}")
    except ValueError as error:
        st.error(f"Unable to calculate the index: {error}")

scored = st.session_state.get("scored_sections")
if scored is None:
    render_footer()
    st.stop()

top_left, top_right = st.columns(2)
top_left.metric("Mapped OSM places", f"{int(scored['total_places'].sum()):,}")
top_right.metric("NIL neighborhoods", f"{len(scored):,}")

metric_label = st.selectbox(
    "Map measure",
    options={
        "Third-place percentile": "third_place_percentile",
        "Total places": "total_places",
        "Places per km²": "places_per_km2",
        "Places per 1,000 residents": "places_per_1000_residents",
    },
)
metric_column = {
    "Third-place percentile": "third_place_percentile",
    "Total places": "total_places",
    "Places per km²": "places_per_km2",
    "Places per 1,000 residents": "places_per_1000_residents",
}[metric_label]
geojson, latitude, longitude = map_features(scored, metric_column)
layer = pdk.Layer(
    "GeoJsonLayer",
    data=geojson,
    pickable=True,
    stroked=True,
    filled=True,
    get_fill_color="properties.fill_color",
    get_line_color=[95, 105, 120, 160],
    line_width_min_pixels=0.5,
)
st.pydeck_chart(
    pdk.Deck(
        layers=[layer],
        initial_view_state=pdk.ViewState(
            latitude=latitude, longitude=longitude, zoom=11, pitch=0
        ),
        tooltip={
            "html": (
                "<b>NIL:</b> {NIL}<br/>"
                "<b>Population (2024):</b> {population}<br/>"
                "<b>Index:</b> {third_place_percentile}<br/>"
                "<b>Places:</b> {total_places}<br/>"
                "<b>Places/km²:</b> {places_per_km2}"
            )
        },
        map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    ),
    width="stretch",
)

category_columns = list(CATEGORY_TAGS)
table_columns = [
    "NIL",
    "population",
    "total_places",
    "third_place_percentile",
    "area_km2",
    "places_per_km2",
    "places_per_1000_residents",
    *category_columns,
]
st.subheader("NIL neighborhood results")
st.dataframe(
    scored[table_columns].sort_values("third_place_percentile", ascending=False),
    width="stretch",
    hide_index=True,
)

csv_bytes = scored.drop(columns="geometry").to_csv(index=False).encode("utf-8")
geojson_bytes = scored.to_json().encode("utf-8")
places_csv = st.session_state["export_places"].to_csv(index=False).encode("utf-8")
places_json_data = {
    "format": "milan-third-place-index-places-v1",
    "saved_at": datetime.now(timezone.utc).isoformat(),
    "source": "OpenStreetMap via Overpass API",
    "attribution": "© OpenStreetMap contributors, ODbL",
    "categories": st.session_state.get("selected_categories", []),
    "places": st.session_state["export_places"].to_dict(orient="records"),
}
places_json = json.dumps(places_json_data, ensure_ascii=False, indent=2).encode("utf-8")
download_col1, download_col2, download_col3, download_col4 = st.columns(4)
download_col1.download_button(
    "Download NIL results (CSV)",
    csv_bytes,
    file_name="milan_third_place_index.csv",
    mime="text/csv",
)
download_col2.download_button(
    "Download scored sections (GeoJSON)",
    geojson_bytes,
    file_name="milan_third_place_index.geojson",
    mime="application/geo+json",
)
download_col3.download_button(
    "Download fetched places (CSV)",
    places_csv,
    file_name="milan_osm_third_places.csv",
    mime="text/csv",
)
download_col4.download_button(
    "Download places (JSON)",
    places_json,
    file_name="milan_osm_third_places.json",
    mime="application/json",
)

if st.button("Save places to the dataset folder"):
    saved_at = datetime.now().astimezone()
    saved_file = DATASET_DIR / f"milan_osm_places_{saved_at:%Y%m%d_%H%M%S_%f}.json"
    try:
        saved_file.write_bytes(places_json)
    except OSError as error:
        st.error(f"Could not save places to {saved_file}: {error}")
    else:
        st.success(f"Saved {len(places_json_data['places']):,} places to {saved_file}.")

with st.expander("How to interpret this score"):
    st.markdown(
        """
        Each NIL neighborhood is ranked by its raw count of mapped venues; the
        percentile compares it with all 88 Milan NIL neighborhoods. A percentile of
        80 means the neighborhood ranks above roughly 80% of them. Neighborhoods
        with equal counts receive the average rank. The population column is from
        the supplied 2024 neighborhood dataset; it is context, not part of the score.

        Coverage depends on OpenStreetMap and the selected tags. The score is
        relative, not a measure of absolute access, opening hours, quality, cost,
        safety, or whether a space is welcoming. Parks are counted as OSM features,
        not weighted by their area or entrances. Places are collected with an
        Overpass API query over Milan's boundary extent and then assigned to NILs
        using their OSM point or way/relation center.
        """
    )

render_footer()
