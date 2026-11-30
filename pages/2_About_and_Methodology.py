import streamlit as st

from milan_tpi import ACTIVITY_LABELS, CATEGORY_TAGS
from ui import render_footer

st.set_page_config(page_title="About and Methodology", layout="wide")
st.title("About and methodology")
st.write(
    "The Milan Third Place Index is an independent, exploratory project about "
    "places where people can meet beyond home and work. It adapts ideas from the "
    "[Third Place Index](https://thirdplaceindex.org/) to Milan neighborhoods and "
    "to comparisons between selected cities."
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

st.subheader("How the city benchmark works")
st.markdown(
    """
    The benchmark page uses city population figures from
    `dataset/city_populations.csv`. For each
    selected city, it resolves an OpenStreetMap administrative relation through
    Nominatim and queries the relation's area through Overpass. The app reports:

    - **Total mapped places** — count of matching OSM objects in the selected area.
    - **Places per 1,000 residents** — total mapped places divided by the supplied
      population, multiplied by 1,000.
    - **Overall benchmark index** — percentile rank of that rate among the cities
      currently selected for comparison.
    - **Category and activity counts** — breakdowns by broad group and individual
      OSM tag.

    The city benchmark index is recalculated when the comparison set changes. It
    is not a permanent city score and is not the same statistic as the US Third
    Place Index census-tract percentile.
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
      City names and administrative relations are resolved through Nominatim.
    - **Milan boundaries:** the supplied `dataset/nil.geojson` NIL polygon file.
    - **Milan population context:** the supplied yearly neighborhood statistics
      JSON; the latest valid year is used.
    - **City populations:** the user-provided figures in
      `dataset/city_populations.csv`.
    """
)

st.subheader("Limitations and appropriate use")
st.markdown(
    """
    - OSM completeness varies by city and place type. Missing tags do not mean a
      place does not exist; duplicate or outdated objects may also occur.
    - Administrative boundaries can differ from the geography used to produce a
      population estimate. The supplied city populations mix municipality and
      wider urban-area figures, so city rates are exploratory rather than a
      controlled comparison.
    - A mapped venue does not establish access, opening hours, capacity, quality,
      safety, cost, or cultural welcome. Parks and other mapped areas are counted
      as objects, not weighted by area, entrances, or usable space.
    - Percentiles are relative to the selected comparison set. They do not measure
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
