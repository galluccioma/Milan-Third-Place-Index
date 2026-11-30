# Milan Third Place Index

A Python and Streamlit prototype inspired by the [Third Place Index methodology](https://thirdplaceindex.org/methodology/), adapted to Milan's 88 Neighborhood Identity Units (NIL).

The app queries OpenStreetMap (OSM) through the Overpass API for the same broad third-place types as the US index, assigns returned places to NIL boundaries, ranks the neighborhoods by venue count, and displays an interactive map with downloadable results.

The app also includes a **City Benchmark** page for comparing selected cities using user-provided population figures, overall and per-capita counts, broad categories, and individual OSM activity tags. **About and Methodology** documents the approach and limitations; **Datasets** provides individual files and a ZIP download.

## Run it

```bash
uv sync
uv run streamlit run app.py
```

Run the tests with:

```bash
uv run pytest
```

## Run the index

The app uses the two datasets in `dataset/` directly:

- `nil.geojson`: Milan NIL polygons. The app joins them by `ID_NIL`.
- `ds205_dati_quartieri_2011_2024_.json`: yearly neighborhood statistics. The latest year with a valid NIL ID is joined by `NIL`; currently this is 2024. Population is shown as context and does not change the score.
- `city_populations.csv`: the population figures supplied for the Italy, Europe, and world city lists. Rome appears once and belongs to both the Italy and Europe groups.

Start the app, choose the place categories to include, then click **Fetch OSM places and calculate index**. The Overpass query covers the bounding rectangle of Milan's boundary layer. Returned place coordinates are assigned to a NIL polygon, which filters out results outside the city boundaries.

After a successful fetch, choose **Save places to the dataset folder** to archive the OSM records as a timestamped JSON file in `dataset/`. You can also download the place records as CSV or JSON. Later, upload either format in the sidebar and click **Analyze uploaded places** to recreate the neighborhood results without querying Overpass again.

## City benchmark

Choose at least two cities and click **Fetch selected cities**. Nominatim resolves each name to an OSM administrative relation; Overpass collects the selected tags within that relation's area. To reduce load on the public services, fetch no more than five cities at a time. Retrieved data can be downloaded or saved to `dataset/` as JSON and uploaded later without repeating the API queries.

The benchmark index is the percentile rank of places per 1,000 residents among only the cities selected for the current comparison. It changes when the city set changes and is not the US TPI's census-tract score. Population figures and OSM administrative boundaries may describe different geographies, especially for cities where the supplied population is for a wider urban area. See the app's About page before interpreting the rates.

## Method

- Queries OpenStreetMap through the public Overpass API using the same five broad place groups and OSM tag values as the reference methodology; Nominatim is used to resolve city boundaries.
- Uses the OSM node location or the center reported for a way/relation, then assigns it to a NIL polygon.
- Counts each returned OSM object once and assigns one broad category based on its matching OSM tag.
- Ranks all 88 NIL neighborhoods by total place count, including neighborhoods with no mapped places. Ties receive their average percentile rank.
- Also reports venue density per square kilometre and places per 1,000 residents; neither density metric affects the percentile score.

Overpass is a shared public service; queries may be delayed or rejected, so avoid repeated unnecessary requests. OSM coverage is incomplete and uneven, and the index does not measure accessibility, venue quality, affordability, hours, capacity, or how welcoming a place is. This is an exploratory prototype, not an official or validated measure.

## Sources and attribution

- **Boundaries:** Milan NIL polygons, provided in `dataset/nil.geojson`.
- **Population context:** neighborhood statistics, provided in `dataset/ds205_dati_quartieri_2011_2024_.json`.
- **City populations:** supplied figures in `dataset/city_populations.csv`.
- **Places:** OpenStreetMap contributors, queried live via the Overpass API. OSM data is available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). If you redistribute an OSM-derived dataset or map, follow ODbL attribution and share-alike requirements where applicable.

Application built by Antonio Galluccio Mezio. The methodology is independently adapted; see [thirdplaceindex.org](https://thirdplaceindex.org/) for the reference project.
