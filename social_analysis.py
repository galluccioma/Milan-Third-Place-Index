from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Callable

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point


MODEL_NAME = "cardiffnlp/twitter-xlm-roberta-base-sentiment"
MODEL_MAX_LENGTH = 512

PLACE_ALIASES: dict[str, tuple[str, ...]] = {
    "Leoncavallo": ("leoncavallo",),
    "Caffè e bar": (
        "caffè",
        "caffe",
        "caffetteria",
        "caffetterie",
        "café",
        "cafe",
        "cafes",
        "bar",
        "bars",
        "pub",
        "pubs",
        "coffee shop",
        "coffee shops",
    ),
    "Biblioteche": ("biblioteca", "biblioteche", "library", "libraries"),
    "Librerie / bookshop": (
        "libreria",
        "librerie",
        "bookshop",
        "bookshops",
        "bookstore",
        "bookstores",
    ),
    "Case di quartiere / centri sociali": (
        "casa di quartiere",
        "case di quartiere",
        "centro sociale",
        "centri sociali",
        "community centre",
        "community centres",
        "community center",
        "community centers",
        "social centre",
        "social centres",
        "social center",
        "social centers",
    ),
}

ITALIAN_ENGLISH_STOP_WORDS = {
    "a", "ad", "al", "alla", "alle", "allo", "ai", "agli", "all", "anche",
    "che", "chi", "ci", "coi", "col", "come", "con", "cosa", "cui", "da",
    "dal", "dalla", "dalle", "dallo", "dai", "dagli", "de", "del", "della",
    "delle", "dello", "dei", "degli", "di", "dove", "e", "è", "ed", "era",
    "erano", "essere", "fa", "fai", "fanno", "fra", "gli", "ha", "hai",
    "hanno", "ho", "i", "il", "in", "io", "la", "le", "lei", "li", "lo",
    "loro", "lui", "ma", "mi", "mia", "mie", "miei", "mio", "ne", "nei",
    "nel", "nella", "nelle", "nello", "no", "noi", "non", "nostra", "nostre",
    "nostri", "nostro", "o", "per", "perché", "più", "poi", "quale", "quali",
    "quando", "quanta", "quante", "quanti", "quanto", "quella", "quelle",
    "quelli", "quello", "questa", "queste", "questi", "questo", "qui", "quindi",
    "se", "sei", "si", "sia", "siamo", "siano", "siete", "sono", "sta", "stai",
    "stanno", "su", "sua", "sue", "sugli", "sui", "sul", "sulla", "sulle",
    "sullo", "suo", "ti", "tra", "tu", "tua", "tue", "tuo", "tutti", "tutto",
    "un", "una", "uno", "va", "vai", "voi", "vostra", "vostre", "vostri",
    "vostro", "the", "and", "for", "with", "you", "your", "are", "this",
    "that", "was", "have", "has", "not", "but", "from", "they", "them",
}

WORD_PATTERN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?", re.UNICODE)
PLACE_NAME_TOKEN_PATTERN = re.compile(r"[^\W_]+(?:['’][^\W_]+)?", re.UNICODE)
_TRIE_TERMINAL = "\0"


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    words = phrase.split()
    expression = r"\s+".join(re.escape(word) for word in words)
    return re.compile(rf"(?<!\w){expression}(?!\w)", re.IGNORECASE)


PLACE_PATTERNS = {
    place: tuple(_phrase_pattern(alias) for alias in aliases)
    for place, aliases in PLACE_ALIASES.items()
}


def load_social_comments(dataset_dir: Path) -> pd.DataFrame:
    """Load social comments into a common schema and deduplicate by platform ID."""
    records: list[dict[str, str]] = []

    reddit_dir = dataset_dir / "Reddit"
    for path in sorted(reddit_dir.glob("*.json")):
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, list):
            raise ValueError(f"{path.name} must contain a JSON array of comments.")
        for row_number, item in enumerate(data, start=1):
            if not isinstance(item, dict) or not isinstance(item.get("body"), str):
                raise ValueError(
                    f"{path.name} comment {row_number} must contain a text body."
                )
            comment_id = item.get("id")
            post_id = item.get("thread_id")
            if comment_id is None or post_id is None:
                raise ValueError(
                    f"{path.name} comment {row_number} is missing its comment or thread ID."
                )
            records.append(
                {
                    "platform": "Reddit",
                    "comment_id": str(comment_id),
                    "post_id": str(post_id),
                    "post_label": str(item.get("thread_title") or post_id),
                    "source_file": path.name,
                    "text": item["body"],
                }
            )

    instagram_dir = dataset_dir / "instagram"
    for path in sorted(instagram_dir.glob("*.csv")):
        frame = pd.read_csv(
            path,
            encoding="utf-8-sig",
            dtype={"comment_id": "string", "text": "string"},
        )
        required = {"comment_id", "text"}
        missing = required.difference(frame.columns)
        if missing:
            raise ValueError(
                f"{path.name} is missing required columns: {', '.join(sorted(missing))}."
            )
        if frame["comment_id"].isna().any() or frame["text"].isna().any():
            raise ValueError(f"{path.name} contains a comment without an ID or text.")

        for row in frame.itertuples(index=False):
            records.append(
                {
                    "platform": "Instagram",
                    "comment_id": str(row.comment_id),
                    "post_id": path.name,
                    "post_label": path.stem,
                    "source_file": path.name,
                    "text": str(row.text),
                }
            )

    if not records:
        raise FileNotFoundError(
            f"No Reddit JSON comments or Instagram CSV comments found under {dataset_dir}."
        )

    comments = pd.DataFrame.from_records(records)
    return comments.drop_duplicates(
        subset=["platform", "comment_id"], keep="first"
    ).reset_index(drop=True)


def place_occurrences(text: str) -> dict[str, int]:
    """Count case-insensitive keyword hits for each place or place category."""
    return {
        place: sum(
            len(pattern.findall(text))
            for pattern in patterns
        )
        for place, patterns in PLACE_PATTERNS.items()
    }


def place_citation_summary(comments: pd.DataFrame) -> pd.DataFrame:
    """Aggregate keyword occurrences, citing comments, and citing posts."""
    required = {"platform", "comment_id", "post_id", "text"}
    missing = required.difference(comments.columns)
    if missing:
        raise ValueError(f"Comments are missing required columns: {sorted(missing)}")

    totals: dict[tuple[str, str], dict[str, object]] = {}
    platforms = sorted(comments["platform"].dropna().astype(str).unique())
    for platform in platforms:
        for place in PLACE_ALIASES:
            totals[(platform, place)] = {
                "citations": 0,
                "comments": set(),
                "posts": set(),
            }

    for row in comments.itertuples(index=False):
        if pd.isna(row.platform) or pd.isna(row.comment_id) or pd.isna(row.post_id):
            continue
        platform = str(row.platform)
        for place, occurrences in place_occurrences(str(row.text)).items():
            if not occurrences:
                continue
            summary = totals[(platform, place)]
            summary["citations"] = int(summary["citations"]) + occurrences
            summary["comments"].add(str(row.comment_id))
            summary["posts"].add(str(row.post_id))

    rows = []
    for (platform, place), values in totals.items():
        citing_posts = len(values["posts"])
        rows.append(
            {
                "Platform": platform,
                "Place / category": place,
                "Citations": int(values["citations"]),
                "Comments citing": len(values["comments"]),
                "Posts citing": citing_posts,
                "Citations per citing post": (
                    int(values["citations"]) / citing_posts if citing_posts else 0.0
                ),
            }
        )

    platform_summary = pd.DataFrame.from_records(rows)
    all_platform_rows = (
        platform_summary.groupby("Place / category", sort=False)
        .agg(
            Citations=("Citations", "sum"),
            **{
                "Comments citing": ("Comments citing", "sum"),
                "Posts citing": ("Posts citing", "sum"),
            },
        )
        .reset_index()
    )
    all_platform_rows.insert(0, "Platform", "All platforms")
    all_platform_rows["Citations per citing post"] = (
        all_platform_rows["Citations"]
        .div(all_platform_rows["Posts citing"].replace(0, pd.NA))
        .fillna(0)
    )
    return pd.concat([platform_summary, all_platform_rows], ignore_index=True)


def _place_name_tokens(value: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return tuple(PLACE_NAME_TOKEN_PATTERN.findall(without_accents))


def find_osm_name_matches(
    comments: pd.DataFrame, osm_places: list[dict[str, object]]
) -> pd.DataFrame:
    """Find exact OSM-name phrases in comments and return candidate locations."""
    required = {"platform", "comment_id", "post_id", "text"}
    missing = required.difference(comments.columns)
    if missing:
        raise ValueError(f"Comments are missing required columns: {sorted(missing)}")

    trie: dict[str, Any] = {}
    place_locations: dict[tuple[str, ...], dict[str, Any]] = {}
    for place in osm_places:
        name = str(place.get("name", "")).strip()
        tokens = _place_name_tokens(name)
        if not tokens or (len(tokens) == 1 and len(tokens[0]) < 9):
            continue

        normalized_name = tokens
        details = place_locations.setdefault(
            normalized_name,
            {"name": name, "locations": {}},
        )
        longitude = float(place["longitude"])
        latitude = float(place["latitude"])
        coordinate_key = (round(longitude, 6), round(latitude, 6))
        location = details["locations"].setdefault(
            coordinate_key,
            {
                "longitude": longitude,
                "latitude": latitude,
                "categories": set(),
                "osm_ids": set(),
            },
        )
        category = place.get("category")
        if category:
            location["categories"].add(str(category))
        osm_id = place.get("osm_id")
        if osm_id:
            location["osm_ids"].add(str(osm_id))

        node = trie
        for token in normalized_name:
            node = node.setdefault(token, {})
        node.setdefault(_TRIE_TERMINAL, set()).add(normalized_name)

    totals: dict[tuple[str, ...], dict[str, Any]] = {
        name: {
            "citations": 0,
            "comments": set(),
            "posts": set(),
            "platform_citations": Counter(),
        }
        for name in place_locations
    }

    for comment in comments.itertuples(index=False):
        if pd.isna(comment.platform) or pd.isna(comment.comment_id) or pd.isna(comment.post_id):
            continue
        text_tokens = _place_name_tokens(str(comment.text))
        for start in range(len(text_tokens)):
            node = trie
            for end in range(start, len(text_tokens)):
                node = node.get(text_tokens[end])
                if node is None:
                    break
                for normalized_name in node.get(_TRIE_TERMINAL, ()):
                    mention = totals[normalized_name]
                    mention["citations"] += 1
                    mention["comments"].add((str(comment.platform), str(comment.comment_id)))
                    mention["posts"].add((str(comment.platform), str(comment.post_id)))
                    mention["platform_citations"][str(comment.platform)] += 1

    rows = []
    for normalized_name, values in totals.items():
        if not values["citations"]:
            continue
        locations = []
        for (longitude, latitude), details in sorted(
            place_locations[normalized_name]["locations"].items()
        ):
            locations.append(
                {
                    "longitude": details["longitude"],
                    "latitude": details["latitude"],
                    "categories": tuple(sorted(details["categories"])),
                    "osm_ids": tuple(sorted(details["osm_ids"])),
                }
            )
        rows.append(
            {
                "Place name": place_locations[normalized_name]["name"],
                "Citations": values["citations"],
                "Comments citing": len(values["comments"]),
                "Posts citing": len(values["posts"]),
                "Reddit citations": values["platform_citations"]["Reddit"],
                "Instagram citations": values["platform_citations"]["Instagram"],
                "OSM locations": len(locations),
                "OSM candidates": locations,
            }
        )

    columns = [
        "Place name",
        "Citations",
        "Comments citing",
        "Posts citing",
        "Reddit citations",
        "Instagram citations",
        "OSM locations",
        "OSM candidates",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame.from_records(rows, columns=columns).sort_values(
        ["Citations", "Place name"], ascending=[False, True]
    ).reset_index(drop=True)


def expand_osm_name_matches(matches: pd.DataFrame) -> pd.DataFrame:
    """Create one mapped row per candidate coordinate, splitting citations evenly."""
    columns = [
        "place_name",
        "global_citations",
        "citations",
        "comments_citing",
        "posts_citing",
        "location_count",
        "osm_categories",
        "osm_ids",
        "longitude",
        "latitude",
    ]
    rows = []
    for candidate in matches.to_dict(orient="records"):
        locations = candidate["OSM candidates"]
        if not locations:
            continue
        location_weight = candidate["Citations"] / len(locations)
        for location in locations:
            rows.append(
                {
                    "place_name": candidate["Place name"],
                    "global_citations": candidate["Citations"],
                    "citations": location_weight,
                    "comments_citing": candidate["Comments citing"],
                    "posts_citing": candidate["Posts citing"],
                    "location_count": len(locations),
                    "osm_categories": ", ".join(location["categories"]),
                    "osm_ids": ", ".join(location["osm_ids"]),
                    "longitude": location["longitude"],
                    "latitude": location["latitude"],
                }
            )
    return pd.DataFrame.from_records(rows, columns=columns)


def map_social_citations_to_sections(
    sections: gpd.GeoDataFrame, mapped_places: pd.DataFrame
) -> tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """Assign matched OSM-name candidates to NILs and sum their citations."""
    required = {"longitude", "latitude", "citations"}
    missing = required.difference(mapped_places.columns)
    if missing:
        raise ValueError(f"Mapped places are missing required columns: {sorted(missing)}")
    if sections.crs is None:
        raise ValueError("NIL polygons must declare a coordinate reference system.")

    result = sections.copy()
    result["social_citations"] = 0.0
    if mapped_places.empty:
        assigned_places = mapped_places.copy()
        assigned_places["section_id"] = pd.Series(dtype="object")
        assigned_places["social_citations"] = pd.Series(dtype="int64")
        return result, assigned_places

    points = gpd.GeoDataFrame(
        mapped_places.copy(),
        geometry=[
            Point(float(row.longitude), float(row.latitude))
            for row in mapped_places.itertuples(index=False)
        ],
        crs="EPSG:4326",
    )
    if sections.crs != points.crs:
        points = points.to_crs(sections.crs)
    joined = gpd.sjoin(
        points,
        sections[["section_id", "geometry"]],
        how="left",
        predicate="within",
    )
    if joined.index.duplicated().any():
        raise ValueError("A matched place falls within multiple NIL polygons.")

    assigned_places = mapped_places.copy()
    assigned_places["section_id"] = joined["section_id"].reindex(
        assigned_places.index
    ).to_numpy()
    matched = joined.dropna(subset=["section_id"])
    if not matched.empty:
        counts = matched.groupby("section_id")["citations"].sum()
        result["social_citations"] = (
            result["section_id"].map(counts).fillna(0).astype(float)
        )
    assigned_places["social_citations"] = (
        assigned_places["section_id"].map(
            result.set_index("section_id")["social_citations"]
        )
        .fillna(0)
        .astype(float)
    )
    return result, assigned_places


def parse_excluded_words(value: str) -> set[str]:
    """Extract words from a comma- or newline-separated exclusion field."""
    return {word.casefold() for word in WORD_PATTERN.findall(value)}


def most_used_words(
    texts: tuple[str, ...] | list[str],
    *,
    limit: int = 15,
    excluded_words: set[str] | None = None,
) -> list[tuple[str, int]]:
    """Count common non-stopword tokens, excluding user-entered words."""
    if limit <= 0:
        raise ValueError("limit must be greater than zero.")

    excluded = {word.casefold() for word in excluded_words or set()}
    counts = Counter(
        word.casefold()
        for text in texts
        for word in WORD_PATTERN.findall(str(text))
        if len(word) > 2
        and word.casefold() not in ITALIAN_ENGLISH_STOP_WORDS
        and word.casefold() not in excluded
    )
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]


def add_sentiment(
    texts: tuple[str, ...],
    classifier: Callable[..., list[dict[str, object]]],
) -> pd.DataFrame:
    """Classify comments and map predictions to confidence-weighted polarity."""
    if not texts:
        return pd.DataFrame(columns=["sentiment", "confidence", "sentiment_value"])

    predictions = classifier(
        list(texts),
        truncation=True,
        max_length=MODEL_MAX_LENGTH,
        batch_size=16,
    )
    if len(predictions) != len(texts):
        raise ValueError("The sentiment model returned a different number of predictions.")

    labels = {
        "negative": ("negative", -1),
        "neutral": ("neutral", 0),
        "positive": ("positive", 1),
        "label_0": ("negative", -1),
        "label_1": ("neutral", 0),
        "label_2": ("positive", 1),
    }
    results = []
    for prediction in predictions:
        label = str(prediction["label"]).lower()
        if label not in labels:
            raise ValueError(f"Unrecognized sentiment label from model: {label}")
        sentiment, polarity = labels[label]
        confidence = float(prediction["score"])
        results.append(
            {
                "sentiment": sentiment,
                "confidence": confidence,
                "sentiment_value": polarity * confidence,
            }
        )
    return pd.DataFrame.from_records(results)
