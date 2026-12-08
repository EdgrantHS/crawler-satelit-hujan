#!/usr/bin/env python3
"""Periodic GSMaP v8 daily-rainfall crawler for a list of rain stations.

Every `crawl.interval_hours` it fetches the daily rainfall (sum of hourly GSMaP
images, UTC day) for the current date at every station in location.yaml and
appends it to one wide CSV (one new row per crawled date on every crawl,
one column per station, plus a `crawled_at` timestamp).

Usage:
    python crawler.py                      # run forever (Ctrl+C to stop)
    python crawler.py --once               # single crawl, then exit
    python crawler.py --settings my.yaml   # use another settings file
"""
import argparse
import datetime as dt
import logging
import os
import sys
import time
from pathlib import Path

import ee
import pandas as pd
import yaml

log = logging.getLogger("gsmap")


# ----------------------------------------------------------------- config
def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_config(settings_path, run_start):
    """Read settings.yaml + location.yaml (re-read before every crawl).

    `run_start` (local datetime when the crawler was launched) fills the
    {start:...} placeholder in paths.output_csv.
    """
    settings_path = Path(settings_path).resolve()
    cfg = load_yaml(settings_path)
    base = settings_path.parent

    paths = cfg["paths"]
    paths["output_csv"] = paths["output_csv"].format(start=run_start)
    for key in ("locations_file", "output_csv", "log_file"):
        paths[key] = base / paths[key]  # an absolute path stays absolute

    stations = load_yaml(paths["locations_file"])["stations"]
    if not stations:
        raise ValueError("location.yaml has no stations")
    for name, pos in stations.items():
        if not (-180 <= pos["lon"] <= 180 and -90 <= pos["lat"] <= 90):
            raise ValueError(f"Station {name}: lon/lat out of range: {pos}")
    cfg["stations"] = stations
    return cfg


def init_earth_engine(project):
    try:
        ee.Initialize(project=project)
    except Exception:
        log.info("Earth Engine not authenticated yet, starting login flow...")
        ee.Authenticate()
        ee.Initialize(project=project)


# ------------------------------------------------------------- earth engine
def build_stations_fc(stations):
    return ee.FeatureCollection([
        ee.Feature(ee.Geometry.Point([p["lon"], p["lat"]]), {"station_id": name})
        for name, p in stations.items()
    ])


def latest_available_time(cfg):
    """UTC datetime of the newest image in the collection, or None if none found."""
    ds = cfg["dataset"]
    lookback = int(cfg["crawl"].get("latest_search_days", 14))
    now = ee.Date(dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"))
    newest = (
        ee.ImageCollection(ds["collection"])
        .filterDate(now.advance(-lookback, "day"), now.advance(1, "day"))
        .sort("system:time_start", False)
        .first()
    )
    millis = ee.Algorithms.If(newest, newest.get("system:time_start"), None).getInfo()
    if millis is None:
        return None
    return dt.datetime.fromtimestamp(millis / 1000, tz=dt.timezone.utc)


def fetch_day(day, cfg, stations_fc):
    """Daily rainfall (mm) at every station for one UTC date.

    Returns a dict {'date', <station>..., 'hours_available'} or None if
    GSMaP has no images for that date yet.
    """
    ds = cfg["dataset"]
    band = ds["band"]
    nodata = cfg["crawl"]["nodata"]

    start = ee.Date(day.isoformat())
    hourly = (
        ee.ImageCollection(ds["collection"])
        .filterDate(start, start.advance(1, "day"))
        .select(band)
    )
    if hourly.size().getInfo() == 0:
        return None

    total = hourly.reduce(ee.Reducer.sum()).unmask(nodata)   # mm/h summed over hours = mm/day
    count = hourly.reduce(ee.Reducer.count())                # hours with valid data per pixel

    sampled = (
        total.addBands(count)
        .reduceRegions(
            collection=stations_fc,
            reducer=ee.Reducer.first(),
            scale=ds["scale_m"],
        )
        .getInfo()
    )

    sum_key, cnt_key = f"{band}_sum", f"{band}_count"
    row = {"date": day.isoformat()}
    hours = 0
    for feat in sampled["features"]:
        p = feat["properties"]
        value = p.get(sum_key)
        row[p["station_id"]] = nodata if value is None else round(value, 4)
        hours = max(hours, int(p.get(cnt_key) or 0))
    row["hours_available"] = hours
    return row


# ---------------------------------------------------------------------- csv
def append_to_csv(rows, station_ids, csv_path):
    """Append one new row per fetched date to the wide CSV (atomic write).

    Rows are never overwritten: every crawl adds new rows, even when the values
    are identical to the previous crawl. `crawled_at` tells them apart.
    """
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    crawled_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")   # local time
    new = pd.DataFrame(rows)
    new.insert(0, "crawled_at", crawled_at)
    if csv_path.exists():
        old = pd.read_csv(csv_path, dtype={"date": str, "crawled_at": str})
        merged = pd.concat([old, new], ignore_index=True)
    else:
        merged = new

    base_cols = ["crawled_at", "date", "hours_available"] + list(station_ids)
    extra_cols = [c for c in merged.columns if c not in base_cols]  # keep removed stations' history
    merged = merged.reindex(columns=base_cols + extra_cols)

    tmp = csv_path.with_suffix(".tmp")
    merged.to_csv(tmp, index=False)
    os.replace(tmp, csv_path)
    return len(merged)


# -------------------------------------------------------------------- crawl
def crawl_once(cfg):
    mode = cfg["crawl"].get("date_mode", "latest_available")
    if mode == "latest_available":
        newest = latest_available_time(cfg)
        if newest is None:
            log.warning("No images found in the last %s days", cfg["crawl"].get("latest_search_days", 14))
            return
        wib = newest + dt.timedelta(hours=7)
        log.info("Latest available image: %s UTC (%s WIB)",
                 newest.strftime("%Y-%m-%d %H:%M"), wib.strftime("%Y-%m-%d %H:%M"))
        anchor = newest.date()
    elif mode == "today":
        anchor = dt.datetime.now(dt.timezone.utc).date()
    else:
        raise ValueError(f"crawl.date_mode must be 'latest_available' or 'today', got {mode!r}")

    n_days = max(1, int(cfg["crawl"]["days_to_fetch"]))
    days = [anchor - dt.timedelta(days=i) for i in range(n_days - 1, -1, -1)]

    stations_fc = build_stations_fc(cfg["stations"])
    rows = []
    for day in days:
        row = fetch_day(day, cfg, stations_fc)
        if row is None:
            log.warning("%s: no GSMaP images available yet, skipped", day)
            continue
        rows.append(row)
        log.info("%s: fetched %d stations, %d hourly image(s) with data",
                 day, len(cfg["stations"]), row["hours_available"])

    if not rows:
        log.info("Nothing to save this round")
        return
    total = append_to_csv(rows, cfg["stations"].keys(), cfg["paths"]["output_csv"])
    log.info("Saved to %s (%d rows in file)", cfg["paths"]["output_csv"], total)


def crawl_with_retry(settings_path, run_start):
    """Reload config, then crawl with retries. Never raises except KeyboardInterrupt."""
    try:
        cfg = load_config(settings_path, run_start)
    except Exception:
        log.exception("Could not read config files; will try again next interval")
        return None

    attempts = max(1, int(cfg["crawl"]["retry_attempts"]))
    wait = cfg["crawl"]["retry_wait_seconds"]
    for attempt in range(1, attempts + 1):
        try:
            crawl_once(cfg)
            break
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            log.error("Crawl attempt %d/%d failed: %s", attempt, attempts, exc)
            if attempt < attempts:
                time.sleep(wait)
    else:
        log.error("All attempts failed; waiting for the next interval")
    return cfg


# --------------------------------------------------------------------- main
def setup_logging(log_file):
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    log.setLevel(logging.INFO)
    for handler in (logging.StreamHandler(sys.stdout), logging.FileHandler(log_file, encoding="utf-8")):
        handler.setFormatter(fmt)
        log.addHandler(handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", default="settings.yaml", help="path to settings.yaml")
    parser.add_argument("--once", action="store_true", help="crawl once and exit")
    args = parser.parse_args()

    run_start = dt.datetime.now()   # local time; used in the output file name
    cfg = load_config(args.settings, run_start)
    setup_logging(cfg["paths"]["log_file"])
    init_earth_engine(cfg["earth_engine"]["project"])
    log.info("Crawler started (%d stations)", len(cfg["stations"]))

    try:
        while True:
            started = time.monotonic()
            cfg = crawl_with_retry(args.settings, run_start) or cfg
            if args.once:
                break
            interval = float(cfg["crawl"]["interval_hours"]) * 3600
            sleep_for = max(0.0, interval - (time.monotonic() - started))
            next_run = dt.datetime.now() + dt.timedelta(seconds=sleep_for)
            log.info("Next crawl at %s", next_run.strftime("%Y-%m-%d %H:%M:%S"))
            time.sleep(sleep_for)
    except KeyboardInterrupt:
        log.info("Stopped by user")


if __name__ == "__main__":
    main()
