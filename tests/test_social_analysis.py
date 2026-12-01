import json
from pathlib import Path

import pandas as pd
import geopandas as gpd
from shapely.geometry import Polygon

from social_analysis import (
    add_sentiment,
    expand_osm_name_matches,
    find_osm_name_matches,
    load_social_comments,
    map_social_citations_to_sections,
    most_used_words,
    parse_excluded_words,
    place_citation_summary,
)


def test_load_social_comments_deduplicates_within_each_platform(tmp_path: Path):
    reddit_dir = tmp_path / "Reddit"
    instagram_dir = tmp_path / "instagram"
    reddit_dir.mkdir()
    instagram_dir.mkdir()
    reddit_comment = {
        "id": "comment-1",
        "thread_id": "thread-1",
        "thread_title": "A thread",
        "body": "A Reddit comment",
    }
    (reddit_dir / "a.json").write_text(
        json.dumps([reddit_comment]), encoding="utf-8"
    )
    (reddit_dir / "b.json").write_text(
        json.dumps([reddit_comment]), encoding="utf-8"
    )
    pd.DataFrame(
        [{"comment_id": "comment-1", "text": "An Instagram comment"}]
    ).to_csv(instagram_dir / "post.csv", index=False)

    comments = load_social_comments(tmp_path)

    assert len(comments) == 2
    assert comments["platform"].value_counts().to_dict() == {
        "Reddit": 1,
        "Instagram": 1,
    }
    assert comments.loc[comments["platform"] == "Instagram", "post_id"].item() == "post.csv"


def test_place_citation_summary_counts_occurrences_comments_and_posts():
    comments = pd.DataFrame(
        [
            {
                "platform": "Reddit",
                "comment_id": "r1",
                "post_id": "thread-1",
                "text": "Leoncavallo has a bar and another bar; caffè and biblioteca.",
            },
            {
                "platform": "Reddit",
                "comment_id": "r2",
                "post_id": "thread-1",
                "text": "Caffè.",
            },
            {
                "platform": "Instagram",
                "comment_id": "i1",
                "post_id": "post.csv",
                "text": "A library and pub.",
            },
        ]
    )

    summary = place_citation_summary(comments)
    reddit_bars = summary[
        (summary["Platform"] == "Reddit")
        & (summary["Place / category"] == "Caffè e bar")
    ].iloc[0]
    global_bars = summary[
        (summary["Platform"] == "All platforms")
        & (summary["Place / category"] == "Caffè e bar")
    ].iloc[0]
    global_libraries = summary[
        (summary["Platform"] == "All platforms")
        & (summary["Place / category"] == "Biblioteche")
    ].iloc[0]

    assert reddit_bars["Citations"] == 4
    assert reddit_bars["Comments citing"] == 2
    assert reddit_bars["Posts citing"] == 1
    assert reddit_bars["Citations per citing post"] == 4
    assert global_bars["Citations"] == 5
    assert global_bars["Posts citing"] == 2
    assert global_libraries["Citations"] == 2


def test_osm_name_matches_group_duplicate_coordinates_and_skip_single_word_names():
    comments = pd.DataFrame(
        [
            {
                "platform": "Reddit",
                "comment_id": "r1",
                "post_id": "thread-1",
                "text": "Il Caffè Cavour era pieno; poi caffe cavour.",
            },
            {
                "platform": "Instagram",
                "comment_id": "i1",
                "post_id": "post.csv",
                "text": "Soprattutto un bel posto, non un luogo.",
            },
        ]
    )
    osm_places = [
        {
            "osm_id": "node/1",
            "name": "Caffè Cavour",
            "category": "Traditional (Food & Beverage)",
            "longitude": 9.18,
            "latitude": 45.46,
        },
        {
            "osm_id": "way/2",
            "name": "Caffe Cavour",
            "category": "Traditional (Food & Beverage)",
            "longitude": 9.18,
            "latitude": 45.46,
        },
        {
            "osm_id": "node/3",
            "name": "Caffè Cavour",
            "category": "Traditional (Food & Beverage)",
            "longitude": 9.2,
            "latitude": 45.47,
        },
        {
            "osm_id": "node/4",
            "name": "Soprattutto",
            "category": "Traditional (Food & Beverage)",
            "longitude": 9.19,
            "latitude": 45.46,
        },
        {
            "osm_id": "node/5",
            "name": "Bar",
            "category": "Traditional (Food & Beverage)",
            "longitude": 9.19,
            "latitude": 45.46,
        },
    ]

    matches = find_osm_name_matches(comments, osm_places).set_index("Place name")

    assert matches.loc["Caffè Cavour", "Citations"] == 2
    assert matches.loc["Caffè Cavour", "Comments citing"] == 1
    assert matches.loc["Caffè Cavour", "OSM locations"] == 2
    assert matches.loc["Caffè Cavour", "OSM candidates"][0]["osm_ids"] == (
        "node/1",
        "way/2",
    )
    assert matches.loc["Soprattutto", "Citations"] == 1
    assert "Bar" not in matches.index

    mapped = expand_osm_name_matches(matches.reset_index())
    cavour_locations = mapped[mapped["place_name"] == "Caffè Cavour"]
    assert len(cavour_locations) == 2
    assert cavour_locations["citations"].tolist() == [1, 1]
    assert cavour_locations["citations"].sum() == matches.loc[
        "Caffè Cavour", "Citations"
    ]
    assert set(mapped["place_name"]) == {"Caffè Cavour", "Soprattutto"}


def test_social_citations_are_summed_by_containing_nil():
    sections = gpd.GeoDataFrame(
        {
            "section_id": ["a", "b"],
            "geometry": [
                Polygon(
                    [
                        (9.0, 45.0),
                        (9.01, 45.0),
                        (9.01, 45.01),
                        (9.0, 45.01),
                        (9.0, 45.0),
                    ]
                ),
                Polygon(
                    [
                        (9.01, 45.0),
                        (9.02, 45.0),
                        (9.02, 45.01),
                        (9.01, 45.01),
                        (9.01, 45.0),
                    ]
                ),
            ],
        },
        geometry="geometry",
        crs="EPSG:4326",
    )
    mapped_places = pd.DataFrame(
        [
            {"longitude": 9.005, "latitude": 45.005, "citations": 4},
            {"longitude": 9.015, "latitude": 45.005, "citations": 2},
            {"longitude": 9.03, "latitude": 45.005, "citations": 8},
        ]
    )

    scored, assigned = map_social_citations_to_sections(sections, mapped_places)

    assert scored["social_citations"].tolist() == [4, 2]
    assert assigned["section_id"].iloc[:2].tolist() == ["a", "b"]
    assert pd.isna(assigned["section_id"].iloc[2])


def test_excluded_words_are_removed_from_frequency_counts():
    excluded = parse_excluded_words("Milano, spazio\nCAFFÈ")
    words = most_used_words(
        ["spazio spazio Milano caffè amici amici amici"],
        excluded_words=excluded,
    )

    assert excluded == {"milano", "spazio", "caffè"}
    assert words == [("amici", 3)]


def test_add_sentiment_maps_labels_to_confidence_weighted_polarity():
    def classifier(texts, **kwargs):
        assert texts == ["negative", "neutral", "positive"]
        assert kwargs["max_length"] == 512
        return [
            {"label": "negative", "score": 0.8},
            {"label": "label_1", "score": 0.9},
            {"label": "positive", "score": 0.6},
        ]

    result = add_sentiment(("negative", "neutral", "positive"), classifier)

    assert result["sentiment"].tolist() == ["negative", "neutral", "positive"]
    assert result["sentiment_value"].tolist() == [-0.8, 0.0, 0.6]


def test_add_sentiment_rejects_mismatched_model_output():
    def classifier(texts, **kwargs):
        return []

    try:
        add_sentiment(("one comment",), classifier)
    except ValueError as error:
        assert "different number" in str(error)
    else:
        raise AssertionError("Expected mismatched predictions to be rejected.")
