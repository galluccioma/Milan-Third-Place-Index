import streamlit as st

from milan_tpi import ACTIVITY_LABELS, CATEGORY_TAGS
from ui import render_footer

st.set_page_config(page_title="Methodology", layout="wide")
st.title("Methodology")
st.write(
    "The Milan Third Places Index is an independent, exploratory project about "
    "places where people can meet beyond home and work. It adapts ideas from the "
    "[Third Place Index](https://thirdplaceindex.org/) to Milan neighborhoods."
)

st.subheader("What is a third place?")
st.markdown(
    """
    Sociologist Ray Oldenburg used **third place** to describe informal places for
    gathering outside the home and workplace. Cafés, libraries, parks, cultural
    venues, and similar places can support everyday contact and community life.
    This project uses a practical map-based definition: a third place is an
    OpenStreetMap object carrying one of the selected tags below. That definition
    is useful for analysis, but does not determine whether a place is welcoming,
    affordable, open, or accessible.
    """
)

st.subheader("How the Milan neighborhood index works")
steps = st.columns(3)
steps[0].markdown(
    "**1 · Collect**  \n"
    "Query selected OpenStreetMap node, way, and relation tags through Overpass "
    "for the Milan boundary extent."
)
steps[1].markdown(
    "**2 · Map**  \n"
    "Use each node location or the reported center of a way/relation to assign "
    "the mapped place to one of Milan's NIL neighborhood polygons."
)
steps[2].markdown(
    "**3 · Score**  \n"
    "Count mapped objects in each NIL and rank all NILs by total count. "
    "The percentile is relative to the set of Milan NILs in the supplied boundary file."
)

st.markdown(
    """
    The neighborhood page also reports venue density per square kilometre and
    venues per 1,000 residents. These are descriptive measures; they do not
    contribute to the neighborhood percentile.
    """
)

st.subheader("Social Media Insights methodology")
st.markdown(
    """
    The Social Media Insights page analyzes the bundled Reddit JSON comments
    and Instagram CSV comments separately from the OSM-based neighborhood index.
    Reddit records are deduplicated by comment ID; Instagram records are
    deduplicated by `comment_id`. Because the Instagram exports do not provide a
    reliable post ID, each source CSV is treated as a post proxy. Counts should
    therefore be read as activity in these supplied exports, not as a
    representative sample of Milan residents or visitors.

    **Place references and map.** The citation summary counts case-insensitive
    keyword occurrences for Leoncavallo and broad place categories. These
    category matches are exploratory and cannot identify a specific location.
    For the map, complete OSM name phrases are matched against comment text
    after normalizing case, accents, and punctuation; one-word names shorter
    than nine characters are skipped. A match can still be coincidental, so
    mapped names are candidates rather than verified mentions. Every matched
    name and its OSM locations are displayed. When a name has multiple
    coordinates, its citation count is split evenly across them because the
    comments do not identify a branch. Those weighted citations are summed
    within the NIL containing each coordinate. Locations outside the supplied
    NIL polygons are not added to an area's total. The map uses burgundy
    (`#941A35`) for higher counts and shows the Third Place Index percentile
    and mapped OSM place count for comparison.

    **Sentiment and vocabulary.** Sentiment is predicted per unique comment
    using CardiffNLP's multilingual XLM-RoBERTa model. The first run downloads
    the model from Hugging Face; inference then runs locally on CPU. The overall
    score averages confidence-weighted polarity, scaled from -100 to +100.
    Word counts use normalized comment text, omit common Italian and English
    stop words and short tokens, and allow additional comma-separated
    exclusions for the current session.

    These are automated text analyses, not human-verified classifications.
    Keyword and name matches, model sentiment, and the bundled social datasets
    have limitations; results describe the supplied online comments and do not
    measure visits, venue quality, or the views of Milan's population.
    """
)

st.subheader("Place type taxonomy")
st.caption(
    "The following OSM tags are queried. An OSM object matching multiple selected "
    "tags is assigned one activity deterministically so it is counted once."
)
for category, tag_groups in CATEGORY_TAGS.items():
    with st.expander(category, expanded=False):
        for key, values in tag_groups.items():
            for value in values:
                activity = ACTIVITY_LABELS[(key, value)]
                st.markdown(f"- {activity}: `{key}={value}`")

st.subheader("Data sources")
st.markdown(
    """
    - **Places:** OpenStreetMap contributors, retrieved using the Overpass API.
    - **Milan boundaries:** the supplied `dataset/nil.geojson` NIL polygon file.
    - **Milan population context:** the supplied yearly neighborhood statistics
      JSON; the latest valid year is used.
    """
)

st.subheader("Limitations and appropriate use")
st.markdown(
    """
    - OSM completeness varies by place type. Missing tags do not mean a
      place does not exist; duplicate or outdated objects may also occur.
    - NIL boundaries are statistical areas and may not match people's
      neighborhood identities. The score is relative to the 88 supplied NILs.
    - A mapped venue does not establish access, opening hours, capacity, quality,
      safety, cost, or cultural welcome. Parks and other mapped areas are counted
      as objects, not weighted by area, entrances, or usable space.
    - Percentiles are relative to the supplied Milan NILs. They do not measure
      absolute access and should not be interpreted causally.

    Use these results to explore spatial patterns and generate questions for
    further research—not as a definitive measure of community health or equity.
    """
)

st.subheader("Reference, attribution, and license")
st.markdown(
    """
    This project is independently built and is not affiliated with the US Third
    Place Index. For background and the reference methodology, see
    [thirdplaceindex.org/methodology](https://thirdplaceindex.org/methodology/).

    © **Antonio Galluccio Mezio** — application design and development.
    OpenStreetMap data is © OpenStreetMap contributors and available under the
    [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/).
    Attribute OSM when reusing the data, and follow ODbL requirements when
    redistributing derived databases.
    """
)

render_footer()
