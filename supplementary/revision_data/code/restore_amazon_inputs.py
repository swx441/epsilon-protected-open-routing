"""Restore the submitted evaluation sample from public data and cached road graphs."""
import argparse
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import re
from xml.etree import ElementTree as ET

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from summarize_reviewer_experiments import REPO, ROOT, read_csv, write_csv
from prepare_amazon_normalized import _ordered_stops, _parse_datetime, _stop_attributes

METROS = {"DLA": "Los_Angeles", "DBO": "Boston", "DCH": "Chicago",
          "DSE": "Seattle", "DAU": "Austin"}
GRAPH_COUNTS = {"Austin": 15941, "Boston": 134887, "Chicago": 160888,
                "Los_Angeles": 315749, "Seattle": 121766}
RECORDS = REPO / "records" / "section67_table20"
ROUTE_KEY = re.compile(rb'"(RouteID_[0-9a-f-]{36})"\s*:\s*\{')
EARTH_RADIUS = 6371009


def read_selected(path, wanted):
    """Find top-level route keys without decoding unneeded route records."""
    with path.open("rb") as source:
        import mmap
        with mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
            result = {}
            current_match = None
            for match in ROUTE_KEY.finditer(data):
                if current_match is not None:
                    end = match.start()
                    value = data[current_match.end() - 1:end].rstrip(b" \r\n\t,")
                    result[current_match[1].decode()] = json.loads(value)
                    if len(result) == len(wanted):
                        break
                    current_match = None
                if match[1].decode() in wanted:
                    current_match = match
            else:
                if current_match is not None:
                    value = data[current_match.end() - 1:].rstrip()[:-1].rstrip()
                    result[current_match[1].decode()] = json.loads(value)
    if wanted != result.keys():
        raise ValueError(f"{path.name}: {len(wanted - result.keys())} submitted routes missing")
    return result


def restore_time(raw, target):
    stop_rows, history = [], []
    records = read_csv(RECORDS / "jwl_alns_archive.csv")
    wanted = {row["route_id"] for row in records}
    official = {}
    for name in ("route_data", "package_data", "travel_times", "actual_sequences"):
        official[name] = read_selected(raw / f"eval_{name}.json", wanted)
        print(f"Extracted {name}: {len(official[name])} routes", flush=True)
    (target / "matrices").mkdir(parents=True, exist_ok=True)
    for route_id in sorted(wanted):
        route = official["route_data"][route_id]
        ordered = _ordered_stops(route, official["actual_sequences"][route_id])
        source = official["travel_times"][route_id]
        travel = [[float(source[start][end]) for end in ordered] for start in ordered]
        horizon = max(max(row) for row in travel) * len(ordered) * 2 + 3600
        departure = _parse_datetime(f"{route['date_YYYY_MM_DD']} {route['departure_time_utc']}")
        if departure is None:
            raise ValueError(f"Invalid departure for {route_id}")
        for i, stop_id in enumerate(ordered):
            early, late, service, urgency = (
                _stop_attributes(stop_id, official["package_data"][route_id], departure,
                                 horizon, travel[0][i]) if i else (0., horizon, 0., 0.))
            stop = route["stops"][stop_id]
            base = dict(route_id=route_id, stop_id=stop_id, sequence=i)
            history.append(base)
            stop_rows.append(dict(**base, tw_start=round(early, 3), tw_end=round(late, 3),
                                  service_seconds=round(service, 3), urgency=urgency,
                                  latitude=stop["lat"], longitude=stop["lng"],
                                  metro=METROS[route["station_code"][:3]]))
        (target / "matrices" / f"{route_id}.json").write_text(json.dumps(travel), encoding="utf-8")
    write_csv(target / "stops.csv", stop_rows)
    write_csv(target / "historical_routes.csv", history)


def sphere_coords(latlon):
    lat, lon = np.radians(np.asarray(latlon, dtype=float)).T
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


def metric_distances(chord_lengths):
    return 2 * EARTH_RADIUS * np.arcsin(np.clip(chord_lengths / 2, 0, 1))


def load_graph(path, count):
    ns = "{http://graphml.graphdrawing.org/xmlns}"
    keys, node_ids, coordinates, edges = {}, {}, [], {}
    root_graph = None
    for action, element in ET.iterparse(path, events=("start", "end")):
        if action == "start":
            if element.tag == ns + "graph":
                root_graph = element
                if element.get("edgedefault") != "directed":
                    raise ValueError(f"Expected directed graph: {path}")
            continue
        if element.tag == ns + "key":
            keys[element.get("id")] = element.get("attr.name")
        elif element.tag == ns + "node":
            data = {keys[item.get("key")]: item.text for item in element}
            node_ids[element.get("id")] = len(coordinates)
            coordinates.append((float(data["y"]), float(data["x"])))
            root_graph.remove(element)
        elif element.tag == ns + "edge":
            pair = (node_ids[element.get("source")], node_ids[element.get("target")])
            dist = next(float(item.text) for item in element if keys[item.get("key")] == "length")
            edges[pair] = min(edges.get(pair, dist), dist)
            root_graph.remove(element)
    if len(node_ids) != count:
        raise ValueError(f"{path.name}: expected {count} nodes, found {len(node_ids)}")
    x, y = np.asarray(list(edges)).T
    return sphere_coords(coordinates), csr_matrix((list(edges.values()), (x, y)), shape=(count, count))


def restore_distance(target, graph_dir, metro_filter=None):
    graph_dir = Path(graph_dir)
    if not graph_dir.is_dir():
        raise ValueError(f"Saved OSMnx graph directory does not exist: {graph_dir}")
    by_metro = defaultdict(lambda: defaultdict(list))
    for row in read_csv(target / "stops.csv"):
        by_metro[row["metro"]][row["route_id"]].append(row)
    diagnostics = []
    for metro, route_rows in sorted(by_metro.items()):
        if metro_filter is not None and metro != metro_filter:
            continue
        coordinates, graph = load_graph(graph_dir / f"metro_{metro}.graphml",
                                        GRAPH_COUNTS[metro])
        tree = cKDTree(coordinates)
        for route_id, rows in sorted(route_rows.items()):
            rows.sort(key=lambda row: int(row["sequence"]))
            points = sphere_coords([(float(row["latitude"]), float(row["longitude"])) for row in rows])
            chord, indices = tree.query(points)
            unique_nodes, inverse = np.unique(indices, return_inverse=True)
            distance = dijkstra(graph, indices=unique_nodes, directed=True)[:, indices][inverse]
            fallback = ~np.isfinite(distance)
            if np.any(fallback):
                first, second = np.where(fallback)
                distance[fallback] = 1.4 * metric_distances(np.linalg.norm(points[first] - points[second], axis=1))
            distance = np.vectorize(lambda d: round(float(d), 1), otypes=[float])(distance)
            np.fill_diagonal(distance, 0)
            (target / "matrices" / f"{route_id}.distance.json").write_text(
                json.dumps(distance.tolist()), encoding="utf-8")
            diagnostics.append(dict(route_id=route_id, metro=metro, nodes=len(rows),
                                    fallback_pairs=int(fallback.sum()),
                                    snap_distances=" ".join(map(str, metric_distances(chord)))))
        print(f"Restored road distance: {metro} / {len(route_rows)} routes", flush=True)
    write_csv(target / f"distance_diagnostics_{metro_filter or 'all'}.csv", diagnostics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--graph-dir", type=Path,
                        help="Directory containing the five original metro_*.graphml snapshots")
    parser.add_argument("--stage", choices=["time", "distance", "all"], default="all")
    parser.add_argument("--metro", choices=sorted(GRAPH_COUNTS))
    options = parser.parse_args()
    if options.stage in ("time", "all"):
        restore_time(options.raw, options.target)
    if options.stage in ("distance", "all"):
        if options.graph_dir is None:
            parser.error("--graph-dir is required when --stage is distance or all")
        restore_distance(options.target, options.graph_dir, options.metro)
