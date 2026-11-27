#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Build static web assets (COGs, GeoJSON vectors, and JSON stats) for the
Pan-Third Pole Glacier Historical Evolution Visualization Platform.

Supports both a read-only ZIP archive (e.g. ``冰川展示.zip``) and an unpacked
directory of up to 2,000+ glacier folders across multiple UTM zones.

Recommended runtime (GDAL 3.13.3):
    $env:PATH = "D:\\a_lp\\Anybasin\\.runtime\\wise-flood-cog-gdal\\Library\\bin;" + $env:PATH
    D:\\a_lp\\Anybasin\\.runtime\\wise-flood-cog-gdal\\python.exe scripts/build_public_data.py
"""
from __future__ import annotations

import argparse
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
        # Maps rgi_id -> glacier root prefix (e.g. "RGI60-13.00607" or "D:/.../RGI60-13.00607")
        self._glacier_roots: Dict[str, str] = {}
        # Maps rgi_id -> relative deltah prefix inside glacier root (e.g. "future/ssp126/deltah" or "deltah")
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
        """Select one consistent scenario per glacier from discovered candidates.

        ``candidates[rgi_id][scenario_key] = (glacier_root, deltah_rel_prefix)``
        """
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
                # Fallback to first available entry for this glacier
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
                # Detect whether `cur` is `<glacier>/future/<scen>` or `<glacier>`
                if cur.parent.name.lower() == "future":
                    glacier_dir = cur.parent.parent
                    rgi_id = glacier_dir.name
                    scen = cur.name.lower()
                    candidates[rgi_id][scen] = (str(glacier_dir), f"future/{cur.name}/deltah")
                else:
                    rgi_id = cur.name
                    candidates[rgi_id]["historical"] = (str(cur), "deltah")
                # Keep walking into `future/` if present inside a glacier folder, but skip `deltah/`
                dirnames[:] = [d for d in dirnames if d not in ("deltah", "__pycache__", ".git")]
                continue
            dirnames[:] = [d for d in dirnames if d not in ("deltah", "__pycache__", ".git")]

        self._resolve_candidates(candidates)

    def deltah_path(self, rgi_id: str, sub_rel: str) -> str:
        """Resolve a path relative to the glacier's selected deltah directory."""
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

    tx_list: List[float] = []
    ty_list: List[float] = []
    for x, y in edge_pts:
        tx, ty, _ = ct.TransformPoint(x, y)
        tx_list.append(tx)
        ty_list.append(ty)
    return [min(tx_list), min(ty_list), max(tx_list), max(ty_list)]


def round_coords(obj: Any, digits: int = 6) -> Any:
    """Recursively round GeoJSON coordinate arrays to keep file size compact."""
    if isinstance(obj, float):
        return round(obj, digits)
    if isinstance(obj, list):
        return [round_coords(item, digits) for item in obj]
    if isinstance(obj, dict):
        return {k: (round_coords(v, digits) if k == "coordinates" else v) for k, v in obj.items()}
    return obj


def clean_polygon_holes(geom: ogr.Geometry, min_hole_area: float = MIN_HOLE_AREA_DEG2) -> ogr.Geometry:
    """Remove microscopic floating-point sliver interior rings while keeping genuine nunataks."""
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
    """Ensure geometry is a valid Polygon or MultiPolygon (dropping stray lines/points)."""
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
    """Dissolve elevation-band polygons from initial_units.gpkg into one simplified EPSG:4326 geometry."""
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
    """Polygonize a boolean active-ice raster mask, reproject to EPSG:4326, and simplify."""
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
    # Passing `band` as maskBand ensures only pixels with value != 0 are polygonized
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


def write_temp_geotiff(
    out_path: Path,
    bands_data: Sequence[np.ndarray],
    band_names: Sequence[str],
    bounds: Sequence[float],
    res: Sequence[float],
    src_crs: str,
    nodata: int = NODATA_INT16,
) -> None:
    """Write a compact tiled Int16 temporary GeoTIFF for one glacier."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows, cols = bands_data[0].shape
    srs = make_srs(src_crs)

    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(
        str(out_path),
        cols,
        rows,
        len(bands_data),
        gdal.GDT_Int16,
        options=["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES", "SPARSE_OK=TRUE"],
    )
    ds.SetGeoTransform((float(bounds[0]), float(res[0]), 0.0, float(bounds[3]), 0.0, -float(res[1])))
    ds.SetProjection(srs.ExportToWkt())
    for idx, (arr, name) in enumerate(zip(bands_data, band_names), start=1):
        bd = ds.GetRasterBand(idx)
        bd.SetNoDataValue(nodata)
        bd.SetDescription(name)
        bd.WriteArray(arr)
    ds.FlushCache()
    ds = None


def int16_hist_percentiles(
    hist: np.ndarray,
    scale: float,
    positive_only_percentiles: bool = False,
) -> Dict[str, float]:
    """Compute exact min, max, p2, p98 from a 65536-bin Int16 histogram (index = val + 32768)."""
    # Exclude index 0 which corresponds to NODATA_INT16 = -32768
    valid_hist = hist[1:]
    total = int(valid_hist.sum())
    if total == 0:
        return {"min": 0.0, "max": 0.0, "p2": 0.0, "p98": 0.0}

    nz = np.nonzero(valid_hist)[0]
    min_val = int(nz[0]) + 1 - 32768
    max_val = int(nz[-1]) + 1 - 32768

    if positive_only_percentiles:
        # Index 32768 in hist corresponds to value 0; index 32769+ is strictly positive (> 0)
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


def accumulate_cog_band_hists(cog_path: Path, expected_bands: int) -> List[np.ndarray]:
    """Read a COG cleanly block-by-block and return exact Int16 histograms per band."""
    ds = gdal.Open(str(cog_path))
    if ds is None:
        raise RuntimeError(f"Failed to open COG for histogram computation: {cog_path}")
    hists = [np.zeros(65536, dtype=np.int64) for _ in range(expected_bands)]
    xsize = ds.RasterXSize
    ysize = ds.RasterYSize
    strip_h = 512

    for b_idx in range(1, expected_bands + 1):
        band = ds.GetRasterBand(b_idx)
        h = hists[b_idx - 1]
        for y0 in range(0, ysize, strip_h):
            h_cur = min(strip_h, ysize - y0)
            arr = band.ReadAsArray(0, y0, xsize, h_cur)
            if arr is None:
                continue
            shifted = arr.astype(np.int32).ravel() + 32768
            h += np.bincount(shifted, minlength=65536)
    ds = None
    return hists


def run_gdalinfo_json(cog_path: Path) -> Dict[str, Any]:
    """Run ``gdalinfo -json -mm`` (matching cog_exporter.py validation standard)."""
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

    # Verify CRS matches target_crs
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

    # Also verify every overview level for zero NoData bleed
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


def warp_and_export_cog(
    crs_to_tifs: Dict[str, List[Path]],
    dest_cog: Path,
    work_dir: Path,
    target_crs: str,
    unified_bounds: Sequence[float],
    pixel_res: float,
    resample_alg: str,
    band_names: Sequence[str],
    band_ranges: Sequence[Tuple[float, float]],
) -> Dict[str, Any]:
    """Mosaic per-CRS VRTs, warp onto the unified target grid, export validated COG atomically."""
    vrt_paths: List[str] = []
    for crs_key in sorted(crs_to_tifs.keys()):
        tifs = [str(p) for p in sorted(crs_to_tifs[crs_key])]
        safe_crs = re.sub(r"[^A-Za-z0-9_-]+", "_", crs_key)
        vrt_path = work_dir / f"src_{safe_crs}.vrt"
        gdal.BuildVRT(
            str(vrt_path),
            tifs,
            srcNodata=NODATA_INT16,
            VRTNodata=NODATA_INT16,
            resolution="highest",
        )
        vrt_paths.append(str(vrt_path))

    warped_tif = work_dir / "warped.tif"
    expected_cols = int(round((unified_bounds[2] - unified_bounds[0]) / pixel_res))
    expected_rows = int(round((unified_bounds[3] - unified_bounds[1]) / pixel_res))

    gdal.Warp(
        str(warped_tif),
        vrt_paths,
        dstSRS=target_crs,
        outputBounds=list(unified_bounds),
        width=expected_cols,
        height=expected_rows,
        resampleAlg=resample_alg,
        srcNodata=NODATA_INT16,
        dstNodata=NODATA_INT16,
        outputType=gdal.GDT_Int16,
        format="GTiff",
        creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=2", "SPARSE_OK=TRUE"],
        multithread=True,
    )

    # Restore descriptive band names on warped GeoTIFF so COG inherits them
    wds = gdal.Open(str(warped_tif), gdal.GA_Update)
    for idx, bname in enumerate(band_names, start=1):
        bd = wds.GetRasterBand(idx)
        bd.SetDescription(bname)
        bd.SetNoDataValue(NODATA_INT16)
    wds.FlushCache()
    wds = None

    dest_cog.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_cog_str = tempfile.mkstemp(prefix=f".{dest_cog.stem}-", suffix=".cog.tif", dir=str(dest_cog.parent))
    os.close(fd)
    tmp_cog = Path(tmp_cog_str)
    try:
        gdal.Translate(
            str(tmp_cog),
            str(warped_tif),
            format="COG",
            creationOptions=COG_CREATION_OPTIONS,
        )
        report = validate_cog_file(
            tmp_cog,
            expected_bands=len(band_names),
            expected_size=(expected_cols, expected_rows),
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
    """Remove previously generated static assets inside public/data before a fresh build."""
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

    with GlacierSource(input_path, scenario=scenario) as source:
        glacier_ids = source.glacier_ids
        scenario_label = format_scenario_label(source.selected_scenario)
        print(
            f"[ETL] Discovered {len(glacier_ids)} glacier(s) in {input_path} "
            f"(scenario={scenario_label or 'Historical'})"
        )

        all_years: Optional[List[int]] = None
        frame_years: Optional[List[int]] = None
        source_crs_set: set[str] = set()
        target_bboxes: List[List[float]] = []

        # 2000 initial outline GeoJSON feature list (loaded once at startup)
        outline_features: List[Dict[str, Any]] = []
        # Compact per-year columnar rows indexed identically to glacier_index_items:
        # [areaKm2, areaChangePct, meanDeltaHM, meanThicknessM, activeCells]
        annual_year_rows: Dict[int, List[List[Any]]] = defaultdict(list)

        # Basin-level exact UTM accumulators
        basin_init_area_m2 = 0.0
        basin_init_vol_m3 = 0.0
        basin_annual_acc: Dict[int, Dict[str, float]] = {}

        glacier_index_items: List[Dict[str, Any]] = []
        glacier_detail_payloads: Dict[str, Dict[str, Any]] = {}

        with tempfile.TemporaryDirectory(prefix="glacier_etl_") as tmp_root_str:
            tmp_root = Path(tmp_root_str)
            elev_tifs_by_crs: Dict[str, List[Path]] = defaultdict(list)
            frame_tifs_by_year_crs: Dict[int, Dict[str, List[Path]]] = defaultdict(lambda: defaultdict(list))

            # ---------------- Phase 1: Per-glacier streaming pass ----------------
            for idx, rgi_id in enumerate(glacier_ids, start=1):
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

                source_crs_set.add(src_crs)
                target_bboxes.append(transform_bounds(bounds, src_crs, target_crs))

                annual_csv = parse_annual_csv(source, rgi_id)
                accuracy_windows = parse_accuracy_windows(source, rgi_id)
                calibration_metrics = parse_calibration_metrics(source, rgi_id)

                # Load NPZ from bytes (ZIP) or file path (dir)
                npz_rel = source.deltah_path(rgi_id, "raster/pixel_delta_h_states.npz")
                local_npz = source.file_path_if_local(rgi_id, npz_rel)
                npz_ctx = np.load(local_npz) if local_npz is not None else np.load(io.BytesIO(source.read_bytes(rgi_id, npz_rel)))
                with npz_ctx as npz:
                    years = extract_years_from_npz(npz.files)
                    if not years:
                        raise RuntimeError(f"{rgi_id}: no thickness_YYYY arrays found in NPZ")
                    if all_years is None:
                        all_years = years
                        step = max(1, int(future_step))
                        frame_years = [
                            yr
                            for yr in all_years
                            if yr <= historical_end_year
                            or (yr - (historical_end_year + 1)) % step == 0
                            or yr == all_years[-1]
                        ]
                        for yr in all_years:
                            basin_annual_acc[yr] = {
                                "area_end_m2": 0.0,
                                "volume_end_m3": 0.0,
                                "delta_h_weighted_sum": 0.0,
                                "init_area_weight_sum": 0.0,
                                "mb_weighted_sum": 0.0,
                                "area_start_weight_sum": 0.0,
                                "active_cells": 0.0,
                            }
                    elif years != all_years:
                        raise RuntimeError(f"{rgi_id}: year sequence {years} != {all_years}")

                    frame_year_set = set(frame_years or all_years)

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

                    elev_min_m = float(np.min(finite_s))
                    elev_max_m = float(np.max(finite_s))
                    elev_mean_m = float(np.mean(finite_s))

                    g_init_area_m2 = float(np.sum(init_a_valid))
                    g_init_vol_m3 = float(np.sum(init_h_valid * init_a_valid))
                    g_init_area_km2 = g_init_area_m2 / 1e6
                    g_init_vol_km3 = g_init_vol_m3 / 1e9
                    g_init_mass_gt = g_init_vol_km3 * (ICE_DENSITY_KG_M3 / 1000.0)
                    g_init_mean_h = g_init_vol_m3 / g_init_area_m2 if g_init_area_m2 > 0 else 0.0

                    basin_init_area_m2 += g_init_area_m2
                    basin_init_vol_m3 += g_init_vol_m3

                    # Write glacier initial surface elevation temp GeoTIFF
                    rows, cols = init_h.shape
                    elev_arr = np.full((rows, cols), NODATA_INT16, dtype=np.int16)
                    elev_valid_mask = init_mask & np.isfinite(init_s)
                    elev_arr[elev_valid_mask] = np.clip(
                        np.rint(init_s[elev_valid_mask]), INT16_MIN_VALID, INT16_MAX_VALID
                    ).astype(np.int16)

                    safe_crs = re.sub(r"[^A-Za-z0-9_-]+", "_", src_crs)
                    elev_tif = tmp_root / "elev" / safe_crs / f"{rgi_id}.tif"
                    write_temp_geotiff(elev_tif, [elev_arr], ["elev_init_m"], bounds, res_m, src_crs)
                    elev_tifs_by_crs[src_crs].append(elev_tif)

                    # Dissolve initial outline from GPKG (check scenario deltah first, then root deltah, then raster mask)
                    gpkg_rel = source.deltah_path(rgi_id, "elevation_band/initial_units.gpkg")
                    if not source.exists(rgi_id, gpkg_rel):
                        gpkg_rel = "deltah/elevation_band/initial_units.gpkg"
                    outline_geom = dissolve_gpkg_outline(source, rgi_id, gpkg_rel, simplify_tol_deg)
                    if outline_geom is None:
                        outline_geom = polygonize_active_mask(init_mask, bounds, res_m, src_crs, simplify_tol_deg)
                    if outline_geom is None:
                        raise RuntimeError(f"{rgi_id}: unable to construct 2000 initial outline geometry")

                    env4326 = outline_geom.GetEnvelope()  # (minx, maxx, miny, maxy)
                    bbox4326 = [
                        round(float(env4326[0]), 6),
                        round(float(env4326[2]), 6),
                        round(float(env4326[1]), 6),
                        round(float(env4326[3]), 6),
                    ]
                    bbox3857_raw = transform_bounds(bbox4326, "EPSG:4326", "EPSG:3857")
                    bbox3857 = [round(v, 2) for v in bbox3857_raw]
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

                    # Per-year processing for this glacier
                    g_annual_points: List[Dict[str, Any]] = []
                    g_mb_values: List[float] = []
                    prev_area_m2 = g_init_area_m2

                    for yr in all_years:
                        h_yr = np.asarray(npz[f"thickness_{yr}"], dtype=np.float64)
                        a_yr = np.asarray(npz[f"area_{yr}"], dtype=np.float64)

                        h_valid = np.nan_to_num(h_yr[init_mask], nan=0.0)
                        h_valid = np.maximum(h_valid, 0.0)
                        a_valid = np.nan_to_num(a_yr[init_mask], nan=0.0)
                        a_valid = np.maximum(a_valid, 0.0)
                        dh_valid = h_valid - init_h_valid

                        area_end_m2 = float(np.sum(a_valid))
                        vol_end_m3 = float(np.sum(h_valid * a_valid))
                        mean_h_m = vol_end_m3 / area_end_m2 if area_end_m2 > 0.0 else 0.0
                        # Area-weighted mean deltaH over initial active cells
                        dh_weighted_sum = float(np.sum(dh_valid * init_a_valid))
                        mean_dh_m = dh_weighted_sum / g_init_area_m2 if g_init_area_m2 > 0.0 else 0.0
                        active_mask_yr = init_mask & np.isfinite(h_yr) & (h_yr > 0.0) & np.isfinite(a_yr) & (a_yr > 0.0)
                        active_cells = int(np.sum(active_mask_yr))

                        csv_row = annual_csv.get(yr)
                        if csv_row is not None:
                            mb_mwe = csv_row["source_mass_balance_mmwe"] / 1000.0
                            area_start_m2 = csv_row["area_start_m2"]
                        else:
                            # Fallback derived strictly from volume change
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

                        # Accumulate exact basin sums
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

                        if yr in frame_year_set:
                            # Build 3-band Int16 scaled glacier raster for year `yr`
                            # Note: current-year extent is rendered directly from Band 1 > 0 in WebGL,
                            # eliminating per-frame GeoJSON polygonization & multi-MB vector downloads.
                            b1 = np.full((rows, cols), NODATA_INT16, dtype=np.int16)
                            b2 = np.full((rows, cols), NODATA_INT16, dtype=np.int16)
                            b3 = np.full((rows, cols), NODATA_INT16, dtype=np.int16)

                            b1[init_mask] = np.clip(np.rint(h_valid * 10.0), 0, INT16_MAX_VALID).astype(np.int16)
                            b2[init_mask] = np.clip(
                                np.rint(dh_valid * 10.0), INT16_MIN_VALID, INT16_MAX_VALID
                            ).astype(np.int16)
                            b3[init_mask] = np.clip(
                                np.rint((a_valid / pixel_area_m2) * 1000.0), 0, 1000
                            ).astype(np.int16)

                            frame_tif = tmp_root / "frames" / str(yr) / safe_crs / f"{rgi_id}.tif"
                            write_temp_geotiff(
                                frame_tif,
                                [b1, b2, b3],
                                ["thickness_dm", "delta_h_dm", "coverage_permille"],
                                bounds,
                                res_m,
                                src_crs,
                            )
                            frame_tifs_by_year_crs[yr][src_crs].append(frame_tif)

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

                # Slim glacier index item (no nested 100-year annual[] array; keeps 2,000-glacier
                # basin_summary.json under ~1 MB instead of 53+ MB!)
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

                glacier_detail_payloads[rgi_id] = {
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

                dep_note = f", depleted={depletion_year}" if depletion_year else ""
                print(
                    f"[ETL] ({idx}/{len(glacier_ids)}) Processed {rgi_id} "
                    f"(init area {g_init_area_km2:.2f} km2, CRS {src_crs}{dep_note})"
                )

            assert all_years is not None
            assert frame_years is not None

            # ---------------- Phase 2: Unified Grid + COG Export & Validation ----------------
            raw_xmin = min(b[0] for b in target_bboxes)
            raw_ymin = min(b[1] for b in target_bboxes)
            raw_xmax = max(b[2] for b in target_bboxes)
            raw_ymax = max(b[3] for b in target_bboxes)

            # Snap outward to exact pixel_res grid so all frames & elev COG share identical pixel alignment
            unified_bounds = [
                math.floor(raw_xmin / pixel_res) * pixel_res,
                math.floor(raw_ymin / pixel_res) * pixel_res,
                math.ceil(raw_xmax / pixel_res) * pixel_res,
                math.ceil(raw_ymax / pixel_res) * pixel_res,
            ]
            basin_extent_3857 = [
                round(v, 2) for v in transform_bounds(unified_bounds, target_crs, "EPSG:3857")
            ]
            basin_extent_4326 = [
                round(v, 6) for v in transform_bounds(unified_bounds, target_crs, "EPSG:4326")
            ]

            print(
                f"[ETL] Unified {target_crs} grid @ {pixel_res}m: "
                f"{int(round((unified_bounds[2] - unified_bounds[0]) / pixel_res))} x "
                f"{int(round((unified_bounds[3] - unified_bounds[1]) / pixel_res))} px"
            )

            cog_reports: List[Dict[str, Any]] = []

            # Export initial surface elevation COG
            elev_work = tmp_root / "work_elev"
            elev_work.mkdir(parents=True, exist_ok=True)
            elev_cog_path = cog_dir / "basin_elev_init.cog.tif"
            elev_report = warp_and_export_cog(
                crs_to_tifs=elev_tifs_by_crs,
                dest_cog=elev_cog_path,
                work_dir=elev_work,
                target_crs=target_crs,
                unified_bounds=unified_bounds,
                pixel_res=pixel_res,
                resample_alg=resample_alg,
                band_names=["elev_init_m"],
                band_ranges=[(-500.0, 9000.0)],
            )
            cog_reports.append(elev_report)
            print(
                f"[COG] basin_elev_init.cog.tif OK ({elev_report['bytes'] / 1024:.1f} KB, "
                f"elev [{elev_report['bands'][0]['min']}, {elev_report['bands'][0]['max']}] m, "
                f"overviews={elev_report['bands'][0]['overviews']})"
            )

            # Export annual 3-band Int16 COGs and compute exact pooled + per-frame stats
            global_hists = [np.zeros(65536, dtype=np.int64) for _ in range(3)]
            manifest_frames: List[Dict[str, Any]] = []

            for f_idx, yr in enumerate(frame_years, start=1):
                yr_work = tmp_root / f"work_{yr}"
                yr_work.mkdir(parents=True, exist_ok=True)
                frame_cog_path = cog_dir / f"basin_{yr}.cog.tif"
                report = warp_and_export_cog(
                    crs_to_tifs=frame_tifs_by_year_crs[yr],
                    dest_cog=frame_cog_path,
                    work_dir=yr_work,
                    target_crs=target_crs,
                    unified_bounds=unified_bounds,
                    pixel_res=pixel_res,
                    resample_alg=resample_alg,
                    band_names=["thickness_dm", "delta_h_dm", "coverage_permille"],
                    band_ranges=[(0.0, 20000.0), (-10000.0, 10000.0), (0.0, 1000.0)],
                )
                cog_reports.append(report)

                frame_hists = accumulate_cog_band_hists(frame_cog_path, 3)
                for b_idx in range(3):
                    global_hists[b_idx] += frame_hists[b_idx]

                frame_stats = {
                    "thickness": int16_hist_percentiles(frame_hists[0], 0.1, positive_only_percentiles=True),
                    "deltaH": int16_hist_percentiles(frame_hists[1], 0.1),
                    "coverage": int16_hist_percentiles(frame_hists[2], 0.1),
                }
                manifest_frames.append(
                    {
                        "year": yr,
                        "cogUrl": f"/data/cog/basin_{yr}.cog.tif",
                        "yearStatsUrl": f"/data/stats/years/{yr}.json",
                        "stats": frame_stats,
                    }
                )
                if f_idx <= 3 or f_idx == len(frame_years) or yr % 10 == 0 or yr == historical_end_year:
                    print(
                        f"[COG] ({f_idx}/{len(frame_years)}) basin_{yr}.cog.tif OK "
                        f"({report['bytes'] / 1024:.1f} KB, "
                        f"H=[{frame_stats['thickness']['min']}, {frame_stats['thickness']['max']}]m, "
                        f"dH=[{frame_stats['deltaH']['min']}, {frame_stats['deltaH']['max']}]m, "
                        f"ovs={report['bands'][0]['overviews']})"
                    )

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

        for rgi_id, detail in glacier_detail_payloads.items():
            write_json_atomic(glacier_stats_dir / f"{rgi_id}.json", detail, compact=True)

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

    elapsed = time.perf_counter() - t0
    total_bytes = sum(p.stat().st_size for p in output_dir.rglob("*") if p.is_file())
    print(f"[ETL] Completed in {elapsed:.1f}s. Total public/data size: {total_bytes / (1024 * 1024):.2f} MB")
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
        help="Read-only source ZIP archive or unpacked directory of glacier folders (default: d:\\a_lp\\冰川\\glaciers.zip)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=default_output,
        help="Destination directory for generated static data (default: <repo>/public/data)",
    )
    parser.add_argument(
        "--scenario",
        type=str,
        default="auto",
        help="Scenario to build: 'auto' (prefers future/ssp126 if present, else historical), 'historical', or scenario folder name (e.g. 'ssp126')",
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
        help="Frame export cadence (in years) after historical-end-year (default: 1 = every year)",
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
        help="GDAL warp resampling algorithm (default: bilinear)",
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
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
