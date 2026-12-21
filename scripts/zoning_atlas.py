"""Shared helpers for the zoning-atlas scripts (standard library only).

Used by fetch_zoning_atlas_ma.py (Massachusetts, Mercatus file, no stated
license), fetch_zoning_atlas_hi_mt.py (Hawaii and Montana, MIT-licensed GitHub
copies) and fetch_zoning_atlas_vt.py (Vermont, MIT). Field meanings follow the Mercatus NZA Data Dictionary; see
research/data/zoning-atlas-sources.md.
"""

import csv
import hashlib
import json
import math
import re
import struct
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DERIVED = ROOT / "data" / "derived"
ACRES_PER_SQM = 1 / 4046.8564224
TREATMENTS = ("allowed", "hearing", "prohibited", "nomention")


class Fetcher:
    """Download once into a raw folder, record (and optionally verify) SHA-256."""

    def __init__(self, raw: Path, agent: str = "housing-challenge-zoning/1.0"):
        self.raw, self.agent, self.checksums = raw, agent, []

    def __call__(self, url: str, name: str, sha256: str | None = None) -> Path:
        self.raw.mkdir(parents=True, exist_ok=True)
        path = self.raw / name
        if not path.exists():
            req = urllib.request.Request(url, headers={"User-Agent": self.agent})
            with urllib.request.urlopen(req, timeout=600) as resp, open(path, "wb") as out:
                while chunk := resp.read(1 << 20):
                    out.write(chunk)
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(1 << 20):
                h.update(chunk)
        digest = h.hexdigest()
        if sha256 and digest != sha256:
            raise SystemExit(f"{name}: SHA-256 {digest} does not match the pinned {sha256}")
        self.checksums.append((name, digest))
        return path

    def write_checksums(self):
        with open(self.raw / "CHECKSUMS.txt", "w") as f:
            for name, digest in self.checksums:
                f.write(f"{digest}  {name}\n")


def iter_features(fh, chunk: int = 1 << 22):
    """Yield each feature of a GeoJSON FeatureCollection without loading the
    whole file. `fh` is a text stream."""
    dec = json.JSONDecoder()
    buf = fh.read(chunk)
    while '"features"' not in buf:
        more = fh.read(chunk)
        if not more:
            return
        buf += more
    start = buf.index('"features"')
    while "[" not in buf[start:]:
        buf += fh.read(chunk)
    buf = buf[buf.index("[", start) + 1:]
    while True:
        buf = buf.lstrip().lstrip(",").lstrip()
        if buf.startswith("]"):
            return
        try:
            obj, end = dec.raw_decode(buf)
        except json.JSONDecodeError:
            more = fh.read(chunk)
            if not more:
                if not buf.strip():
                    return
                raise
            buf += more
            continue
        yield obj
        buf = buf[end:]


def _fetch_json(req: urllib.request.Request, timeout: int, attempts: int = 5) -> dict:
    """GET/POST JSON, retrying server errors (5xx), rate limits and timeouts with
    growing waits. Public ArcGIS services time out under load now and then."""
    import time
    import urllib.error
    for i in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429 or i == attempts - 1:
                raise
        except (TimeoutError, urllib.error.URLError):
            if i == attempts - 1:
                raise
        time.sleep(10 * 2 ** i)
    raise RuntimeError("unreachable")


def arcgis_layer_info(layer_url: str, agent: str = "housing-challenge-zoning/1.0") -> dict:
    """The layer's JSON description (fields, editingInfo.lastEditDate)."""
    req = urllib.request.Request(f"{layer_url}?f=json", headers={"User-Agent": agent})
    return _fetch_json(req, timeout=120)


def arcgis_records(layer_url: str, fields: list[str], cache: Path, where: str = "1=1",
                   page: int = 2000, agent: str = "housing-challenge-zoning/1.0") -> tuple[list[dict], str]:
    """Every record's attributes from an ArcGIS FeatureServer layer, without
    geometry, paged by OBJECTID. Only the named fields are requested, so fields
    we don't use (including any personal data) are never downloaded. The
    combined records are cached as JSON in `cache` and returned with their
    SHA-256, which changes whenever the publisher edits the layer."""
    if not cache.exists():
        records, offset = [], 0
        while True:
            q = urllib.parse.urlencode({
                "where": where, "outFields": ",".join(fields), "returnGeometry": "false",
                "orderByFields": "OBJECTID", "resultOffset": offset, "resultRecordCount": page, "f": "json"})
            req = urllib.request.Request(f"{layer_url}/query?{q}", headers={"User-Agent": agent})
            data = _fetch_json(req, timeout=300)
            if "error" in data:
                raise SystemExit(f"{layer_url}: {data['error']}")
            batch = [f["attributes"] for f in data.get("features", [])]
            records += batch
            if not data.get("exceededTransferLimit") and len(batch) < page:
                break
            offset += len(batch)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(records, sort_keys=True))
    text = cache.read_text()
    return json.loads(text), hashlib.sha256(text.encode()).hexdigest()


def arcgis_group_sums(layer_url: str, group_by: list[str], sum_field: str, cache: Path,
                      where: str = "1=1", agent: str = "housing-challenge-zoning/1.0") -> tuple[list[dict], str]:
    """Server-side aggregation: the count and sum of `sum_field` for each
    combination of `group_by` values. For layers too large to download
    (hundreds of thousands of polygons). Cached and hashed like
    arcgis_records."""
    if not cache.exists():
        stats = json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"},
                            {"statisticType": "sum", "onStatisticField": sum_field, "outStatisticFieldName": "area"}])
        rows, offset = [], 0
        while True:
            q = urllib.parse.urlencode({
                "where": where, "groupByFieldsForStatistics": ",".join(group_by), "outStatistics": stats,
                "orderByFields": ",".join(group_by), "resultOffset": offset, "resultRecordCount": 2000, "f": "json"})
            req = urllib.request.Request(f"{layer_url}/query", data=q.encode(),
                                         headers={"User-Agent": agent,
                                                  "Content-Type": "application/x-www-form-urlencoded"})
            data = _fetch_json(req, timeout=600)
            if "error" in data:
                raise SystemExit(f"{layer_url}: {data['error']}")
            batch = [f["attributes"] for f in data.get("features", [])]
            rows += batch
            if not data.get("exceededTransferLimit") or not batch:
                break
            offset += len(batch)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(rows, sort_keys=True))
    text = cache.read_text()
    return json.loads(text), hashlib.sha256(text.encode()).hexdigest()


def num(value) -> float | None:
    """A plain number, or None. Atlases store numbers as strings and use free
    text where a rule has no single value ("see 5.2", "1 per 3,000 sf"); those
    return None rather than a guess."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(",", "")
    if re.fullmatch(r"-?\d+(\.\d+)?|-?\.\d+", s):
        return float(s)
    return None


def allows(treatment: str) -> bool:
    """Allowed by right or with a public hearing (special permit)."""
    return treatment in ("allowed", "hearing")


def summarize(rows: list[dict]) -> dict:
    """Area-weighted status quo for a set of districts.

    Rows flagged extinct, overlay or skip are left out. Shares are of all zoned
    acres unless the name says otherwise. "sf" means acres where single-family
    homes may be built (by right or by hearing), the land an ADU or lot-level
    missing-middle reform would apply to. A metric whose field no row carries
    (the state's atlas doesn't collect it) is None, never 0."""
    live = [r for r in rows if not r["extinct"] and not r["overlay"] and not r.get("skip")]
    total = sum(r["acres"] for r in live)
    sf = [r for r in live if allows(r["f1_treatment"])]
    sf_acres = sum(r["acres"] for r in sf)

    def has(*keys):
        return any(all(k in r for k in keys) for r in live)

    def share(pred, among=live, denom=None, needs=()):
        if needs and not has(*needs):
            return None
        d = total if denom is None else denom
        return round(sum(r["acres"] for r in among if pred(r)) / d, 4) if d else None

    out = {
        "districts": len(live),
        "zoned_acres": round(total),
        "sf_acres": round(sf_acres),
        "share_sf": share(lambda r: True, sf),
    }
    for k in TREATMENTS:
        out[f"adu_{k}"] = share(lambda r, k=k: r["adu_treatment"] == k)
        out[f"adu_{k}_of_sf"] = share(lambda r, k=k: r["adu_treatment"] == k, sf, sf_acres)
    adu_ok = [r for r in live if allows(r["adu_treatment"])]
    adu_acres = sum(r["acres"] for r in adu_ok)
    out["adu_owner_required_of_adu"] = share(
        lambda r: r["adu_owner_required"] == 1, adu_ok, adu_acres, needs=("adu_owner_required",))
    for n in (1, 2, 3, 4):
        out[f"f{n}_allowed"] = share(lambda r, n=n: r[f"f{n}_treatment"] == "allowed")
        out[f"f{n}_hearing"] = share(lambda r, n=n: r[f"f{n}_treatment"] == "hearing")
    out["f2_allowed_of_sf"] = share(lambda r: r["f2_treatment"] == "allowed", sf, sf_acres)
    out["f4_allowed_of_sf"] = share(lambda r: r["f4_treatment"] == "allowed", sf, sf_acres)
    out["sf_only_by_right"] = share(
        lambda r: r["f1_treatment"] == "allowed" and r["f2_treatment"] != "allowed"
        and r["f3_treatment"] != "allowed" and r["f4_treatment"] != "allowed")
    out["minlot_ge_1ac_of_sf"] = share(
        lambda r: (r["f1_minlotacres"] or 0) >= 1, sf, sf_acres, needs=("f1_minlotacres",))
    out["minlot_unparsed_of_sf"] = share(
        lambda r: r["f1_minlotacres"] is None, sf, sf_acres, needs=("f1_minlotacres",))
    f4 = [r for r in live if allows(r["f4_treatment"])]
    f4_acres = sum(r["acres"] for r in f4)
    out["f4_park_ge2_per_2br_of_f4"] = share(
        lambda r: (r["f4_minparking_2br"] or 0) >= 2, f4, f4_acres, needs=("f4_minparking_2br",))
    out["f4_park_unparsed_of_f4"] = share(
        lambda r: r["f4_minparking_2br"] is None, f4, f4_acres, needs=("f4_minparking_2br",))
    out["f4_transit_required_of_f4"] = share(
        lambda r: r["f4_transit_required"] == 1, f4, f4_acres, needs=("f4_transit_required",))
    out["f1_park_ge2_of_sf"] = share(
        lambda r: (r["f1_minparking"] or 0) >= 2, sf, sf_acres, needs=("f1_minparking",))
    out["f1_park_unparsed_of_sf"] = share(
        lambda r: r["f1_minparking"] is None, sf, sf_acres, needs=("f1_minparking",))
    return out


def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


# --- Census county boundaries (cartographic boundary shapefile) -------------

def read_counties_shp(zip_path: Path, statefp: str) -> list[dict]:
    """Counties of one state from a Census cb_*_county_*.zip: GEOID, NAMELSAD,
    bounding box and rings (lists of (lon, lat)). Reads the .shp/.dbf pair
    directly; polygon records only."""
    with zipfile.ZipFile(zip_path) as z:
        shp_name = next(n for n in z.namelist() if n.endswith(".shp"))
        shp = z.read(shp_name)
        dbf = z.read(shp_name[:-4] + ".dbf")
    records = _dbf_records(dbf)
    out, pos, i = [], 100, 0
    while pos < len(shp):
        _, length = struct.unpack(">ii", shp[pos:pos + 8])
        body = shp[pos + 8:pos + 8 + 2 * length]
        pos += 8 + 2 * length
        rec = records[i]
        i += 1
        if rec["STATEFP"] != statefp or struct.unpack("<i", body[:4])[0] != 5:
            continue
        bbox = struct.unpack("<4d", body[4:36])
        nparts, npoints = struct.unpack("<ii", body[36:44])
        parts = list(struct.unpack(f"<{nparts}i", body[44:44 + 4 * nparts])) + [npoints]
        pts = struct.unpack(f"<{2 * npoints}d", body[44 + 4 * nparts:44 + 4 * nparts + 16 * npoints])
        rings = [[(pts[2 * k], pts[2 * k + 1]) for k in range(parts[j], parts[j + 1])] for j in range(nparts)]
        out.append({"geoid": rec["GEOID"], "name": rec["NAMELSAD"], "bbox": bbox, "rings": rings})
    return out


def _dbf_records(dbf: bytes) -> list[dict]:
    nrec, hlen, rlen = struct.unpack("<IHH", dbf[4:12])
    fields, off = [], 32
    while dbf[off] != 0x0D:
        name = dbf[off:off + 11].split(b"\0")[0].decode("ascii")
        fields.append((name, dbf[off + 16]))
        off += 32
    out = []
    for k in range(nrec):
        rec, p = {}, hlen + k * rlen + 1  # skip the deletion flag
        for name, width in fields:
            rec[name] = dbf[p:p + width].decode("utf-8", "replace").strip()
            p += width
        out.append(rec)
    return out


def point_in_rings(x: float, y: float, rings) -> bool:
    """Even-odd rule over all rings, so holes and multipart shapes work."""
    inside = False
    for ring in rings:
        n = len(ring)
        for a in range(n):
            x1, y1 = ring[a]
            x2, y2 = ring[(a + 1) % n]
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


EARTH_RADIUS_M = 6371007.2  # authalic sphere: equal area with the ellipsoid


def geometry_acres(geom: dict | None) -> float:
    """Area of a lon/lat (Multi)Polygon, for atlases without an acres field.
    Projects to a cylindrical equal-area plane, then uses the shoelace formula;
    holes are subtracted."""
    if not geom:
        return 0.0

    def ring_area(ring):
        pts = [(math.radians(p[0]), math.sin(math.radians(p[1]))) for p in ring]
        x0, y0 = pts[0]  # measure from the first vertex to keep precision
        pts = [(x - x0, y - y0) for x, y in pts]
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2

    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    unit = sum(ring_area(poly[0]) - sum(ring_area(h) for h in poly[1:]) for poly in polys)
    return unit * EARTH_RADIUS_M ** 2 * ACRES_PER_SQM


def geometry_points(geom: dict, limit: int = 60) -> list[tuple[float, float]]:
    """Up to `limit` vertices spread evenly over a (Multi)Polygon's rings."""
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    pts = [tuple(p[:2]) for poly in polys for ring in poly for p in ring]
    step = max(1, len(pts) // limit)
    return pts[::step][:limit]


def county_of(geom: dict | None, counties: list[dict]) -> str | None:
    """GEOID of the county holding most of a district's sampled vertices.
    Majority voting keeps districts drawn along a county line on the right side."""
    if not geom:
        return None
    votes: dict[str, int] = {}
    for x, y in geometry_points(geom):
        for c in counties:
            x0, y0, x1, y1 = c["bbox"]
            if x0 <= x <= x1 and y0 <= y <= y1 and point_in_rings(x, y, c["rings"]):
                votes[c["geoid"]] = votes.get(c["geoid"], 0) + 1
                break
    return max(votes, key=lambda g: (votes[g], g)) if votes else None
