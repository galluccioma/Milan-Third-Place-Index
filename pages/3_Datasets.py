from __future__ import annotations

from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import streamlit as st

from ui import render_footer

DATASET_DIR = Path(__file__).resolve().parents[1] / "dataset"
ALLOWED_SUFFIXES = {".csv", ".geojson", ".json"}


def describe_dataset(path: Path) -> str:
    if path.name == "nil.geojson":
        return "Polygon boundaries for Milan's Neighborhood Identity Units (NIL)."
    if path.name == "ds205_dati_quartieri_2011_2024_.json":
        return "Yearly Milan neighborhood population and demographic context."
    if path.name == "city_populations.csv":
        return "User-provided population figures and city comparison groups."
    if path.name.startswith("milan_osm_places_"):
        return "Saved OpenStreetMap places queried for the Milan neighborhood index."
    if path.name.startswith("city_benchmark_"):
        return "Saved city benchmark metadata and OpenStreetMap place records."
    return "Project dataset or saved analysis output."


st.set_page_config(page_title="Datasets and Downloads", layout="wide")
st.title("Datasets and downloads")
st.write(
    "Download the boundary, population, and activity data used by this project, "
    "including saved OpenStreetMap queries and benchmark archives."
)
st.caption(
    "OpenStreetMap-derived files are © OpenStreetMap contributors and are "
    "available under the ODbL. Please retain attribution when reusing them."
)

if not DATASET_DIR.is_dir():
    st.error(f"Dataset folder not found: {DATASET_DIR}")
    render_footer()
    st.stop()

files = sorted(
    path
    for path in DATASET_DIR.iterdir()
    if path.is_file() and not path.is_symlink() and path.suffix.lower() in ALLOWED_SUFFIXES
)
if not files:
    st.info("No downloadable datasets are currently available.")
    render_footer()
    st.stop()

zip_buffer = BytesIO()
with ZipFile(zip_buffer, "w", compression=ZIP_DEFLATED) as archive:
    for path in files:
        archive.write(path, arcname=path.name)
st.download_button(
    "Download all datasets (ZIP)",
    data=zip_buffer.getvalue(),
    file_name="milan_third_place_index_datasets.zip",
    mime="application/zip",
    type="primary",
)

st.subheader("Individual files")
for path in files:
    with st.container(border=True):
        file_col, description_col, download_col = st.columns([1.3, 3.2, 1])
        file_col.markdown(f"**{path.name}**")
        file_col.caption(f"{path.stat().st_size / 1_000_000:.2f} MB")
        description_col.write(describe_dataset(path))
        download_col.download_button(
            "Download",
            data=path.read_bytes(),
            file_name=path.name,
            mime={
                ".csv": "text/csv",
                ".geojson": "application/geo+json",
                ".json": "application/json",
            }[path.suffix.lower()],
            key=f"download-{path.name}",
        )

st.markdown(
    """
    **Sources:** Milan NIL boundaries and neighborhood statistics are the files
    supplied with this project; city populations are provided in the CSV.
    Place data comes from OpenStreetMap and may be incomplete or change over time.
    """
)

render_footer()
