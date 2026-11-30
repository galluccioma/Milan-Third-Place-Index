import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import requests

from milan_tpi import (
    ACTIVITY_LABELS,
    CATEGORY_TAGS,
    build_overpass_query,
    fetch_places,
    load_places_file,
    load_neighborhood_stats,
    load_sections,
    score_sections,
)


class MilanThirdPlaceIndexTests(unittest.TestCase):
    def test_sections_include_zero_place_areas_in_percentile(self):
        geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"code": "a"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [9.0, 45.0],
                                [9.01, 45.0],
                                [9.01, 45.01],
                                [9.0, 45.01],
                                [9.0, 45.0],
                            ]
                        ],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {"code": "b"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [9.01, 45.0],
                                [9.02, 45.0],
                                [9.02, 45.01],
                                [9.01, 45.01],
                                [9.01, 45.0],
                            ]
                        ],
                    },
                },
            ],
        }
        sections = load_sections(json.dumps(geojson), "code")
        scored, _ = score_sections(
            sections,
            [
                {
                    "osm_id": "node/1",
                    "name": "Cafe",
                    "category": "Traditional (Food & Beverage)",
                    "longitude": 9.005,
                    "latitude": 45.005,
                }
            ],
        )

        self.assertEqual(scored["total_places"].tolist(), [1, 0])
        self.assertGreater(
            scored.loc[0, "third_place_percentile"],
            scored.loc[1, "third_place_percentile"],
        )

    def test_overpass_query_includes_only_requested_category(self):
        query = build_overpass_query(
            (45.4, 9.0, 45.5, 9.2), ["Cultural Venues"]
        )

        self.assertIn("(theatre|cinema|arts_centre)", query)
        self.assertNotIn('"cafe"', query)

    @patch("milan_tpi.requests.post")
    def test_fetch_places_normalizes_overpass_nodes_and_way_centers(self, post):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "elements": [
                {
                    "type": "node",
                    "id": 12,
                    "lat": 45.46,
                    "lon": 9.18,
                    "tags": {"amenity": "cafe", "name": "Example Cafe"},
                },
                {
                    "type": "way",
                    "id": 34,
                    "center": {"lat": 45.47, "lon": 9.19},
                    "tags": {"leisure": "park"},
                },
            ]
        }
        post.return_value = response

        places = fetch_places(
            (45.4, 9.0, 45.5, 9.3),
            ["Traditional (Food & Beverage)", "Community Spaces"],
        )

        response.raise_for_status.assert_called_once_with()
        request = post.call_args
        self.assertEqual(request.kwargs["data"], build_overpass_query(
            (45.4, 9.0, 45.5, 9.3),
            ["Traditional (Food & Beverage)", "Community Spaces"],
        ))
        self.assertEqual(request.kwargs["headers"]["Accept"], "application/json")
        self.assertEqual(request.kwargs["headers"]["Content-Type"], "text/plain")
        self.assertIn("User-Agent", request.kwargs["headers"])
        self.assertIn("Referer", request.kwargs["headers"])
        self.assertEqual([place["osm_id"] for place in places], ["node/12", "way/34"])
        self.assertEqual(places[0]["name"], "Example Cafe")
        self.assertEqual(places[1]["category"], "Community Spaces")
        self.assertEqual(places[0]["activity"], "Cafes")
        self.assertEqual(places[0]["osm_tag"], "amenity=cafe")

    def test_activity_labels_cover_all_queried_osm_tags(self):
        queried_tags = {
            (key, value)
            for tag_groups in CATEGORY_TAGS.values()
            for key, values in tag_groups.items()
            for value in values
        }
        self.assertEqual(set(ACTIVITY_LABELS), queried_tags)

    @patch("milan_tpi.requests.post")
    def test_overpass_errors_include_server_capacity_details(self, post):
        response = Mock()
        response.status_code = 502
        response.text = "The query queue is full."
        post.return_value = response

        with self.assertRaisesRegex(requests.HTTPError, "queue is full"):
            fetch_places((45.4, 9.0, 45.5, 9.3), ["Cultural Venues"])

    def test_load_places_file_accepts_saved_json_and_csv(self):
        record = {
            "osm_id": "node/12",
            "name": "Example Cafe",
            "category": "Traditional (Food & Beverage)",
            "longitude": 9.18,
            "latitude": 45.46,
        }
        json_file = json.dumps({"places": [record]}).encode("utf-8")
        csv_file = (
            "osm_id,name,category,longitude,latitude\n"
            "node/12,Example Cafe,Traditional (Food & Beverage),9.18,45.46\n"
        ).encode("utf-8")

        loaded_json = load_places_file("places.json", json_file)
        loaded_csv = load_places_file("places.csv", csv_file)
        self.assertEqual(loaded_json[0]["osm_id"], record["osm_id"])
        self.assertEqual(loaded_json[0]["activity"], "Unknown activity")
        self.assertEqual(loaded_csv[0]["osm_tag"], "unknown")

    def test_load_places_file_rejects_invalid_coordinates(self):
        record = {
            "osm_id": "node/12",
            "name": "Example Cafe",
            "category": "Traditional (Food & Beverage)",
            "longitude": 999,
            "latitude": 45.46,
        }

        with self.assertRaisesRegex(ValueError, "invalid coordinates"):
            load_places_file("places.json", json.dumps([record]).encode("utf-8"))

    def test_bundled_milan_datasets_join_by_nil_id(self):
        project_dir = Path(__file__).parents[1]
        sections = load_sections(
            (project_dir / "dataset" / "nil.geojson").read_text(encoding="utf-8"),
            "ID_NIL",
        )
        statistics = load_neighborhood_stats(
            json.loads(
                (project_dir / "dataset" / "ds205_dati_quartieri_2011_2024_.json")
                .read_text(encoding="utf-8")
            )
        )
        joined = sections.merge(
            statistics, on="section_id", how="left", validate="one_to_one"
        )

        self.assertEqual(len(joined), 88)
        self.assertTrue(joined["population"].notna().all())
        self.assertEqual(joined["population_year"].unique().tolist(), [2024])


if __name__ == "__main__":
    unittest.main()
