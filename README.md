# Milan Third Places Index

A Python and Streamlit prototype inspired by the [Third Place Index methodology](https://thirdplaceindex.org/methodology/), adapted to Milan's 88 Neighborhood Identity Units (NIL).

The app queries OpenStreetMap (OSM) through the Overpass API for the same broad third-place types as the US index, assigns returned places to NIL boundaries, ranks the neighborhoods by venue count, and displays an interactive map with downloadable results.

The app pages are ordered as **Milan Third Places Index**, **Social Media
Insights**, **Methodology**, and **Datasets**. The Datasets page provides
individual files and a ZIP download.

## Run it

```bash
uv sync
uv run streamlit run Milan_Third_Places_Index.py
```

Run the tests with:

```bash
uv run pytest
```

## Run the index

The app uses the supplied files in `dataset/` directly:

- `nil.geojson`: Milan NIL polygons from the comune di milano official dataset. The app joins them by `ID_NIL`.
- `ds205_dati_quartieri_2011_2024_.json`: yearly neighborhood statistics from the Comune di Milano. The latest year with a valid NIL ID is joined by `NIL`; currently this is 2024. Population is shown as context and does not change the score.
- `milan_osm_third_places.csv`: the default OSM place records used to show the index immediately, without making a new API request.

Start the app to view the bundled default places dataset, or choose place categories and click **Fetch OSM places and calculate index** to query OpenStreetMap again. The Overpass query covers the bounding rectangle of Milan's boundary layer. Returned place coordinates are assigned to a NIL polygon, which filters out results outside the city boundaries.

After a successful fetch, choose **Save places to the dataset folder** to archive the OSM records as a timestamped JSON file in `dataset/`. You can also download the place records as CSV or JSON. The bundled CSV remains the default starting dataset on a fresh app session.

## Social media insights

The **Social Media Insights** page explores Reddit JSON comments in
`dataset/Reddit/` and Instagram CSV comments in `dataset/instagram/`. It
summarizes place references, maps matching OSM place names, estimates comment
sentiment, and displays common words with user-defined exclusions. Reddit is
deduplicated by comment ID; Instagram is deduplicated by `comment_id`. Since
Instagram exports have no reliable post ID, each source CSV is counted as a post
proxy, not a verified post. The app does not display commenter usernames or
comment text.

The place-reference summary counts case-insensitive keyword matches for
Leoncavallo and the place categories cafes/bars, libraries, bookstores, and
community/social centres. These are exploratory text matches, not verified
mentions of specific venues. The page also compares complete name phrases in
the comments with names in the bundled OSM places data, ignoring case, accents,
and punctuation; short one-word names are skipped. All exact name candidates
and their OSM locations are shown on the map together, without a location
selector. Matches can still be false positives, and duplicate OSM names can
refer to multiple locations. If a name has multiple locations, its citations
are split evenly across them because the comments do not identify a specific
branch. Generic category mentions cannot be assigned coordinates and remain
in the citation summary. Candidate-name citations are summed by NIL and shown
on the same neighborhood choropleth as the main index, using burgundy
(`#941A35`) for the highest counts. The tooltip also shows that NIL's Third
Place Index percentile and mapped-place count. These counts describe online
mentions, not visits or local activity. Citation totals count keyword or name
occurrences; citations per post divide those occurrences by posts containing
at least one match.

Sentiment uses CardiffNLP's multilingual XLM-RoBERTa model. The first analysis
downloads the model from Hugging Face; predictions are then computed locally on
the CPU. The overall score averages confidence-weighted comment polarity from
-100 to +100. These automated predictions and keyword matches are exploratory,
not validated measures. The word-frequency view omits common Italian and English
words and lets you enter comma-separated exclusions for the current session.

## Place categories

The index uses five broad categories as a practical, tag-based definition of a
"third place." They describe which OpenStreetMap (OSM) features are counted;
they do not verify how a place is used or experienced.

- **Traditional (Food & Beverage):** cafés, coffee shops, ice-cream shops,
  restaurants, food courts, bars, pubs, and beer gardens.
  OSM tags: `amenity=cafe|ice_cream|restaurant|food_court|bar|pub|biergarten`,
  `shop=coffee`.
- **Traditional (Retail & Services):** hair salons, beauty shops, bookstores,
  and marketplaces.
  OSM tags: `shop=hairdresser|beauty|books`, `amenity=marketplace`.
- **Community Spaces:** libraries, community centres, social facilities, places
  of worship, public squares, parks, plazas, gardens, village greens, and
  community gardens.
  OSM tags: `amenity=library|community_centre|social_facility|place_of_worship`,
  `place=square`, `leisure=park|plaza|garden|community_garden`,
  `landuse=village_green`.
- **Cultural Venues:** theatres, cinemas, and arts centres.
  OSM tags: `amenity=theatre|cinema|arts_centre`.
- **Modern Third Places:** shopping malls, department stores, fitness and sports
  centres, gyms, coworking spaces, hackerspaces, craft workshops, amusement
  arcades, game cafés, bowling alleys, and escape rooms.
  OSM tags: `shop=mall|department_store`,
  `leisure=fitness_centre|sports_centre|amusement_arcade|bowling_alley|escape_game`,
  `amenity=gym|coworking_space|hackerspace|game_cafe`, `craft=workshop`.

The tag lists are the actual filters used for live Overpass queries. OSM
contributors choose how features are tagged, so an untagged or differently
tagged place will not be included.

## Methodology

1. **Collect places.** The app starts with the supplied
   `dataset/milan_osm_third_places.csv`, so results are available without a
   network request. When you fetch places in the app, it queries the public
   Overpass API for the selected category tags across the bounding rectangle of
   Milan's supplied NIL boundary layer. The query searches OSM nodes, ways, and
   relations.
2. **Locate places in neighborhoods.** A node's latitude and longitude are
   used directly. For a way or relation, the query's reported center is used.
   Each resulting point is matched to a NIL polygon; points that do not fall
   within a supplied NIL are excluded.
3. **Count mapped OSM objects.** Each returned object with a usable location and
   matching tag contributes one count. If an object matches multiple selected
   tags, it is assigned to one category and activity using the first match in
   the fixed category/tag order, so that object contributes only once to the
   total. Separate OSM objects that may describe the same real-world venue are
   not deduplicated.
4. **Calculate the neighborhood percentile.** For each of the 88 supplied NILs,
   the app sums the counts across all five categories, including NILs with no
   mapped places. It ranks the NILs by this raw total and converts each rank to
   a percentile of the 88-area set. Equal totals receive their average rank;
   scores are rounded to one decimal place. A higher percentile therefore means
   more mapped objects than most other NILs in this dataset, not a measure of
   absolute access or venue quality.

The app also reports place density per square kilometre and places per 1,000
residents using the latest available neighborhood statistics. These are
descriptive context only: neither metric changes the percentile score.

### Social Media Insights methodology

The social analysis is separate from the OSM-based Third Place Index. It uses
the supplied comments only; the bundled exports are not a representative sample
of Milan residents, visitors, or all social-media activity. Reddit comments are
deduplicated by comment ID and Instagram comments by `comment_id`. Because the
Instagram CSV files have no reliable post ID, each source file is used as a
post proxy. Citation totals count keyword or place-name occurrences, while
comments/posts citing count distinct comments or post proxies containing a
match.

The citation summary searches case-insensitively for keywords associated with
Leoncavallo and broad place categories. These are exploratory signals: category
keywords cannot be assigned a venue or coordinate. The map separately searches
for complete place-name phrases that match names in the bundled OSM dataset,
ignoring case, accents, and punctuation. One-word names shorter than nine
characters are skipped, but exact matches can still be false positives. All
matched names and their OSM locations are shown together. If a name has multiple
coordinates, its citation total is split evenly across them because a comment
does not identify a branch. The weighted counts are summed by NIL; locations
outside the NIL polygons do not contribute to a NIL total. Map tooltips include
the corresponding Third Place Index percentile and mapped-place count. Social
citations describe online text mentions, not visits or local activity.

Sentiment is estimated per unique comment with CardiffNLP's multilingual
`twitter-xlm-roberta-base-sentiment` model. The model is downloaded from Hugging
Face on first use and then runs locally on CPU. Positive/negative polarity is
weighted by the model's confidence; the overall mean is scaled from -100 to
+100. Word counts omit common Italian and English stop words and short tokens;
users can enter additional comma-separated words to exclude for the current
session. Sentiment labels and name/keyword matches are automated and are not
human-validated.

Overpass is a shared public service; queries may be delayed or rejected, so avoid repeated unnecessary requests. OSM coverage is incomplete and uneven, and the index does not measure accessibility, venue quality, affordability, hours, capacity, or how welcoming a place is. This is an exploratory prototype, not an official or validated measure.

## Sources and attribution

- **Boundaries:** Milan NIL polygons, provided in `dataset/nil.geojson`.
- **Population context:** neighborhood statistics, provided in `dataset/ds205_dati_quartieri_2011_2024_.json`.
- **Places:** OpenStreetMap contributors, queried live via the Overpass API. OSM data is available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). If you redistribute an OSM-derived dataset or map, follow ODbL attribution and share-alike requirements where applicable.

Application built by Antonio Galluccio Mezio. The methodology is independently adapted; see [thirdplaceindex.org](https://thirdplaceindex.org/) for the reference project.
