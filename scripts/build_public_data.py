#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Build static web assets (COGs, GeoJSON vectors, and JSON stats) for the
Pan-Third Pole Glacier Historical Evolution Visualization Platform.

High-throughput parallel ETL supporting both small demo archives and large
multi-UTM regional ZIP archives (1,000–2,000+ glaciers × 100 years, 15+ GB)
without extracting source archives or writing temporary files to C:.

Recommended runtime (GDAL 3.13.3):
    $env:PATH = "D:\\a_lp\\Anybasin\\.runtime\\wise-flood-cog-gdal\\Library\\bin;" + $env:PATH
    D:\\a_lp\\Anybasin\\.runtime\\wise-flood-cog-gdal\\python.exe scripts/build_public_data.py \\
      --input "E:\\Data\\冰川数据\\required_delta_h_all.zip" \\
      --output "D:\\a_lp\\冰川\\glacier-viewer\\data"
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def _bootstrap_gdal_path() -> Optional[str]:
    """Ensure the active Python runtime's Library/bin is first on PATH (Windows conda/runtime)."""
    exe_dir = Path(sys.executable).resolve().parent
    candidates = [
        exe_dir / "Library" / "bin",
        exe_dir.parent / "Library" / "bin",
        exe_dir,
    ]
    ext = ".exe" if os.name == "nt" else ""
    for cand in candidates:
        gdalinfo = cand / f"gdalinfo{ext}"
        if gdalinfo.is_file():
            cand_str = str(cand)
            current_path = os.environ.get("PATH", "")
            if cand_str.lower() not in current_path.lower().split(os.pathsep):
                os.environ["PATH"] = cand_str + os.pathsep + current_path
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(cand_str)
                except OSError:
                    pass
            return str(gdalinfo)
    return shutil.which("gdalinfo")


GDALINFO_BIN = _bootstrap_gdal_path()

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()
osr.UseExceptions()

# Constants
NODATA_INT16 = -32768
INT16_MIN_VALID = -32767
INT16_MAX_VALID = 32767
ICE_DENSITY_KG_M3 = 850.0
DEFAULT_TOLERANCE_DEG = 0.00015
MIN_HOLE_AREA_DEG2 = 1e-8  # filters microscopic floating-point union slivers (< ~100 m^2)

COG_CREATION_OPTIONS = [
    "COMPRESS=DEFLATE",
    "PREDICTOR=2",
    "BLOCKSIZE=256",
    "OVERVIEWS=IGNORE_EXISTING",
    "OVERVIEW_RESAMPLING=AVERAGE",
    "SPARSE_OK=TRUE",
]


def format_scenario_label(scenario_key: Optional[str]) -> Optional[str]:
    if not scenario_key or scenario_key == "historical":
        return None
    m = re.fullmatch(r"ssp(\d)(\d)(\d)", scenario_key.lower())
    if m:
        return f"SSP{m.group(1)}-{m.group(2)}.{m.group(3)}"
    return scenario_key.upper()


class GlacierSource:
    """Read-only abstraction over either a ZIP archive or an unpacked glacier directory.

    Supports both historical-only layouts (``RGI60-xx.xxxxx/deltah/...``) and
    future scenario layouts (``RGI60-xx.xxxxx/future/<scenario>/deltah/...``).
    """

    def __init__(self, input_path: Path, scenario: str = "auto") -> None:
        self.input_path = input_path.resolve()
        self.requested_scenario = (scenario or "auto").strip().lower()
        self._zf: Optional[zipfile.ZipFile] = None
        self._is_zip = False
        self._glacier_roots: Dict[str, str] = {}
        self._deltah_rel: Dict[str, str] = {}
        self.selected_scenario: Optional[str] = None

        if self.input_path.is_file() and self.input_path.suffix.lower() == ".zip":
            self._is_zip = True
            self._zf = zipfile.ZipFile(self.input_path, mode="r")
            self._discover_zip_glaciers()
        elif self.input_path.is_dir():
            self._discover_dir_glaciers()
        else:
            raise FileNotFoundError(f"Input path is neither a ZIP file nor a directory: {self.input_path}")

        if not self._glacier_roots:
            raise RuntimeError(f"No glacier datasets (deltah/raster/pixel_delta_h_states.npz) found in {self.input_path}")

    def _resolve_candidates(
        self,
        candidates: Dict[str, Dict[str, Tuple[str, str]]],
    ) -> None:
        if not candidates:
            return

        all_future_scenarios = sorted(
            {
                scen
                for scen_map in candidates.values()
                for scen in scen_map.keys()
                if scen != "historical"
            }
        )

        chosen_future: Optional[str] = None
        if self.requested_scenario == "historical":
            chosen_future = None
        elif self.requested_scenario == "auto":
            if "ssp126" in all_future_scenarios:
                chosen_future = "ssp126"
            elif all_future_scenarios:
                chosen_future = all_future_scenarios[0]
        else:
            if self.requested_scenario in all_future_scenarios:
                chosen_future = self.requested_scenario
            else:
                raise RuntimeError(
                    f"Requested scenario '{self.requested_scenario}' not found; "
                    f"available future scenarios: {all_future_scenarios}"
                )

        self.selected_scenario = chosen_future

        for rgi_id, scen_map in sorted(candidates.items()):
            if chosen_future and chosen_future in scen_map:
                root, drel = scen_map[chosen_future]
            elif "historical" in scen_map and self.requested_scenario in ("auto", "historical"):
                root, drel = scen_map["historical"]
            else:
                first_key = sorted(scen_map.keys())[0]
                root, drel = scen_map[first_key]
            self._glacier_roots[rgi_id] = root
            self._deltah_rel[rgi_id] = drel

    def _discover_zip_glaciers(self) -> None:
        assert self._zf is not None
        future_re = re.compile(r"^(?:(.+)/)?([^/]+)/future/([^/]+)/deltah/raster/pixel_delta_h_states\.npz$")
        hist_re = re.compile(r"^(?:(.+)/)?([^/]+)/deltah/raster/pixel_delta_h_states\.npz$")
        candidates: Dict[str, Dict[str, Tuple[str, str]]] = defaultdict(dict)

        for name in self._zf.namelist():
            norm = name.replace("\\", "/").lstrip("/")
            fm = future_re.match(norm)
            if fm:
                parent, rgi_id, scen = fm.group(1), fm.group(2), fm.group(3).lower()
                root = f"{parent}/{rgi_id}" if parent else rgi_id
                candidates[rgi_id][scen] = (root, f"future/{fm.group(3)}/deltah")
                continue

            hm = hist_re.match(norm)
            if hm:
                parent, rgi_id = hm.group(1), hm.group(2)
                root = f"{parent}/{rgi_id}" if parent else rgi_id
                candidates[rgi_id]["historical"] = (root, "deltah")

        self._resolve_candidates(candidates)

    def _discover_dir_glaciers(self) -> None:
        marker = Path("deltah") / "raster" / "pixel_delta_h_states.npz"
        candidates: Dict[str, Dict[str, Tuple[str, str]]] = defaultdict(dict)

        for dirpath, dirnames, _filenames in os.walk(self.input_path):
            cur = Path(dirpath)
            if (cur / marker).is_file():
                if cur.parent.name.lower() == "future":
                    glacier_dir = cur.parent.parent
                    rgi_id = glacier_dir.name
                    scen = cur.name.lower()
                    candidates[rgi_id][scen] = (str(glacier_dir), f"future/{cur.name}/deltah")
                else:
                    rgi_id = cur.name
                    candidates[rgi_id]["historical"] = (str(cur), "deltah")
                dirnames[:] = [d for d in dirnames if d not in ("deltah", "__pycache__", ".git")]
                continue
            dirnames[:] = [d for d in dirnames if d not in ("deltah", "__pycache__", ".git")]

        self._resolve_candidates(candidates)

    def deltah_path(self, rgi_id: str, sub_rel: str) -> str:
        clean = sub_rel.replace("\\", "/").lstrip("/")
        return f"{self._deltah_rel[rgi_id]}/{clean}"

    def close(self) -> None:
        if self._zf is not None:
            self._zf.close()
            self._zf = None

    def __enter__(self) -> "GlacierSource":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    @property
    def glacier_ids(self) -> List[str]:
        return sorted(self._glacier_roots.keys())

    def exists(self, rgi_id: str, rel_path: str) -> bool:
        rel_norm = rel_path.replace("\\", "/").lstrip("/")
        if self._is_zip:
            assert self._zf is not None
            member = f"{self._glacier_roots[rgi_id]}/{rel_norm}"
            try:
                self._zf.getinfo(member)
                return True
            except KeyError:
                return False
        else:
            return (Path(self._glacier_roots[rgi_id]) / rel_norm).is_file()

    def read_bytes(self, rgi_id: str, rel_path: str) -> bytes:
        rel_norm = rel_path.replace("\\", "/").lstrip("/")
        if self._is_zip:
            assert self._zf is not None
            member = f"{self._glacier_roots[rgi_id]}/{rel_norm}"
            return self._zf.read(member)
        else:
            return (Path(self._glacier_roots[rgi_id]) / rel_norm).read_bytes()

    def read_text(self, rgi_id: str, rel_path: str) -> str:
        return self.read_bytes(rgi_id, rel_path).decode("utf-8-sig")

    def read_json(self, rgi_id: str, rel_path: str) -> Dict[str, Any]:
        return json.loads(self.read_text(rgi_id, rel_path))

    def file_path_if_local(self, rgi_id: str, rel_path: str) -> Optional[Path]:
        if self._is_zip:
            return None
        p = Path(self._glacier_roots[rgi_id]) / rel_path.replace("\\", "/").lstrip("/")
        return p if p.is_file() else None


def make_srs(crs_str: str) -> osr.SpatialReference:
    srs = osr.SpatialReference()
    srs.SetFromUserInput(crs_str)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return srs


def transform_bounds(bounds: Sequence[float], src_crs: str, dst_crs: str, densify_pts: int = 21) -> List[float]:
    """Transform a 2D bounding box [xmin, ymin, xmax, ymax] accurately by densifying edges."""
    src_srs = make_srs(src_crs)
    dst_srs = make_srs(dst_crs)
    if src_srs.IsSame(dst_srs):
        return [float(bounds[0]), float(bounds[1]), float(bounds[2]), float(bounds[3])]

    ct = osr.CoordinateTransformation(src_srs, dst_srs)
    xmin, ymin, xmax, ymax = [float(v) for v in bounds]
    xs = np.linspace(xmin, xmax, densify_pts)
    ys = np.linspace(ymin, ymax, densify_pts)
    edge_pts: List[Tuple[float, float]] = []
    for x in xs:
        edge_pts.append((float(x), ymin))
        edge_pts.append((float(x), ymax))
    for y in ys:
        edge_pts.append((xmin, float(y)))
        edge_pts.append((xmax, float(y)))

    pts_arr = np.asarray(edge_pts, dtype=np.float64)
    out = np.asarray(ct.TransformPoints(pts_arr), dtype=np.float64)
    return [float(out[:, 0].min()), float(out[:, 1].min()), float(out[:, 0].max()), float(out[:, 1].max())]


def round_coords(obj: Any, digits: int = 6) -> Any:
    if isinstance(obj, float):
        return round(obj, digits)
    if isinstance(obj, list):
        return [round_coords(item, digits) for item in obj]
    if isinstance(obj, dict):
        return {k: (round_coords(v, digits) if k == "coordinates" else v) for k, v in obj.items()}
    return obj


def clean_polygon_holes(geom: ogr.Geometry, min_hole_area: float = MIN_HOLE_AREA_DEG2) -> ogr.Geometry:
    gtype = ogr.GT_Flatten(geom.GetGeometryType())
    if gtype == ogr.wkbPolygon:
        out = ogr.Geometry(ogr.wkbPolygon)
        if geom.GetGeometryCount() == 0:
            return out
        out.AddGeometry(geom.GetGeometryRef(0).Clone())
        for idx in range(1, geom.GetGeometryCount()):
            ring = geom.GetGeometryRef(idx)
            ring_poly = ogr.Geometry(ogr.wkbPolygon)
            ring_poly.AddGeometry(ring.Clone())
            if ring_poly.GetArea() >= min_hole_area:
                out.AddGeometry(ring.Clone())
        return out
    if gtype == ogr.wkbMultiPolygon:
        out = ogr.Geometry(ogr.wkbMultiPolygon)
        for idx in range(geom.GetGeometryCount()):
            part = clean_polygon_holes(geom.GetGeometryRef(idx), min_hole_area)
            if not part.IsEmpty():
                out.AddGeometry(part)
        return out
    return geom


def normalize_polygonal(geom: ogr.Geometry) -> Optional[ogr.Geometry]:
    if geom is None or geom.IsEmpty():
        return None
    if not geom.IsValid():
        geom = geom.MakeValid()
    gtype = ogr.GT_Flatten(geom.GetGeometryType())
    if gtype in (ogr.wkbPolygon, ogr.wkbMultiPolygon):
        return geom
    if gtype == ogr.wkbGeometryCollection:
        mp = ogr.Geometry(ogr.wkbMultiPolygon)
        for i in range(geom.GetGeometryCount()):
            sub = geom.GetGeometryRef(i)
            st = ogr.GT_Flatten(sub.GetGeometryType())
            if st == ogr.wkbPolygon:
                mp.AddGeometry(sub.Clone())
            elif st == ogr.wkbMultiPolygon:
                for j in range(sub.GetGeometryCount()):
                    mp.AddGeometry(sub.GetGeometryRef(j).Clone())
        if mp.GetGeometryCount() == 0:
            return None
        if mp.GetGeometryCount() == 1:
            return mp.GetGeometryRef(0).Clone()
        return mp
    return None


def dissolve_gpkg_outline(
    source: GlacierSource,
    rgi_id: str,
    rel_gpkg: str,
    tolerance_deg: float = DEFAULT_TOLERANCE_DEG,
) -> Optional[ogr.Geometry]:
    if not source.exists(rgi_id, rel_gpkg):
        return None

    local_path = source.file_path_if_local(rgi_id, rel_gpkg)
    vsi_path: Optional[str] = None
    if local_path is not None:
        open_path = str(local_path)
    else:
        vsi_path = f"/vsimem/gpkg_{rgi_id}_{os.getpid()}.gpkg"
        gdal.FileFromMemBuffer(vsi_path, source.read_bytes(rgi_id, rel_gpkg))
        open_path = vsi_path

    try:
        ds = ogr.Open(open_path)
        if ds is None:
            return None
        lyr = ds.GetLayer(0)
        srs = lyr.GetSpatialRef()
        dst_srs = make_srs("EPSG:4326")
        ct: Optional[osr.CoordinateTransformation] = None
        if srs is not None:
            srs_copy = srs.Clone()
            srs_copy.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
            if not srs_copy.IsSame(dst_srs):
                ct = osr.CoordinateTransformation(srs_copy, dst_srs)

        gc = ogr.Geometry(ogr.wkbGeometryCollection)
        for feat in lyr:
            gm = feat.GetGeometryRef()
            if gm is None or gm.IsEmpty():
                continue
            clone = gm.Clone()
            if ct is not None:
                clone.Transform(ct)
            if not clone.IsValid():
                clone = clone.MakeValid()
            gc.AddGeometry(clone)
        ds = None
    finally:
        if vsi_path is not None:
            gdal.Unlink(vsi_path)

    if gc.GetGeometryCount() == 0:
        return None

    dissolved = gc.UnaryUnion()
    dissolved = normalize_polygonal(dissolved)
    if dissolved is None:
        return None
    dissolved = clean_polygon_holes(dissolved, MIN_HOLE_AREA_DEG2)
    simplified = dissolved.SimplifyPreserveTopology(tolerance_deg)
    simplified = normalize_polygonal(simplified)
    return simplified


def polygonize_active_mask(
    active_mask: np.ndarray,
    bounds: Sequence[float],
    res: Sequence[float],
    src_crs: str,
    tolerance_deg: float = DEFAULT_TOLERANCE_DEG,
) -> Optional[ogr.Geometry]:
    if not np.any(active_mask):
        return None

    rows, cols = active_mask.shape
    mask_u8 = active_mask.astype(np.uint8)

    src_srs = make_srs(src_crs)
    dst_srs = make_srs("EPSG:4326")
    ct = osr.CoordinateTransformation(src_srs, dst_srs)

    mem_r = gdal.GetDriverByName("MEM").Create("", cols, rows, 1, gdal.GDT_Byte)
    mem_r.SetGeoTransform((float(bounds[0]), float(res[0]), 0.0, float(bounds[3]), 0.0, -float(res[1])))
    mem_r.SetProjection(src_srs.ExportToWkt())
    band = mem_r.GetRasterBand(1)
    band.WriteArray(mask_u8)

    mem_v = ogr.GetDriverByName("MEM").CreateDataSource("")
    vlyr = mem_v.CreateLayer("extent", srs=src_srs, geom_type=ogr.wkbPolygon)
    vlyr.CreateField(ogr.FieldDefn("active", ogr.OFTInteger))
    gdal.Polygonize(band, band, vlyr, 0)

    gc = ogr.Geometry(ogr.wkbGeometryCollection)
    for feat in vlyr:
        gm = feat.GetGeometryRef()
        if gm is None or gm.IsEmpty():
            continue
        clone = gm.Clone()
        clone.Transform(ct)
        if not clone.IsValid():
            clone = clone.MakeValid()
        gc.AddGeometry(clone)

    mem_v = None
    mem_r = None

    if gc.GetGeometryCount() == 0:
        return None

    merged = gc.UnaryUnion()
    merged = normalize_polygonal(merged)
    if merged is None:
        return None
    merged = clean_polygon_holes(merged, MIN_HOLE_AREA_DEG2)
    simplified = merged.SimplifyPreserveTopology(tolerance_deg)
    simplified = normalize_polygonal(simplified)
    return simplified


def int16_hist_percentiles(
    hist: np.ndarray,
    scale: float,
    positive_only_percentiles: bool = False,
) -> Dict[str, float]:
    """Compute exact min, max, p2, p98 from a 65536-bin Int16 histogram (index = val + 32768)."""
    valid_hist = hist[1:]
    total = int(valid_hist.sum())
    if total == 0:
        return {"min": 0.0, "max": 0.0, "p2": 0.0, "p98": 0.0}

    nz = np.nonzero(valid_hist)[0]
    min_val = int(nz[0]) + 1 - 32768
    max_val = int(nz[-1]) + 1 - 32768

    if positive_only_percentiles:
        pos_hist = hist[32769:]
        pos_total = int(pos_hist.sum())
        if pos_total > 0:
            cdf = np.cumsum(pos_hist)
            p2_idx = int(np.searchsorted(cdf, max(1, int(math.ceil(0.02 * pos_total))), side="left"))
            p98_idx = int(np.searchsorted(cdf, max(1, int(math.ceil(0.98 * pos_total))), side="left"))
            p2_val = p2_idx + 1
            p98_val = p98_idx + 1
            return {
                "min": round(min_val * scale, 3),
                "max": round(max_val * scale, 3),
                "p2": round(p2_val * scale, 3),
                "p98": round(p98_val * scale, 3),
            }

    cdf = np.cumsum(valid_hist)
    p2_idx = int(np.searchsorted(cdf, max(1, int(math.ceil(0.02 * total))), side="left"))
    p98_idx = int(np.searchsorted(cdf, max(1, int(math.ceil(0.98 * total))), side="left"))
    p2_val = p2_idx + 1 - 32768
    p98_val = p98_idx + 1 - 32768

    return {
        "min": round(min_val * scale, 3),
        "max": round(max_val * scale, 3),
        "p2": round(p2_val * scale, 3),
        "p98": round(p98_val * scale, 3),
    }


def run_gdalinfo_json(cog_path: Path) -> Dict[str, Any]:
    if not GDALINFO_BIN:
        raise RuntimeError("gdalinfo executable not found; check GDAL 3.13.3 runtime PATH")
    proc = subprocess.run(
        [GDALINFO_BIN, "-json", "-mm", str(cog_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gdalinfo failed on {cog_path}: {(proc.stderr or proc.stdout).strip()}")
    return json.loads(proc.stdout)


def validate_cog_file(
    cog_path: Path,
    expected_bands: int,
    expected_size: Tuple[int, int],
    target_crs: str,
    band_ranges: Sequence[Tuple[float, float]],
    band_names: Sequence[str],
) -> Dict[str, Any]:
    """Strictly validate COG layout, overviews, CRS, NoData, and zero NoData bleed."""
    info = run_gdalinfo_json(cog_path)

    image_structure = (info.get("metadata") or {}).get("IMAGE_STRUCTURE") or {}
    if image_structure.get("LAYOUT") != "COG":
        raise ValueError(f"{cog_path.name}: IMAGE_STRUCTURE.LAYOUT is {image_structure.get('LAYOUT')!r}, expected 'COG'")

    size = info.get("size") or []
    if tuple(size) != expected_size:
        raise ValueError(f"{cog_path.name}: size {size} != expected {list(expected_size)}")

    wkt = (info.get("coordinateSystem") or {}).get("wkt") or ""
    actual_srs = osr.SpatialReference()
    actual_srs.ImportFromWkt(wkt)
    expected_srs = make_srs(target_crs)
    if not actual_srs.IsSame(expected_srs):
        raise ValueError(f"{cog_path.name}: CRS mismatch (expected {target_crs})")

    bands = info.get("bands") or []
    if len(bands) != expected_bands:
        raise ValueError(f"{cog_path.name}: band count {len(bands)} != {expected_bands}")

    needs_overviews = expected_size[0] > 256 or expected_size[1] > 256
    band_reports: List[Dict[str, Any]] = []
    for idx, b in enumerate(bands):
        if b.get("type") != "Int16":
            raise ValueError(f"{cog_path.name} band {idx + 1}: type {b.get('type')} != Int16")
        if b.get("noDataValue") != NODATA_INT16:
            raise ValueError(f"{cog_path.name} band {idx + 1}: noDataValue {b.get('noDataValue')} != {NODATA_INT16}")
        ovs = b.get("overviews") or []
        if needs_overviews and len(ovs) == 0:
            raise ValueError(f"{cog_path.name} band {idx + 1}: missing COG overviews")

        cmin = b.get("computedMin")
        cmax = b.get("computedMax")
        if cmin is None or cmax is None:
            raise ValueError(f"{cog_path.name} band {idx + 1}: no valid pixels found")
        lo, hi = band_ranges[idx]
        if cmin < lo or cmax > hi:
            raise ValueError(
                f"{cog_path.name} band {idx + 1} ({band_names[idx]}): min/max [{cmin}, {cmax}] "
                f"outside sane physical bounds [{lo}, {hi}] — possible NoData bleed!"
            )
        band_reports.append(
            {
                "band": idx + 1,
                "name": band_names[idx],
                "min": cmin,
                "max": cmax,
                "overviews": len(ovs),
            }
        )

    # Verify every overview level has zero NoData bleed
    ds = gdal.Open(str(cog_path))
    try:
        for b_idx in range(1, expected_bands + 1):
            bd = ds.GetRasterBand(b_idx)
            lo, hi = band_ranges[b_idx - 1]
            for ov_idx in range(bd.GetOverviewCount()):
                ov_arr = bd.GetOverview(ov_idx).ReadAsArray()
                valid = ov_arr[ov_arr != NODATA_INT16]
                if valid.size > 0:
                    omin = float(valid.min())
                    omax = float(valid.max())
                    if omin < lo or omax > hi:
                        raise ValueError(
                            f"{cog_path.name} band {b_idx} overview {ov_idx}: [{omin}, {omax}] "
                            f"outside [{lo}, {hi}] — NoData bleed in overview!"
                        )
    finally:
        ds = None

    return {
        "file": cog_path.name,
        "bytes": cog_path.stat().st_size,
        "size": list(expected_size),
        "layout": image_structure.get("LAYOUT"),
        "bands": band_reports,
    }


def safe_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def parse_accuracy_windows(source: GlacierSource, rgi_id: str) -> List[Dict[str, Any]]:
    rel = "accuracy_rank1.csv"
    if not source.exists(rgi_id, rel):
        return []
    rows = list(csv.DictReader(io.StringIO(source.read_text(rgi_id, rel))))
    out: List[Dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "window": str(r.get("window", "")).strip(),
                "observedMwePerYear": round(float(r["observed_mwe_per_year"]), 4),
                "simulatedMwePerYear": round(float(r["simulated_mwe_per_year"]), 4),
                "residualMwePerYear": round(float(r["residual_mwe_per_year"]), 4),
                "uncertaintyMwePerYear": round(float(r["observed_uncertainty_mwe_per_year"]), 4),
            }
        )
    return out


def parse_calibration_metrics(source: GlacierSource, rgi_id: str) -> Dict[str, Optional[float]]:
    rel = "nsga2_calibration.json"
    if not source.exists(rgi_id, rel):
        return {"fourWindowRmseMwe": None, "twentyYearRmseMwe": None, "r2": None}
    nc = source.read_json(rgi_id, rel)
    bm = nc.get("best_metrics") or {}
    pm = nc.get("plot_metrics") or {}
    four_rmse = safe_float(bm.get("four_window_rmse_mwe_per_year"))
    twenty_rmse = safe_float(bm.get("twenty_year_rmse_mwe_per_year"))
    r2 = safe_float(pm.get("four_window_r2"))
    if r2 is None:
        r2 = safe_float(pm.get("all_five_positions_r2"))
    return {
        "fourWindowRmseMwe": round(four_rmse, 4) if four_rmse is not None else None,
        "twentyYearRmseMwe": round(twenty_rmse, 4) if twenty_rmse is not None else None,
        "r2": round(r2, 4) if r2 is not None else None,
    }


def parse_annual_csv(source: GlacierSource, rgi_id: str) -> Dict[int, Dict[str, float]]:
    rel = source.deltah_path(rgi_id, "raster/pixel_delta_h_annual.csv")
    if not source.exists(rgi_id, rel):
        return {}
    rows = list(csv.DictReader(io.StringIO(source.read_text(rgi_id, rel))))
    out: Dict[int, Dict[str, float]] = {}
    for r in rows:
        yr = int(float(r["year"]))
        out[yr] = {
            "source_mass_balance_mmwe": float(r["source_mass_balance_mmwe"]),
            "area_start_m2": float(r["area_start_m2"]),
            "area_end_m2": float(r["area_end_m2"]),
            "volume_start_m3": float(r["volume_start_m3"]),
            "volume_end_m3": float(r["volume_end_m3"]),
            "mean_thickness_end_m": float(r["mean_thickness_end_m"]),
            "active_cells_end": float(r["active_cells_end"]),
        }
    return out


def extract_years_from_npz(npz_keys: Iterable[str]) -> List[int]:
    years: List[int] = []
    for k in npz_keys:
        m = re.fullmatch(r"thickness_(\d{4})", k)
        if m:
            years.append(int(m.group(1)))
    return sorted(years)


def write_json_atomic(path: Path, payload: Any, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.stem}-", suffix=".tmp", dir=str(path.parent))
    os.close(fd)
    tmp_path = Path(tmp)
    try:
        with tmp_path.open("w", encoding="utf-8") as fh:
            if compact:
                json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
            else:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        os.replace(str(tmp_path), str(path))
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def clean_generated_output(output_dir: Path) -> None:
    """Remove previously generated static assets and any stale temp folders."""
    for sub, pattern in [
        (output_dir / "cog", "*.cog.tif"),
        (output_dir / "vectors", "*.geojson"),
        (output_dir / "vectors" / "annual_extents", "*.geojson"),
        (output_dir / "stats" / "glaciers", "*.json"),
        (output_dir / "stats" / "years", "*.json"),
    ]:
        if sub.is_dir():
            for fp in sub.glob(pattern):
                if fp.is_file():
                    fp.unlink()
    stale_ext_dir = output_dir / "vectors" / "annual_extents"
    if stale_ext_dir.is_dir():
        try:
            stale_ext_dir.rmdir()
        except OSError:
            pass
    for tmp_cand in output_dir.glob(".etl_tmp*"):
        if tmp_cand.is_dir():
            shutil.rmtree(tmp_cand, ignore_errors=True)


# ---------------- Exact Precomputed Per-Glacier Reprojection Table ----------------

def _precompute_glacier_warp(
    bounds: Sequence[float],
    res_m: Sequence[float],
    src_crs: str,
    init_mask: np.ndarray,
    target_crs: str,
    unified_bounds: Sequence[float],
    pixel_res: float,
    expected_cols: int,
    expected_rows: int,
    resample_alg: str,
    ct_cache: Dict[Tuple[str, str], osr.CoordinateTransformation],
) -> Dict[str, Any]:
    """Precompute exact NoData-safe bilinear or nearest reprojection indices/weights
    from one glacier's native UTM grid onto the unified target grid.

    Because every year (2000..2099) shares the identical ``init_mask`` support,
    computing this table ONCE per glacier replaces 100 redundant GDAL warps per
    glacier with pure vectorized NumPy gather+blend (~20x faster, zero NoData bleed).
    """
    src_rows, src_cols = init_mask.shape
    b_dst = transform_bounds(bounds, src_crs, target_crs)

    x0 = max(0, int(math.floor((b_dst[0] - unified_bounds[0]) / pixel_res)) - 1)
    x1 = min(expected_cols, int(math.ceil((b_dst[2] - unified_bounds[0]) / pixel_res)) + 1)
    y0 = max(0, int(math.floor((unified_bounds[3] - b_dst[3]) / pixel_res)) - 1)
    y1 = min(expected_rows, int(math.ceil((unified_bounds[3] - b_dst[1]) / pixel_res)) + 1)

    if x1 <= x0 or y1 <= y0:
        return {"empty": True}

    cols_1d = np.arange(x0, x1, dtype=np.int64)
    rows_1d = np.arange(y0, y1, dtype=np.int64)
    tx = unified_bounds[0] + (cols_1d + 0.5) * pixel_res
    ty = unified_bounds[3] - (rows_1d + 0.5) * pixel_res
    grid_x, grid_y = np.meshgrid(tx, ty)
    grid_cols, grid_rows = np.meshgrid(cols_1d, rows_1d)

    flat_tx = grid_x.ravel()
    flat_ty = grid_y.ravel()
    flat_tcols = grid_cols.ravel()
    flat_trows = grid_rows.ravel()

    inv_key = (target_crs, src_crs)
    if inv_key not in ct_cache:
        ct_cache[inv_key] = osr.CoordinateTransformation(make_srs(target_crs), make_srs(src_crs))
    inv_ct = ct_cache[inv_key]

    pts = np.column_stack((flat_tx, flat_ty))
    transformed = np.asarray(inv_ct.TransformPoints(pts), dtype=np.float64)
    sx = transformed[:, 0]
    sy = transformed[:, 1]

    fc = (sx - float(bounds[0])) / float(res_m[0]) - 0.5
    fr = (float(bounds[3]) - sy) / float(res_m[1]) - 0.5

    in_extent = (fc >= -0.5) & (fc <= src_cols - 0.5) & (fr >= -0.5) & (fr <= src_rows - 0.5)
    if not np.any(in_extent):
        return {"empty": True}

    fc = fc[in_extent]
    fr = fr[in_extent]
    tcols = flat_tcols[in_extent]
    trows = flat_trows[in_extent]

    if resample_alg == "near":
        rn = np.rint(fr).astype(np.int32)
        cn = np.rint(fc).astype(np.int32)
        ok = (rn >= 0) & (rn < src_rows) & (cn >= 0) & (cn < src_cols)
        rn = rn[ok]
        cn = cn[ok]
        tcols = tcols[ok]
        trows = trows[ok]
        valid = init_mask[rn, cn]
        if not np.any(valid):
            return {"empty": True}
        si = (rn[valid] * src_cols + cn[valid]).astype(np.int32)
        flat_tidx = (trows[valid] * expected_cols + tcols[valid]).astype(np.uint32)
        return {
            "empty": False,
            "mode": "near",
            "flat_tidx": flat_tidx,
            "si": si,
        }

    # Exact NoData-aware bilinear interpolation
    c0 = np.floor(fc).astype(np.int32)
    r0 = np.floor(fr).astype(np.int32)
    dc = (fc - c0).astype(np.float32)
    dr = (fr - r0).astype(np.float32)
    c1 = c0 + 1
    r1 = r0 + 1

    r0_ok = (r0 >= 0) & (r0 < src_rows)
    r1_ok = (r1 >= 0) & (r1 < src_rows)
    c0_ok = (c0 >= 0) & (c0 < src_cols)
    c1_ok = (c1 >= 0) & (c1 < src_cols)

    r0c = np.clip(r0, 0, src_rows - 1)
    r1c = np.clip(r1, 0, src_rows - 1)
    c0c = np.clip(c0, 0, src_cols - 1)
    c1c = np.clip(c1, 0, src_cols - 1)

    m00 = r0_ok & c0_ok & init_mask[r0c, c0c]
    m01 = r0_ok & c1_ok & init_mask[r0c, c1c]
    m10 = r1_ok & c0_ok & init_mask[r1c, c0c]
    m11 = r1_ok & c1_ok & init_mask[r1c, c1c]

    w00 = ((1.0 - dr) * (1.0 - dc)) * m00
    w01 = ((1.0 - dr) * dc) * m01
    w10 = (dr * (1.0 - dc)) * m10
    w11 = (dr * dc) * m11
    w_sum = w00 + w01 + w10 + w11

    # Require >= 0.25 valid ice weight to preserve crisp edges without losing 1-px margins
    keep = w_sum >= 0.25
    if not np.any(keep):
        keep = w_sum > 0.0
    if not np.any(keep):
        return {"empty": True}

    inv_w = (1.0 / w_sum[keep]).astype(np.float32)
    return {
        "empty": False,
        "mode": "bilinear",
        "flat_tidx": (trows[keep] * expected_cols + tcols[keep]).astype(np.uint32),
        "si00": (r0c[keep] * src_cols + c0c[keep]).astype(np.int32),
        "si01": (r0c[keep] * src_cols + c1c[keep]).astype(np.int32),
        "si10": (r1c[keep] * src_cols + c0c[keep]).astype(np.int32),
        "si11": (r1c[keep] * src_cols + c1c[keep]).astype(np.int32),
        "w00": (w00[keep] * inv_w).astype(np.float32),
        "w01": (w01[keep] * inv_w).astype(np.float32),
        "w10": (w10[keep] * inv_w).astype(np.float32),
        "w11": (w11[keep] * inv_w).astype(np.float32),
    }


def _apply_warp_float32(warp: Dict[str, Any], src_flat: np.ndarray) -> np.ndarray:
    """Apply a precomputed warp table to a 1D float32 array where ~init_mask elements are 0."""
    if warp["mode"] == "near":
        return src_flat[warp["si"]]
    return (
        warp["w00"] * src_flat[warp["si00"]]
        + warp["w01"] * src_flat[warp["si01"]]
        + warp["w10"] * src_flat[warp["si10"]]
        + warp["w11"] * src_flat[warp["si11"]]
    )


def _apply_warp_with_mask(
    warp: Dict[str, Any],
    src_flat: np.ndarray,
    valid_flat: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Apply warp with an extra per-pixel validity mask (e.g. finite elevation pixels)."""
    if warp["mode"] == "near":
        si = warp["si"]
        return src_flat[si], valid_flat[si]
    w00 = warp["w00"] * valid_flat[warp["si00"]]
    w01 = warp["w01"] * valid_flat[warp["si01"]]
    w10 = warp["w10"] * valid_flat[warp["si10"]]
    w11 = warp["w11"] * valid_flat[warp["si11"]]
    w_sum = w00 + w01 + w10 + w11
    ok = w_sum > 0.0
    num = (
        w00 * src_flat[warp["si00"]]
        + w01 * src_flat[warp["si01"]]
        + w10 * src_flat[warp["si10"]]
        + w11 * src_flat[warp["si11"]]
    )
    out = np.zeros_like(num, dtype=np.float32)
    out[ok] = num[ok] / w_sum[ok]
    return out, ok


# ---------------- Phase 1 Parallel Worker ----------------

def _phase1_worker(args: Dict[str, Any]) -> Dict[str, Any]:
    """Process one ordered slice of glaciers in parallel:
    - Dissolve 2000 outlines to EPSG:4326 GeoJSON features
    - Compute exact UTM statistics and write per-glacier detail JSONs
    - Precompute per-glacier EPSG:3857 warp tables and flush compact sparse binary shards
    """
    worker_id: int = args["worker_id"]
    input_path = Path(args["input_path"])
    scenario: str = args["scenario"]
    rgi_slice: List[str] = args["rgi_slice"]
    all_years: List[int] = args["all_years"]
    frame_years: List[int] = args["frame_years"]
    frame_year_set = set(frame_years)
    target_crs: str = args["target_crs"]
    unified_bounds: List[float] = args["unified_bounds"]
    pixel_res: float = args["pixel_res"]
    expected_cols: int = args["expected_cols"]
    expected_rows: int = args["expected_rows"]
    resample_alg: str = args["resample_alg"]
    simplify_tol_deg: float = args["simplify_tol_deg"]
    shard_dir = Path(args["shard_dir"])
    glacier_stats_dir = Path(args["glacier_stats_dir"])

    shard_dir.mkdir(parents=True, exist_ok=True)
    glacier_stats_dir.mkdir(parents=True, exist_ok=True)

    outline_features: List[Dict[str, Any]] = []
    glacier_index_items: List[Dict[str, Any]] = []
    annual_year_rows: Dict[int, List[List[Any]]] = {yr: [] for yr in all_years}

    basin_init_area_m2 = 0.0
    basin_init_vol_m3 = 0.0
    basin_annual_acc: Dict[int, Dict[str, float]] = {
        yr: {
            "area_end_m2": 0.0,
            "volume_end_m3": 0.0,
            "delta_h_weighted_sum": 0.0,
            "init_area_weight_sum": 0.0,
            "mb_weighted_sum": 0.0,
            "area_start_weight_sum": 0.0,
            "active_cells": 0.0,
        }
        for yr in all_years
    }

    ct_cache: Dict[Tuple[str, str], osr.CoordinateTransformation] = {}

    # Batch flush buffers every FLUSH_BATCH glaciers to keep open FD count <= 2 and RAM modest
    FLUSH_BATCH = 20
    buf_coords: List[np.ndarray] = []
    buf_elev: List[np.ndarray] = []
    buf_years: Dict[int, List[np.ndarray]] = {yr: [] for yr in frame_years}
    total_warped_pixels = 0

    def flush_buffers() -> None:
        if not buf_coords:
            return
        with (shard_dir / "coords.bin").open("ab") as fh:
            for arr in buf_coords:
                fh.write(arr.tobytes())
        buf_coords.clear()

        with (shard_dir / "elev.bin").open("ab") as fh:
            for arr in buf_elev:
                fh.write(arr.tobytes())
        buf_elev.clear()

        for yr in frame_years:
            chunks = buf_years[yr]
            if chunks:
                with (shard_dir / f"y{yr}.bin").open("ab") as fh:
                    for arr in chunks:
                        fh.write(arr.tobytes())
                chunks.clear()

    with GlacierSource(input_path, scenario=scenario) as source:
        for local_idx, rgi_id in enumerate(rgi_slice, start=1):
            meta_rel = source.deltah_path(rgi_id, "elevation_band/run_metadata.json")
            if not source.exists(rgi_id, meta_rel):
                meta_rel = "deltah/elevation_band/run_metadata.json"
            run_meta = source.read_json(rgi_id, meta_rel)
            raster_meta = run_meta["thickness_extraction"]["raster"]
            src_crs = str(raster_meta["crs"])
            res_m = [float(raster_meta["resolution_m"][0]), float(raster_meta["resolution_m"][1])]
            bounds = [float(v) for v in raster_meta["bounds"]]
            expected_shape = tuple(int(v) for v in raster_meta["shape"])
            pixel_area_m2 = res_m[0] * res_m[1]
            display_name = str(run_meta.get("display_name") or rgi_id)

            meta_depletion_raw = (run_meta.get("summary") or {}).get("depletion_year")
            meta_depletion_year = int(meta_depletion_raw) if meta_depletion_raw is not None else None

            annual_csv = parse_annual_csv(source, rgi_id)
            accuracy_windows = parse_accuracy_windows(source, rgi_id)
            calibration_metrics = parse_calibration_metrics(source, rgi_id)

            npz_rel = source.deltah_path(rgi_id, "raster/pixel_delta_h_states.npz")
            local_npz = source.file_path_if_local(rgi_id, npz_rel)
            npz_ctx = np.load(local_npz) if local_npz is not None else np.load(io.BytesIO(source.read_bytes(rgi_id, npz_rel)))

            with npz_ctx as npz:
                years = extract_years_from_npz(npz.files)
                if years != all_years:
                    raise RuntimeError(f"{rgi_id}: year sequence {years[:3]}..{years[-1]} != expected {all_years[0]}..{all_years[-1]}")

                init_h = np.asarray(npz["initial_thickness_m"], dtype=np.float64)
                init_a = np.asarray(npz["initial_area_m2"], dtype=np.float64)
                init_s = np.asarray(npz["initial_surface_elevation_m"], dtype=np.float64)

                if init_h.shape != expected_shape:
                    raise RuntimeError(f"{rgi_id}: NPZ shape {init_h.shape} != run_metadata shape {expected_shape}")

                init_mask = np.isfinite(init_h) & (init_h > 0.0)
                if not np.any(init_mask):
                    raise RuntimeError(f"{rgi_id}: zero valid initial glacier pixels")

                init_h_valid = init_h[init_mask]
                init_a_valid = np.nan_to_num(init_a[init_mask], nan=pixel_area_m2)
                init_s_valid = init_s[init_mask]
                finite_s = init_s_valid[np.isfinite(init_s_valid)]

                if finite_s.size > 0:
                    elev_min_m = float(np.min(finite_s))
                    elev_max_m = float(np.max(finite_s))
                    elev_mean_m = float(np.mean(finite_s))
                else:
                    elev_min_m = elev_max_m = elev_mean_m = 0.0

                g_init_area_m2 = float(np.sum(init_a_valid))
                g_init_vol_m3 = float(np.sum(init_h_valid * init_a_valid))
                g_init_area_km2 = g_init_area_m2 / 1e6
                g_init_vol_km3 = g_init_vol_m3 / 1e9
                g_init_mass_gt = g_init_vol_km3 * (ICE_DENSITY_KG_M3 / 1000.0)
                g_init_mean_h = g_init_vol_m3 / g_init_area_m2 if g_init_area_m2 > 0 else 0.0

                basin_init_area_m2 += g_init_area_m2
                basin_init_vol_m3 += g_init_vol_m3

                # Dissolve initial outline from GPKG (fallback to raster mask polygonization)
                gpkg_rel = source.deltah_path(rgi_id, "elevation_band/initial_units.gpkg")
                if not source.exists(rgi_id, gpkg_rel):
                    gpkg_rel = "deltah/elevation_band/initial_units.gpkg"
                outline_geom = dissolve_gpkg_outline(source, rgi_id, gpkg_rel, simplify_tol_deg)
                if outline_geom is None:
                    outline_geom = polygonize_active_mask(init_mask, bounds, res_m, src_crs, simplify_tol_deg)
                if outline_geom is None:
                    raise RuntimeError(f"{rgi_id}: unable to construct 2000 initial outline geometry")

                env4326 = outline_geom.GetEnvelope()
                bbox4326 = [
                    round(float(env4326[0]), 6),
                    round(float(env4326[2]), 6),
                    round(float(env4326[1]), 6),
                    round(float(env4326[3]), 6),
                ]
                bbox3857 = [round(v, 2) for v in transform_bounds(bbox4326, "EPSG:4326", "EPSG:3857")]
                centroid = outline_geom.Centroid()
                center_lon = round(float(centroid.GetX()), 6)
                center_lat = round(float(centroid.GetY()), 6)

                outline_geom_json = round_coords(json.loads(outline_geom.ExportToJson()), 6)
                outline_features.append(
                    {
                        "type": "Feature",
                        "properties": {
                            "rgiId": rgi_id,
                            "displayName": display_name,
                            "areaInitKm2": round(g_init_area_km2, 4),
                            "centerLon": center_lon,
                            "centerLat": center_lat,
                        },
                        "geometry": outline_geom_json,
                    }
                )

                # Precompute exact warp table ONCE for this glacier
                warp = _precompute_glacier_warp(
                    bounds=bounds,
                    res_m=res_m,
                    src_crs=src_crs,
                    init_mask=init_mask,
                    target_crs=target_crs,
                    unified_bounds=unified_bounds,
                    pixel_res=pixel_res,
                    expected_cols=expected_cols,
                    expected_rows=expected_rows,
                    resample_alg=resample_alg,
                    ct_cache=ct_cache,
                )

                has_warp = not warp.get("empty", False)
                if has_warp:
                    buf_coords.append(warp["flat_tidx"])
                    total_warped_pixels += int(warp["flat_tidx"].size)

                    # Warp initial elevation safely
                    elev_valid_flat = (init_mask & np.isfinite(init_s)).ravel()
                    elev_src_flat = np.where(elev_valid_flat, init_s.ravel(), 0.0).astype(np.float32)
                    w_elev_f, w_elev_ok = _apply_warp_with_mask(warp, elev_src_flat, elev_valid_flat)
                    w_elev_i16 = np.full(w_elev_f.shape, NODATA_INT16, dtype=np.int16)
                    w_elev_i16[w_elev_ok] = np.clip(
                        np.rint(w_elev_f[w_elev_ok]), INT16_MIN_VALID, INT16_MAX_VALID
                    ).astype(np.int16)
                    buf_elev.append(w_elev_i16)

                # Reusable zero-masked flat work buffers for fast warping
                flat_mask = init_mask.ravel()
                b1_src = np.zeros(flat_mask.size, dtype=np.float32)
                b2_src = np.zeros(flat_mask.size, dtype=np.float32)
                b3_src = np.zeros(flat_mask.size, dtype=np.float32)

                g_annual_points: List[Dict[str, Any]] = []
                g_mb_values: List[float] = []
                prev_area_m2 = g_init_area_m2

                for yr in all_years:
                    h_yr = np.asarray(npz[f"thickness_{yr}"], dtype=np.float64)
                    a_yr = np.asarray(npz[f"area_{yr}"], dtype=np.float64)

                    h_valid = np.maximum(np.nan_to_num(h_yr[init_mask], nan=0.0), 0.0)
                    a_valid = np.maximum(np.nan_to_num(a_yr[init_mask], nan=0.0), 0.0)
                    dh_valid = h_valid - init_h_valid

                    area_end_m2 = float(np.sum(a_valid))
                    vol_end_m3 = float(np.sum(h_valid * a_valid))
                    mean_h_m = vol_end_m3 / area_end_m2 if area_end_m2 > 0.0 else 0.0
                    dh_weighted_sum = float(np.sum(dh_valid * init_a_valid))
                    mean_dh_m = dh_weighted_sum / g_init_area_m2 if g_init_area_m2 > 0.0 else 0.0
                    active_cells = int(np.count_nonzero((h_valid > 0.0) & (a_valid > 0.0)))

                    csv_row = annual_csv.get(yr)
                    if csv_row is not None:
                        mb_mwe = csv_row["source_mass_balance_mmwe"] / 1000.0
                        area_start_m2 = csv_row["area_start_m2"]
                    else:
                        prev_vol = g_init_vol_m3 if not g_annual_points else g_annual_points[-1]["volumeKm3"] * 1e9
                        area_start_m2 = prev_area_m2
                        mb_mwe = (
                            ((vol_end_m3 - prev_vol) * (ICE_DENSITY_KG_M3 / 1000.0)) / area_start_m2
                            if area_start_m2 > 0.0
                            else 0.0
                        )
                    prev_area_m2 = area_end_m2
                    g_mb_values.append(mb_mwe)

                    area_km2 = area_end_m2 / 1e6
                    vol_km3 = vol_end_m3 / 1e9
                    mass_gt = vol_km3 * (ICE_DENSITY_KG_M3 / 1000.0)
                    area_change_km2 = area_km2 - g_init_area_km2
                    area_change_pct = (area_change_km2 / g_init_area_km2 * 100.0) if g_init_area_km2 > 0 else 0.0
                    vol_change_pct = ((vol_km3 - g_init_vol_km3) / g_init_vol_km3 * 100.0) if g_init_vol_km3 > 0 else 0.0
                    h_change_pct = ((mean_h_m - g_init_mean_h) / g_init_mean_h * 100.0) if g_init_mean_h > 0 else 0.0

                    g_annual_points.append(
                        {
                            "year": yr,
                            "areaKm2": round(area_km2, 4),
                            "volumeKm3": round(vol_km3, 5),
                            "massGt": round(mass_gt, 5),
                            "meanThicknessM": round(mean_h_m, 2),
                            "meanDeltaHM": round(mean_dh_m, 2),
                            "areaChangeKm2": round(area_change_km2, 4),
                            "areaChangePct": round(area_change_pct, 2),
                            "volumeChangePct": round(vol_change_pct, 2),
                            "thicknessChangePct": round(h_change_pct, 2),
                            "massBalanceMwe": round(mb_mwe, 4),
                            "activeCells": active_cells,
                        }
                    )

                    acc = basin_annual_acc[yr]
                    acc["area_end_m2"] += area_end_m2
                    acc["volume_end_m3"] += vol_end_m3
                    acc["delta_h_weighted_sum"] += dh_weighted_sum
                    acc["init_area_weight_sum"] += g_init_area_m2
                    acc["mb_weighted_sum"] += mb_mwe * area_start_m2
                    acc["area_start_weight_sum"] += area_start_m2
                    acc["active_cells"] += active_cells

                    annual_year_rows[yr].append(
                        [
                            round(area_km2, 4),
                            round(area_change_pct, 2),
                            round(mean_dh_m, 2),
                            round(mean_h_m, 2),
                            active_cells,
                        ]
                    )

                    if has_warp and yr in frame_year_set:
                        b1_src[flat_mask] = (h_valid * 10.0).astype(np.float32)
                        b2_src[flat_mask] = (dh_valid * 10.0).astype(np.float32)
                        b3_src[flat_mask] = ((a_valid / pixel_area_m2) * 1000.0).astype(np.float32)

                        w_b1 = np.clip(np.rint(_apply_warp_float32(warp, b1_src)), 0, INT16_MAX_VALID).astype(np.int16)
                        w_b2 = np.clip(
                            np.rint(_apply_warp_float32(warp, b2_src)), INT16_MIN_VALID, INT16_MAX_VALID
                        ).astype(np.int16)
                        w_b3 = np.clip(np.rint(_apply_warp_float32(warp, b3_src)), 0, 1000).astype(np.int16)
                        packed = np.column_stack((w_b1, w_b2, w_b3))
                        buf_years[yr].append(packed)

            derived_depletion_year = next(
                (pt["year"] for pt in g_annual_points if pt["activeCells"] == 0),
                None,
            )
            depletion_year = meta_depletion_year if meta_depletion_year is not None else derived_depletion_year

            g_mean_mb = float(np.mean(g_mb_values)) if g_mb_values else 0.0
            g_cum_mb = float(np.sum(g_mb_values)) if g_mb_values else 0.0
            g_initial_obj = {
                "areaKm2": round(g_init_area_km2, 4),
                "volumeKm3": round(g_init_vol_km3, 5),
                "massGt": round(g_init_mass_gt, 5),
                "meanThicknessM": round(g_init_mean_h, 2),
            }

            glacier_index_items.append(
                {
                    "rgiId": rgi_id,
                    "displayName": display_name,
                    "centerLon": center_lon,
                    "centerLat": center_lat,
                    "bbox4326": bbox4326,
                    "bbox3857": bbox3857,
                    "elevMinM": round(elev_min_m, 1),
                    "elevMaxM": round(elev_max_m, 1),
                    "elevMeanM": round(elev_mean_m, 1),
                    "areaInitKm2": round(g_init_area_km2, 4),
                    "volumeInitKm3": round(g_init_vol_km3, 5),
                    "massInitGt": round(g_init_mass_gt, 5),
                    "meanThicknessInitM": round(g_init_mean_h, 2),
                    "meanAnnualMassBalanceMwe": round(g_mean_mb, 4),
                    "cumulativeMassBalanceMwe": round(g_cum_mb, 4),
                    "depletionYear": depletion_year,
                }
            )

            detail_payload = {
                "rgiId": rgi_id,
                "displayName": display_name,
                "centerLon": center_lon,
                "centerLat": center_lat,
                "elevMinM": round(elev_min_m, 1),
                "elevMaxM": round(elev_max_m, 1),
                "elevMeanM": round(elev_mean_m, 1),
                "initial": g_initial_obj,
                "meanAnnualMassBalanceMwe": round(g_mean_mb, 4),
                "depletionYear": depletion_year,
                "annual": g_annual_points,
                "accuracyWindows": accuracy_windows,
                "calibrationMetrics": calibration_metrics,
            }
            write_json_atomic(glacier_stats_dir / f"{rgi_id}.json", detail_payload, compact=True)

            if local_idx % FLUSH_BATCH == 0:
                flush_buffers()

        flush_buffers()

    return {
        "worker_id": worker_id,
        "shard_dir": str(shard_dir),
        "glacier_count": len(rgi_slice),
        "warped_pixels": total_warped_pixels,
        "outline_features": outline_features,
        "glacier_index_items": glacier_index_items,
        "annual_year_rows": annual_year_rows,
        "basin_init_area_m2": basin_init_area_m2,
        "basin_init_vol_m3": basin_init_vol_m3,
        "basin_annual_acc": basin_annual_acc,
    }


# ---------------- Phase 2 Parallel COG Assembly & Validation Worker ----------------

def _export_mem_to_cog(
    mem_ds: gdal.Dataset,
    dest_cog: Path,
    expected_bands: int,
    expected_size: Tuple[int, int],
    target_crs: str,
    band_ranges: Sequence[Tuple[float, float]],
    band_names: Sequence[str],
    gdal_threads: int,
) -> Dict[str, Any]:
    dest_cog.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_cog_str = tempfile.mkstemp(prefix=f".{dest_cog.stem}-", suffix=".cog.tif", dir=str(dest_cog.parent))
    os.close(fd)
    tmp_cog = Path(tmp_cog_str)
    try:
        opts = list(COG_CREATION_OPTIONS) + [f"NUM_THREADS={max(1, int(gdal_threads))}"]
        gdal.Translate(
            str(tmp_cog),
            mem_ds,
            format="COG",
            creationOptions=opts,
        )
        report = validate_cog_file(
            tmp_cog,
            expected_bands=expected_bands,
            expected_size=expected_size,
            target_crs=target_crs,
            band_ranges=band_ranges,
            band_names=band_names,
        )
        os.replace(str(tmp_cog), str(dest_cog))
        report["file"] = dest_cog.name
        return report
    finally:
        if tmp_cog.exists():
            tmp_cog.unlink()


def _phase2_elev_export(
    shard_dirs: Sequence[Path],
    dest_cog: Path,
    target_crs: str,
    unified_bounds: Sequence[float],
    pixel_res: float,
    expected_cols: int,
    expected_rows: int,
    gdal_threads: int,
) -> Dict[str, Any]:
    canvas = np.full(expected_rows * expected_cols, NODATA_INT16, dtype=np.int16)
    for sdir in shard_dirs:
        cpath = sdir / "coords.bin"
        epath = sdir / "elev.bin"
        if not cpath.is_file() or not epath.is_file():
            continue
        coords = np.fromfile(cpath, dtype=np.uint32)
        vals = np.fromfile(epath, dtype=np.int16)
        valid = vals != NODATA_INT16
        if np.any(valid):
            canvas[coords[valid]] = vals[valid]
        try:
            epath.unlink()
        except OSError:
            pass

    mem_ds = gdal.GetDriverByName("MEM").Create("", expected_cols, expected_rows, 1, gdal.GDT_Int16)
    mem_ds.SetGeoTransform((float(unified_bounds[0]), float(pixel_res), 0.0, float(unified_bounds[3]), 0.0, -float(pixel_res)))
    mem_ds.SetProjection(make_srs(target_crs).ExportToWkt())
    bd = mem_ds.GetRasterBand(1)
    bd.SetNoDataValue(NODATA_INT16)
    bd.SetDescription("elev_init_m")
    bd.WriteArray(canvas.reshape((expected_rows, expected_cols)))
    del canvas

    try:
        return _export_mem_to_cog(
            mem_ds=mem_ds,
            dest_cog=dest_cog,
            expected_bands=1,
            expected_size=(expected_cols, expected_rows),
            target_crs=target_crs,
            band_ranges=[(-500.0, 9000.0)],
            band_names=["elev_init_m"],
            gdal_threads=gdal_threads,
        )
    finally:
        mem_ds = None


def _phase2_year_worker(args: Dict[str, Any]) -> Dict[str, Any]:
    yr: int = args["year"]
    shard_dirs = [Path(p) for p in args["shard_dirs"]]
    dest_cog = Path(args["dest_cog"])
    target_crs: str = args["target_crs"]
    unified_bounds: List[float] = args["unified_bounds"]
    pixel_res: float = args["pixel_res"]
    expected_cols: int = args["expected_cols"]
    expected_rows: int = args["expected_rows"]
    gdal_threads: int = args["gdal_threads"]

    n_total = expected_rows * expected_cols
    b1 = np.full(n_total, NODATA_INT16, dtype=np.int16)
    b2 = np.full(n_total, NODATA_INT16, dtype=np.int16)
    b3 = np.full(n_total, NODATA_INT16, dtype=np.int16)

    for sdir in shard_dirs:
        cpath = sdir / "coords.bin"
        ypath = sdir / f"y{yr}.bin"
        if not cpath.is_file() or not ypath.is_file():
            continue
        coords = np.fromfile(cpath, dtype=np.uint32)
        vals = np.fromfile(ypath, dtype=np.int16).reshape((-1, 3))
        b1[coords] = vals[:, 0]
        b2[coords] = vals[:, 1]
        b3[coords] = vals[:, 2]
        # Immediately release this year's temp shard to keep peak disk minimal
        try:
            ypath.unlink()
        except OSError:
            pass

    # Compute 100% exact histograms directly on occupied pixels (skips 96%+ NoData pixels)
    occ = b1 != NODATA_INT16
    frame_hists = [
        np.bincount(b1[occ].astype(np.int32) + 32768, minlength=65536).astype(np.int64),
        np.bincount(b2[occ].astype(np.int32) + 32768, minlength=65536).astype(np.int64),
        np.bincount(b3[occ].astype(np.int32) + 32768, minlength=65536).astype(np.int64),
    ]
    del occ

    frame_stats = {
        "thickness": int16_hist_percentiles(frame_hists[0], 0.1, positive_only_percentiles=True),
        "deltaH": int16_hist_percentiles(frame_hists[1], 0.1),
        "coverage": int16_hist_percentiles(frame_hists[2], 0.1),
    }

    mem_ds = gdal.GetDriverByName("MEM").Create("", expected_cols, expected_rows, 3, gdal.GDT_Int16)
    mem_ds.SetGeoTransform((float(unified_bounds[0]), float(pixel_res), 0.0, float(unified_bounds[3]), 0.0, -float(pixel_res)))
    mem_ds.SetProjection(make_srs(target_crs).ExportToWkt())

    band_names = ["thickness_dm", "delta_h_dm", "coverage_permille"]
    for idx, (arr, bname) in enumerate(((b1, band_names[0]), (b2, band_names[1]), (b3, band_names[2])), start=1):
        bd = mem_ds.GetRasterBand(idx)
        bd.SetNoDataValue(NODATA_INT16)
        bd.SetDescription(bname)
        bd.WriteArray(arr.reshape((expected_rows, expected_cols)))
    del b1, b2, b3

    try:
        report = _export_mem_to_cog(
            mem_ds=mem_ds,
            dest_cog=dest_cog,
            expected_bands=3,
            expected_size=(expected_cols, expected_rows),
            target_crs=target_crs,
            band_ranges=[(0.0, 25000.0), (-25000.0, 25000.0), (0.0, 1000.0)],
            band_names=band_names,
            gdal_threads=gdal_threads,
        )
    finally:
        mem_ds = None

    return {
        "year": yr,
        "report": report,
        "frame_hists": frame_hists,
        "frame_stats": frame_stats,
    }


# ---------------- Main ETL Orchestrator ----------------

def build_public_data(
    input_path: Path,
    output_dir: Path,
    target_crs: str = "EPSG:3857",
    pixel_res: float = 30.0,
    resample_alg: str = "bilinear",
    simplify_tol_deg: float = DEFAULT_TOLERANCE_DEG,
    scenario: str = "auto",
    historical_end_year: int = 2019,
    future_step: int = 1,
    clean_output: bool = True,
    temp_dir: Optional[Path] = None,
    workers: Optional[int] = None,
    cog_workers: Optional[int] = None,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    output_dir = output_dir.resolve()
    cog_dir = output_dir / "cog"
    vec_dir = output_dir / "vectors"
    stats_dir = output_dir / "stats"
    glacier_stats_dir = stats_dir / "glaciers"
    year_stats_dir = stats_dir / "years"

    if clean_output:
        clean_generated_output(output_dir)

    for d in (cog_dir, vec_dir, stats_dir, glacier_stats_dir, year_stats_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Always keep temp workspace on target drive (never C:\Users\...\Temp!) and delete 100% on exit
    if temp_dir is not None:
        tmp_parent = temp_dir.resolve()
        tmp_parent.mkdir(parents=True, exist_ok=True)
    else:
        tmp_parent = output_dir
    tmp_root = Path(tempfile.mkdtemp(prefix=".etl_tmp_", dir=str(tmp_parent)))

    try:
        # ---------------- Phase 0: Fast Read-Only Metadata & Bounds Pre-Scan ----------------
        with GlacierSource(input_path, scenario=scenario) as source:
            glacier_ids = source.glacier_ids
            scenario_label = format_scenario_label(source.selected_scenario)
            print(
                f"[ETL] Discovered {len(glacier_ids)} glacier(s) in {input_path} "
                f"(scenario={scenario_label or 'Historical'})",
                flush=True,
            )

            source_crs_set: set[str] = set()
            target_bboxes: List[List[float]] = []

            for rgi_id in glacier_ids:
                meta_rel = source.deltah_path(rgi_id, "elevation_band/run_metadata.json")
                if not source.exists(rgi_id, meta_rel):
                    meta_rel = "deltah/elevation_band/run_metadata.json"
                run_meta = source.read_json(rgi_id, meta_rel)
                rm = run_meta["thickness_extraction"]["raster"]
                src_crs = str(rm["crs"])
                bounds = [float(v) for v in rm["bounds"]]
                source_crs_set.add(src_crs)
                target_bboxes.append(transform_bounds(bounds, src_crs, target_crs))

            # Inspect first glacier NPZ to establish canonical year sequence
            first_rgi = glacier_ids[0]
            first_npz_rel = source.deltah_path(first_rgi, "raster/pixel_delta_h_states.npz")
            local_first = source.file_path_if_local(first_rgi, first_npz_rel)
            first_ctx = (
                np.load(local_first)
                if local_first is not None
                else np.load(io.BytesIO(source.read_bytes(first_rgi, first_npz_rel)))
            )
            with first_ctx as npz0:
                all_years = extract_years_from_npz(npz0.files)
            if not all_years:
                raise RuntimeError(f"{first_rgi}: no thickness_YYYY arrays found in NPZ")

        step = max(1, int(future_step))
        frame_years = [
            yr
            for yr in all_years
            if yr <= historical_end_year
            or (yr - (historical_end_year + 1)) % step == 0
            or yr == all_years[-1]
        ]

        raw_xmin = min(b[0] for b in target_bboxes)
        raw_ymin = min(b[1] for b in target_bboxes)
        raw_xmax = max(b[2] for b in target_bboxes)
        raw_ymax = max(b[3] for b in target_bboxes)

        unified_bounds = [
            math.floor(raw_xmin / pixel_res) * pixel_res,
            math.floor(raw_ymin / pixel_res) * pixel_res,
            math.ceil(raw_xmax / pixel_res) * pixel_res,
            math.ceil(raw_ymax / pixel_res) * pixel_res,
        ]
        expected_cols = int(round((unified_bounds[2] - unified_bounds[0]) / pixel_res))
        expected_rows = int(round((unified_bounds[3] - unified_bounds[1]) / pixel_res))
        if expected_cols * expected_rows >= 2**32:
            raise RuntimeError(f"Unified grid {expected_cols}x{expected_rows} exceeds uint32 flat index limit")

        basin_extent_3857 = [round(v, 2) for v in transform_bounds(unified_bounds, target_crs, "EPSG:3857")]
        basin_extent_4326 = [round(v, 6) for v in transform_bounds(unified_bounds, target_crs, "EPSG:4326")]

        cpu_cnt = os.cpu_count() or 4
        p1_workers = workers if workers is not None else min(12, max(1, cpu_cnt // 2))
        p1_workers = max(1, min(p1_workers, len(glacier_ids)))
        p2_workers = cog_workers if cog_workers is not None else min(6, max(1, cpu_cnt // 4))
        p2_workers = max(1, min(p2_workers, len(frame_years)))
        gdal_threads = max(1, min(4, cpu_cnt // max(1, p2_workers)))

        print(
            f"[ETL] Unified {target_crs} grid @ {pixel_res}m: {expected_cols} x {expected_rows} px "
            f"| Years: {all_years[0]}-{all_years[-1]} ({len(frame_years)} COG frames) "
            f"| Workers: P1={p1_workers}, P2={p2_workers}x{gdal_threads}T "
            f"| Temp: {tmp_root}",
            flush=True,
        )

        # ---------------- Phase 1: Parallel Per-Glacier Stats, Outlines & Sparse Warp ----------------
        t_p1 = time.perf_counter()
        # Split glacier_ids into p1_workers contiguous sorted slices to preserve exact deterministic order
        chunk_size = math.ceil(len(glacier_ids) / p1_workers)
        worker_jobs: List[Dict[str, Any]] = []
        for wid in range(p1_workers):
            sl = glacier_ids[wid * chunk_size : (wid + 1) * chunk_size]
            if not sl:
                continue
            worker_jobs.append(
                {
                    "worker_id": wid,
                    "input_path": str(input_path.resolve()),
                    "scenario": scenario,
                    "rgi_slice": sl,
                    "all_years": all_years,
                    "frame_years": frame_years,
                    "target_crs": target_crs,
                    "unified_bounds": unified_bounds,
                    "pixel_res": pixel_res,
                    "expected_cols": expected_cols,
                    "expected_rows": expected_rows,
                    "resample_alg": resample_alg,
                    "simplify_tol_deg": simplify_tol_deg,
                    "shard_dir": str(tmp_root / f"w{wid:02d}"),
                    "glacier_stats_dir": str(glacier_stats_dir),
                }
            )

        p1_results_by_wid: Dict[int, Dict[str, Any]] = {}
        if len(worker_jobs) == 1 or len(glacier_ids) <= 8:
            for job in worker_jobs:
                res = _phase1_worker(job)
                p1_results_by_wid[res["worker_id"]] = res
        else:
            with concurrent.futures.ProcessPoolExecutor(max_workers=len(worker_jobs)) as pool:
                futs = {pool.submit(_phase1_worker, job): job["worker_id"] for job in worker_jobs}
                done_glaciers = 0
                for fut in concurrent.futures.as_completed(futs):
                    res = fut.result()
                    p1_results_by_wid[res["worker_id"]] = res
                    done_glaciers += res["glacier_count"]
                    print(
                        f"[ETL][Phase1] Shard w{res['worker_id']:02d} done "
                        f"({done_glaciers}/{len(glacier_ids)} glaciers, "
                        f"{res['warped_pixels']:,} warped px)",
                        flush=True,
                    )

        # Merge Phase 1 results strictly in sorted worker_id (= sorted glacier_ids) order
        outline_features: List[Dict[str, Any]] = []
        glacier_index_items: List[Dict[str, Any]] = []
        annual_year_rows: Dict[int, List[List[Any]]] = {yr: [] for yr in all_years}
        basin_init_area_m2 = 0.0
        basin_init_vol_m3 = 0.0
        basin_annual_acc: Dict[int, Dict[str, float]] = {
            yr: {
                "area_end_m2": 0.0,
                "volume_end_m3": 0.0,
                "delta_h_weighted_sum": 0.0,
                "init_area_weight_sum": 0.0,
                "mb_weighted_sum": 0.0,
                "area_start_weight_sum": 0.0,
                "active_cells": 0.0,
            }
            for yr in all_years
        }
        shard_dirs: List[Path] = []
        total_warped_px = 0

        for wid in sorted(p1_results_by_wid.keys()):
            res = p1_results_by_wid[wid]
            shard_dirs.append(Path(res["shard_dir"]))
            total_warped_px += int(res["warped_pixels"])
            outline_features.extend(res["outline_features"])
            glacier_index_items.extend(res["glacier_index_items"])
            basin_init_area_m2 += float(res["basin_init_area_m2"])
            basin_init_vol_m3 += float(res["basin_init_vol_m3"])
            for yr in all_years:
                annual_year_rows[yr].extend(res["annual_year_rows"][yr])
                dst_acc = basin_annual_acc[yr]
                src_acc = res["basin_annual_acc"][yr]
                for k in dst_acc:
                    dst_acc[k] += src_acc[k]

        print(
            f"[ETL][Phase1] Completed {len(glacier_ids)} glaciers in {time.perf_counter() - t_p1:.1f}s "
            f"(total warped pixels/frame: {total_warped_px:,})",
            flush=True,
        )

        # ---------------- Phase 2: Parallel COG Assembly, Export & Strict Validation ----------------
        t_p2 = time.perf_counter()
        cog_reports: List[Dict[str, Any]] = []

        elev_cog_path = cog_dir / "basin_elev_init.cog.tif"
        elev_report = _phase2_elev_export(
            shard_dirs=shard_dirs,
            dest_cog=elev_cog_path,
            target_crs=target_crs,
            unified_bounds=unified_bounds,
            pixel_res=pixel_res,
            expected_cols=expected_cols,
            expected_rows=expected_rows,
            gdal_threads=min(8, cpu_cnt),
        )
        cog_reports.append(elev_report)
        print(
            f"[COG] basin_elev_init.cog.tif OK ({elev_report['bytes'] / 1024:.1f} KB, "
            f"elev [{elev_report['bands'][0]['min']}, {elev_report['bands'][0]['max']}] m, "
            f"ovs={elev_report['bands'][0]['overviews']})",
            flush=True,
        )

        year_jobs = [
            {
                "year": yr,
                "shard_dirs": [str(p) for p in shard_dirs],
                "dest_cog": str(cog_dir / f"basin_{yr}.cog.tif"),
                "target_crs": target_crs,
                "unified_bounds": unified_bounds,
                "pixel_res": pixel_res,
                "expected_cols": expected_cols,
                "expected_rows": expected_rows,
                "gdal_threads": gdal_threads,
            }
            for yr in frame_years
        ]

        year_results: Dict[int, Dict[str, Any]] = {}
        if p2_workers == 1 or len(year_jobs) <= 2:
            for job in year_jobs:
                res = _phase2_year_worker(job)
                year_results[res["year"]] = res
        else:
            with concurrent.futures.ProcessPoolExecutor(max_workers=p2_workers) as pool:
                futs = {pool.submit(_phase2_year_worker, job): job["year"] for job in year_jobs}
                completed = 0
                for fut in concurrent.futures.as_completed(futs):
                    res = fut.result()
                    yr = res["year"]
                    year_results[yr] = res
                    completed += 1
                    if completed <= 3 or completed == len(year_jobs) or completed % 10 == 0 or yr == historical_end_year:
                        rep = res["report"]
                        fs = res["frame_stats"]
                        print(
                            f"[COG] ({completed}/{len(year_jobs)}) basin_{yr}.cog.tif OK "
                            f"({rep['bytes'] / (1024 * 1024):.2f} MB, "
                            f"H=[{fs['thickness']['min']}, {fs['thickness']['max']}]m, "
                            f"dH=[{fs['deltaH']['min']}, {fs['deltaH']['max']}]m, "
                            f"ovs={rep['bands'][0]['overviews']})",
                            flush=True,
                        )

        global_hists = [np.zeros(65536, dtype=np.int64) for _ in range(3)]
        manifest_frames: List[Dict[str, Any]] = []
        for yr in frame_years:
            res = year_results[yr]
            cog_reports.append(res["report"])
            for b_idx in range(3):
                global_hists[b_idx] += res["frame_hists"][b_idx]
            manifest_frames.append(
                {
                    "year": yr,
                    "cogUrl": f"/data/cog/basin_{yr}.cog.tif",
                    "yearStatsUrl": f"/data/stats/years/{yr}.json",
                    "stats": res["frame_stats"],
                }
            )

        print(f"[ETL][Phase2] Exported & validated {len(cog_reports)} COGs in {time.perf_counter() - t_p2:.1f}s", flush=True)

        # ---------------- Phase 3: Write Vectors, Slim Stats, Year Slices & Manifest ----------------
        write_json_atomic(
            vec_dir / "glacier_outlines_2000.geojson",
            {"type": "FeatureCollection", "features": outline_features},
            compact=True,
        )
        for yr in all_years:
            write_json_atomic(
                year_stats_dir / f"{yr}.json",
                {
                    "year": yr,
                    "columns": ["areaKm2", "areaChangePct", "meanDeltaHM", "meanThicknessM", "activeCells"],
                    "rows": annual_year_rows[yr],
                },
                compact=True,
            )

        basin_init_area_km2 = basin_init_area_m2 / 1e6
        basin_init_vol_km3 = basin_init_vol_m3 / 1e9
        basin_init_mass_gt = basin_init_vol_km3 * (ICE_DENSITY_KG_M3 / 1000.0)
        basin_init_mean_h = basin_init_vol_m3 / basin_init_area_m2 if basin_init_area_m2 > 0 else 0.0

        basin_annual_list: List[Dict[str, Any]] = []
        basin_mb_series: List[float] = []
        for yr in all_years:
            acc = basin_annual_acc[yr]
            area_km2 = acc["area_end_m2"] / 1e6
            vol_km3 = acc["volume_end_m3"] / 1e9
            mass_gt = vol_km3 * (ICE_DENSITY_KG_M3 / 1000.0)
            mean_h_m = acc["volume_end_m3"] / acc["area_end_m2"] if acc["area_end_m2"] > 0 else 0.0
            mean_dh_m = (
                acc["delta_h_weighted_sum"] / acc["init_area_weight_sum"]
                if acc["init_area_weight_sum"] > 0
                else 0.0
            )
            mb_mwe = (
                acc["mb_weighted_sum"] / acc["area_start_weight_sum"]
                if acc["area_start_weight_sum"] > 0
                else 0.0
            )
            basin_mb_series.append(mb_mwe)

            area_change_km2 = area_km2 - basin_init_area_km2
            area_change_pct = (area_change_km2 / basin_init_area_km2 * 100.0) if basin_init_area_km2 > 0 else 0.0
            vol_change_pct = ((vol_km3 - basin_init_vol_km3) / basin_init_vol_km3 * 100.0) if basin_init_vol_km3 > 0 else 0.0
            h_change_pct = ((mean_h_m - basin_init_mean_h) / basin_init_mean_h * 100.0) if basin_init_mean_h > 0 else 0.0

            basin_annual_list.append(
                {
                    "year": yr,
                    "areaKm2": round(area_km2, 4),
                    "volumeKm3": round(vol_km3, 5),
                    "massGt": round(mass_gt, 5),
                    "meanThicknessM": round(mean_h_m, 2),
                    "meanDeltaHM": round(mean_dh_m, 2),
                    "areaChangeKm2": round(area_change_km2, 4),
                    "areaChangePct": round(area_change_pct, 2),
                    "volumeChangePct": round(vol_change_pct, 2),
                    "thicknessChangePct": round(h_change_pct, 2),
                    "massBalanceMwe": round(mb_mwe, 4),
                    "activeCells": int(acc["active_cells"]),
                }
            )

        has_future = bool(all_years and all_years[-1] > historical_end_year)
        effective_hist_end = historical_end_year if has_future else None
        effective_scenario_label = scenario_label if has_future else None

        basin_summary = {
            "schemaVersion": "2.0",
            "glacierCount": len(glacier_ids),
            "years": all_years,
            "historicalEndYear": effective_hist_end,
            "scenarioLabel": effective_scenario_label,
            "initial": {
                "areaKm2": round(basin_init_area_km2, 4),
                "volumeKm3": round(basin_init_vol_km3, 5),
                "massGt": round(basin_init_mass_gt, 5),
                "meanThicknessM": round(basin_init_mean_h, 2),
            },
            "meanAnnualMassBalanceMwe": round(float(np.mean(basin_mb_series)), 4) if basin_mb_series else 0.0,
            "annual": basin_annual_list,
            "glaciers": glacier_index_items,
        }
        write_json_atomic(stats_dir / "basin_summary.json", basin_summary, compact=True)

        global_thickness = int16_hist_percentiles(global_hists[0], 0.1, positive_only_percentiles=True)
        global_delta_h = int16_hist_percentiles(global_hists[1], 0.1)
        global_coverage = int16_hist_percentiles(global_hists[2], 0.1)

        source_crs_label = ",".join(sorted(source_crs_set))
        manifest = {
            "schemaVersion": "2.0",
            "title": "泛第三极冰川历史演化可视化平台",
            "subtitle": "Glacier Historical Evolution Visualization Platform for the Pan-Third Pole",
            "crs": target_crs,
            "sourceCrs": source_crs_label,
            "iceDensityKgM3": int(ICE_DENSITY_KG_M3),
            "nodata": NODATA_INT16,
            "pixelResolutionM": int(pixel_res) if float(pixel_res).is_integer() else float(pixel_res),
            "basinExtent3857": basin_extent_3857,
            "basinExtent4326": basin_extent_4326,
            "years": frame_years,
            "historicalEndYear": effective_hist_end,
            "scenarioLabel": effective_scenario_label,
            "bands": {
                "thickness": {
                    "band": 1,
                    "scale": 0.1,
                    "unit": "m",
                    "label": "剩余冰厚 H_t (m)",
                    **global_thickness,
                },
                "deltaH": {
                    "band": 2,
                    "scale": 0.1,
                    "unit": "m",
                    "label": "累计厚度变化 ΔH (m)",
                    **global_delta_h,
                },
                "coverage": {
                    "band": 3,
                    "scale": 0.1,
                    "unit": "%",
                    "label": "冰川覆盖率 A_t (%)",
                    "min": 0,
                    "max": 100,
                    "p2": global_coverage["p2"],
                    "p98": global_coverage["p98"],
                },
            },
            "elevationCogUrl": "/data/cog/basin_elev_init.cog.tif",
            "initialOutlinesUrl": "/data/vectors/glacier_outlines_2000.geojson",
            "summaryUrl": "/data/stats/basin_summary.json",
            "glacierStatsUrlTemplate": "/data/stats/glaciers/{rgiId}.json",
            "annualYearStatsUrlTemplate": "/data/stats/years/{year}.json",
            "frames": manifest_frames,
        }
        write_json_atomic(output_dir / "manifest.json", manifest, compact=True)
    finally:
        if tmp_root.exists():
            shutil.rmtree(tmp_root, ignore_errors=True)
            if tmp_root.exists():
                print(f"[ETL][WARN] Temporary directory still exists: {tmp_root}", flush=True)
            else:
                print(f"[ETL] Cleaned temporary workspace ({tmp_root.name}): 0 bytes retained.", flush=True)

    elapsed = time.perf_counter() - t0
    total_bytes = sum(p.stat().st_size for p in output_dir.rglob("*") if p.is_file())
    print(
        f"[ETL] Completed in {elapsed:.1f}s. Final output size ({output_dir}): "
        f"{total_bytes / (1024 * 1024):.2f} MB ({total_bytes / (1024**3):.2f} GB)",
        flush=True,
    )
    return {
        "elapsedSec": round(elapsed, 2),
        "glacierCount": len(glacier_ids),
        "years": all_years,
        "frameYears": frame_years,
        "scenarioLabel": effective_scenario_label,
        "totalBytes": total_bytes,
        "cogCount": len(cog_reports),
        "cogReports": cog_reports,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    default_input = Path(r"d:\a_lp\冰川\glaciers.zip")
    default_output = Path(__file__).resolve().parent.parent / "public" / "data"

    parser = argparse.ArgumentParser(
        description="Build static COG, GeoJSON, and JSON web assets for the Glacier Visualization Platform."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=default_input,
        help="Read-only source ZIP archive or unpacked directory of glacier folders",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=default_output,
        help="Destination directory for generated static data",
    )
    parser.add_argument(
        "--temp-dir",
        type=Path,
        default=None,
        help="Parent directory for temporary ETL shards (default: <output>, never C: Temp)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Parallel worker count for Phase 1 glacier processing",
    )
    parser.add_argument(
        "--cog-workers",
        type=int,
        default=None,
        help="Parallel worker count for Phase 2 COG assembly & validation",
    )
    parser.add_argument(
        "--scenario",
        type=str,
        default="auto",
        help="Scenario to build: 'auto' (prefers future/ssp126), 'historical', or scenario folder name",
    )
    parser.add_argument(
        "--historical-end-year",
        type=int,
        default=2019,
        help="Final year of the historical period before projection begins (default: 2019)",
    )
    parser.add_argument(
        "--future-step",
        type=int,
        default=1,
        help="Frame export cadence (in years) after historical-end-year (default: 1)",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        help="Do not delete previously generated files in output directory before exporting",
    )
    parser.add_argument(
        "--target-crs",
        choices=["EPSG:3857", "EPSG:32646"],
        default="EPSG:3857",
        help="Target COG CRS (default: EPSG:3857)",
    )
    parser.add_argument(
        "--resolution",
        type=float,
        default=30.0,
        help="Target COG pixel resolution in meters (default: 30)",
    )
    parser.add_argument(
        "--resample",
        choices=["bilinear", "near"],
        default="bilinear",
        help="Resampling algorithm (default: bilinear)",
    )
    parser.add_argument(
        "--simplify-tol",
        type=float,
        default=DEFAULT_TOLERANCE_DEG,
        help="Topology-preserving simplification tolerance in degrees for GeoJSON vectors (default: 0.00015)",
    )
    args = parser.parse_args(argv)

    build_public_data(
        input_path=args.input,
        output_dir=args.output,
        target_crs=args.target_crs,
        pixel_res=args.resolution,
        resample_alg=args.resample,
        simplify_tol_deg=args.simplify_tol,
        scenario=args.scenario,
        historical_end_year=args.historical_end_year,
        future_step=args.future_step,
        clean_output=not args.no_clean,
        temp_dir=args.temp_dir,
        workers=args.workers,
        cog_workers=args.cog_workers,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
