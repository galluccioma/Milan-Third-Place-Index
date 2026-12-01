import json
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

from milan_tpi import load_places_csv, load_sections, score_sections
from social_analysis import (
    MODEL_NAME,
    add_sentiment,
    expand_osm_name_matches,
    find_osm_name_matches,
    load_social_comments,
    map_social_citations_to_sections,
    most_used_words,
    parse_excluded_words,
    place_citation_summary,
)
from ui import render_footer


DATASET_DIR = Path(__file__).resolve().parents[1] / "dataset"
OSM_PLACES_FILE = DATASET_DIR / "milan_osm_third_places.csv"


@st.cache_resource
def load_sentiment_model():
    from transformers import AutoTokenizer, pipeline

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, use_fast=False)
    return pipeline(
        "sentiment-analysis",
        model=MODEL_NAME,
        tokenizer=tokenizer,
        device=-1,
    )


@st.cache_data(show_spinner="Analyzing unique comments with the sentiment model...")
def analyze_comments(texts: tuple[str, ...]) -> pd.DataFrame:
    return add_sentiment(texts, load_sentiment_model())


@st.cache_data(show_spinner="Matching comments against OpenStreetMap place names...")
def match_osm_names(
    comments: pd.DataFrame, osm_places: list[dict[str, object]]
) -> pd.DataFrame:
    return find_osm_name_matches(comments, osm_places)


st.set_page_config(page_title="Social Media Insights", page_icon="💬", layout="wide")
st.title("Reddit & Instagram Insights")
st.caption(
    "Explore place references, comment sentiment, and vocabulary in the supplied "
    "Reddit and Instagram datasets."
)

try:
    comments = load_social_comments(DATASET_DIR)
except (OSError, ValueError, pd.errors.ParserError) as error:
    st.error(f"Could not load the social datasets: {error}")
    render_footer()
    st.stop()

platform_order = ["Reddit", "Instagram"]
platform_counts = comments["platform"].value_counts()
platform_posts = comments.groupby("platform")["post_id"].nunique()
reddit_count = int(platform_counts.get("Reddit", 0))
instagram_count = int(platform_counts.get("Instagram", 0))
citations = place_citation_summary(comments)
total_citations = int(
    citations.loc[citations["Platform"] == "All platforms", "Citations"].sum()
)

metric_columns = st.columns(4)
metric_columns[0].metric("Unique comments", f"{len(comments):,}")
metric_columns[1].metric("Reddit comments", f"{reddit_count:,}")
metric_columns[2].metric("Instagram comments", f"{instagram_count:,}")
metric_columns[3].metric("Place-reference matches", f"{total_citations:,}")
st.caption(
    "Reddit comments are deduplicated by comment ID. Instagram comments are "
    "deduplicated by comment ID; each source CSV is used as a post proxy because "
    "the exports do not contain a reliable post ID."
)
st.caption(
    "Posts represented: "
    f"{int(platform_posts.get('Reddit', 0)):,} Reddit threads and "
    f"{int(platform_posts.get('Instagram', 0)):,} Instagram source files."
)

st.subheader("Place references")
st.info(
    "All exact OSM-name matches are mapped together. Matches can be false "
    "positives, and one name may refer to several OSM locations; for repeated "
    "locations its citation count is split evenly across those coordinates."
)

global_citations = citations[citations["Platform"] == "All platforms"].sort_values(
    ["Citations", "Place / category"], ascending=[False, True]
)
st.markdown("**Citation summary**")
st.caption(
    "A citation is a case-insensitive keyword match in a unique comment. "
    "“Citations per citing post” divides those matches by posts containing at "
    "least one match. Category keywords are exploratory signals, not verified "
    "venue names; one comment can match more than one category."
)
st.dataframe(
    global_citations[
        [
            "Place / category",
            "Citations",
            "Comments citing",
            "Posts citing",
            "Citations per citing post",
        ]
    ],
    hide_index=True,
    width="stretch",
    column_config={
        "Citations per citing post": st.column_config.NumberColumn(format="%.2f")
    },
)

st.subheader("Geographic map of OSM name matches")
st.caption(
    "Names are matched as complete word sequences, ignoring case, accents, and "
    "punctuation. Short one-word names are skipped. Common words can still match "
    "a venue name by coincidence, so map pins are candidates—not confirmed "
    "mentions. No comment text or usernames are shown."
)

try:
    osm_places = load_places_csv(OSM_PLACES_FILE.read_bytes())
except (OSError, ValueError, pd.errors.ParserError) as error:
    st.error(f"Could not load the bundled OSM place names: {error}")
else:
    osm_name_matches = match_osm_names(comments, osm_places)
    if osm_name_matches.empty:
        st.info("No eligible exact OSM-name matches were found in the comments.")
    else:
        st.dataframe(
            osm_name_matches.drop(columns=["OSM candidates"]),
            hide_index=True,
            width="stretch",
            height=300,
        )
        total_name_citations = int(osm_name_matches["Citations"].sum())
        mapped_places = expand_osm_name_matches(osm_name_matches)
        st.caption(
            "All exact OSM-name matches and their locations are shown together. "
            "The same 88 NIL boundaries as the main index are shaded by the sum "
            "of citation weights for places inside each area; the strongest "
            "color is #941A35. If an OSM name has multiple locations, its "
            "citations are split evenly across them."
        )
        try:
            sections = load_sections(
                (DATASET_DIR / "nil.geojson").read_text(encoding="utf-8"),
                "ID_NIL",
            )
            main_index = st.session_state.get("scored_sections")
            index_columns = {"section_id", "third_place_percentile", "total_places"}
            if (
                not isinstance(main_index, pd.DataFrame)
                or not index_columns.issubset(main_index.columns)
            ):
                default_places = load_places_csv(OSM_PLACES_FILE.read_bytes())
                main_index, _ = score_sections(sections, default_places)
            index_by_section = main_index.set_index("section_id")
            sections, mapped_places = map_social_citations_to_sections(
                sections, mapped_places
            )
            sections["third_place_percentile"] = (
                sections["section_id"]
                .map(index_by_section["third_place_percentile"])
                .fillna(0)
            )
            sections["total_places"] = (
                sections["section_id"]
                .map(index_by_section["total_places"])
                .fillna(0)
                .astype(int)
            )
            mapped_places["third_place_percentile"] = (
                mapped_places["section_id"]
                .map(index_by_section["third_place_percentile"])
                .fillna(0)
            )
            mapped_places["total_places"] = (
                mapped_places["section_id"]
                .map(index_by_section["total_places"])
                .fillna(0)
                .astype(int)
            )
        except (OSError, ValueError) as error:
            st.error(f"Could not prepare the NIL comparison map: {error}")
        else:
            maximum = float(sections["social_citations"].max())
            light_color = (245, 239, 241)
            strong_color = (148, 26, 53)
            colors = []
            for count in sections["social_citations"]:
                ratio = count / maximum if maximum else 0
                colors.append(
                    [
                        round(light + (strong - light) * ratio)
                        for light, strong in zip(light_color, strong_color)
                    ]
                    + [190]
                )
            sections["fill_color"] = colors
            sections["NIL"] = sections["section_id"]
            sections["place_name"] = "NIL area"
            sections["global_citations"] = total_name_citations
            sections["citations"] = sections["social_citations"]
            mapped_places["NIL"] = mapped_places["section_id"].fillna(
                "Outside NIL"
            )
            geojson = json.loads(sections.to_json())
            west, south, east, north = sections.total_bounds
            st.pydeck_chart(
                pdk.Deck(
                    layers=[
                        pdk.Layer(
                            "GeoJsonLayer",
                            data=geojson,
                            pickable=True,
                            stroked=True,
                            filled=True,
                            get_fill_color="properties.fill_color",
                            get_line_color=[95, 105, 120, 160],
                            line_width_min_pixels=0.5,
                        ),
                        pdk.Layer(
                            "ScatterplotLayer",
                            data=mapped_places,
                            get_position="[longitude, latitude]",
                            get_fill_color=[148, 26, 53, 230],
                            get_line_color=[255, 255, 255, 230],
                            get_radius=60,
                            radius_min_pixels=5,
                            radius_max_pixels=16,
                            pickable=True,
                        ),
                    ],
                    initial_view_state=pdk.ViewState(
                        latitude=(south + north) / 2,
                        longitude=(west + east) / 2,
                        zoom=11,
                        pitch=0,
                    ),
                    tooltip={
                        "html": (
                            "<b>{place_name}</b><br/>"
                            "Name-match citations: {global_citations}<br/>"
                            "Citations attributed to this point/NIL: {citations}<br/>"
                            "<b>NIL:</b> {NIL}<br/>"
                            "Third Place Index percentile: {third_place_percentile}<br/>"
                            "Third Place Index places: {total_places}"
                        )
                    },
                    map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
                ),
                width="stretch",
            )
            st.dataframe(
                mapped_places[
                    [
                        "place_name",
                        "osm_categories",
                        "osm_ids",
                        "longitude",
                        "latitude",
                        "global_citations",
                        "citations",
                        "comments_citing",
                        "posts_citing",
                        "NIL",
                        "third_place_percentile",
                    ]
                ].rename(
                    columns={
                        "place_name": "Place name",
                        "osm_categories": "OSM category",
                        "osm_ids": "OSM IDs",
                        "longitude": "Longitude",
                        "latitude": "Latitude",
                        "global_citations": "Total name matches",
                        "citations": "Weight at this location",
                        "comments_citing": "Comments citing",
                        "posts_citing": "Posts citing",
                        "NIL": "NIL area",
                        "third_place_percentile": "Third Place Index percentile",
                    }
                ),
                hide_index=True,
                width="stretch",
            )

st.subheader("Overall sentiment")
st.caption(
    f"Comment-level predictions from {MODEL_NAME}. The model is downloaded from "
    "Hugging Face on first use; analysis runs locally on CPU after download. "
    "Polarity is weighted by model confidence and scaled from -100 (negative) "
    "to +100 (positive). This is an automated estimate, not a human assessment."
)

try:
    sentiment = analyze_comments(tuple(comments["text"].astype(str)))
except (ImportError, OSError, RuntimeError, ValueError) as error:
    st.error(
        "Sentiment analysis could not run. Check that the project dependencies "
        f"are installed and the model is available: {error}"
    )
else:
    analyzed = pd.concat(
        [comments.reset_index(drop=True), sentiment.reset_index(drop=True)], axis=1
    )
    overall_score = analyzed["sentiment_value"].mean() * 100
    positive_share = (analyzed["sentiment"] == "positive").mean() * 100

    sentiment_metrics = st.columns(3)
    sentiment_metrics[0].metric("Overall sentiment", f"{overall_score:+.1f} / 100")
    sentiment_metrics[1].metric("Positive comments", f"{positive_share:.1f}%")
    sentiment_metrics[2].metric("Comments analyzed", f"{len(analyzed):,}")

    distribution = (
        analyzed.groupby(["platform", "sentiment"])
        .size()
        .unstack(fill_value=0)
        .reindex(index=platform_order, columns=["positive", "neutral", "negative"])
        .fillna(0)
        .astype(int)
    )
    st.markdown("**Sentiment distribution by platform**")
    st.bar_chart(distribution)

    sentiment_by_platform = (
        analyzed.groupby("platform")
        .agg(
            Comments=("sentiment", "size"),
            **{"Mean sentiment (/100)": ("sentiment_value", "mean")},
        )
        .reindex(platform_order)
    )
    sentiment_by_platform["Mean sentiment (/100)"] = (
        sentiment_by_platform["Mean sentiment (/100)"] * 100
    ).round(1)
    st.dataframe(sentiment_by_platform, width="stretch")

st.subheader("Most-used words")
excluded_text = st.text_input(
    "Words to exclude from the word counts",
    placeholder="Separate words with commas, e.g. milano, spazio",
)
excluded_words = parse_excluded_words(excluded_text)
if excluded_words:
    st.caption("Excluded from this view: " + ", ".join(sorted(excluded_words)))

all_words = most_used_words(
    comments["text"].astype(str).tolist(),
    limit=1,
    excluded_words=excluded_words,
)
if all_words:
    word, count = all_words[0]
    st.metric("Most-used word across both platforms", word, f"{count:,} occurrences")
else:
    st.info("No words remain after common words and your exclusions are removed.")

word_columns = st.columns(2)
for column, platform in zip(word_columns, platform_order):
    with column:
        st.markdown(f"**{platform}**")
        platform_texts = comments.loc[
            comments["platform"] == platform, "text"
        ].astype(str).tolist()
        words = most_used_words(
            platform_texts,
            limit=15,
            excluded_words=excluded_words,
        )
        if words:
            word_data = pd.DataFrame(words, columns=["Word", "Occurrences"])
            st.bar_chart(word_data.set_index("Word"))
        else:
            st.info("No words to show after exclusions.")

st.caption(
    "Word counts are case-insensitive, omit common Italian and English stop words, "
    "and exclude words of two characters or fewer. Edit the text field above to "
    "exclude additional terms for the current session."
)

render_footer()
