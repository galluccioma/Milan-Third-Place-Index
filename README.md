# Milan Third Place Index

A Python and Streamlit prototype inspired by the [Third Place Index methodology](https://thirdplaceindex.org/methodology/), adapted to Milan's 88 Neighborhood Identity Units (NIL).

The app queries OpenStreetMap (OSM) through the Overpass API for the same broad third-place types as the US index, assigns returned places to NIL boundaries, ranks the neighborhoods by venue count, and displays an interactive map with downloadable results.

**About and Methodology** documents the approach and limitations; **Datasets** provides individual files and a ZIP download.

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
- `milan_osm_third_places.csv`: the default OSM place records used to show the index immediately, without making a new API request.

Start the app to view the bundled default places dataset, or choose place categories and click **Fetch OSM places and calculate index** to query OpenStreetMap again. The Overpass query covers the bounding rectangle of Milan's boundary layer. Returned place coordinates are assigned to a NIL polygon, which filters out results outside the city boundaries.

After a successful fetch, choose **Save places to the dataset folder** to archive the OSM records as a timestamped JSON file in `dataset/`. You can also download the place records as CSV or JSON. Later, upload either format in the sidebar and click **Analyze uploaded places** to recreate the neighborhood results without querying Overpass again.

## Method

- Queries OpenStreetMap through the public Overpass API using the same five broad place groups and OSM tag values as the reference methodology.
- Uses the OSM node location or the center reported for a way/relation, then assigns it to a NIL polygon.
- Counts each returned OSM object once and assigns one broad category based on its matching OSM tag.
- Ranks all 88 NIL neighborhoods by total place count, including neighborhoods with no mapped places. Ties receive their average percentile rank.
- Also reports venue density per square kilometre and places per 1,000 residents; neither density metric affects the percentile score.

Overpass is a shared public service; queries may be delayed or rejected, so avoid repeated unnecessary requests. OSM coverage is incomplete and uneven, and the index does not measure accessibility, venue quality, affordability, hours, capacity, or how welcoming a place is. This is an exploratory prototype, not an official or validated measure.

## Sources and attribution

- **Boundaries:** Milan NIL polygons, provided in `dataset/nil.geojson`.
- **Population context:** neighborhood statistics, provided in `dataset/ds205_dati_quartieri_2011_2024_.json`.
- **Places:** OpenStreetMap contributors, queried live via the Overpass API. OSM data is available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). If you redistribute an OSM-derived dataset or map, follow ODbL attribution and share-alike requirements where applicable.

Application built by Antonio Galluccio Mezio. The methodology is independently adapted; see [thirdplaceindex.org](https://thirdplaceindex.org/) for the reference project.
