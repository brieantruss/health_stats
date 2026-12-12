#!/usr/bin/env python3
"""Publishes how stale the newest location and weather rows are as a Cloud Monitoring custom metric.

Run from system cron (not Prefect) so it keeps reporting when the orchestrator is down.
"""
import argparse
import logging
import os
import sys
from datetime import datetime, timezone

import google.auth
import mysql.connector
from googleapiclient.discovery import build

METRIC_TYPE = "custom.googleapis.com/health_stats/data_age_hours"

DB_CONFIG = {
    "host": os.environ.get("MYSQL_HOST", "localhost"),
    "user": os.environ.get("MYSQL_USER", "modulo"),
    "password": os.environ.get("MYSQL_PASSWORD", "modulo"),
    "database": os.environ.get("MYSQL_DB", "health_stats"),
}

# Both columns are VARCHAR ISO timestamps in UTC; weather rows may use a space instead of 'T'.
LATEST_QUERIES = {
    "locations": "SELECT MAX(timestamp) FROM locations",
    "weather": "SELECT MAX(REPLACE(datetime, ' ', 'T')) FROM weather",
}


def parse_utc(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def get_ages_hours(now):
    ages = {}
    conn = mysql.connector.connect(**DB_CONFIG)
    try:
        cursor = conn.cursor()
        for table, query in LATEST_QUERIES.items():
            cursor.execute(query)
            (latest,) = cursor.fetchone()
            if not latest:
                raise RuntimeError(f"No rows found in {table}")
            ages[table] = max((now - parse_utc(latest)).total_seconds() / 3600, 0.0)
        cursor.close()
    finally:
        conn.close()
    return ages


def write_metric(ages, now):
    credentials, project_id = google.auth.default(
        scopes=["https://www.googleapis.com/auth/monitoring.write"]
    )
    project_id = project_id or os.environ["GOOGLE_CLOUD_PROJECT"]
    end_time = now.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    series = [
        {
            "metric": {"type": METRIC_TYPE, "labels": {"table": table}},
            "resource": {"type": "global", "labels": {"project_id": project_id}},
            "metricKind": "GAUGE",
            "valueType": "DOUBLE",
            "points": [{"interval": {"endTime": end_time}, "value": {"doubleValue": age}}],
        }
        for table, age in ages.items()
    ]
    monitoring = build("monitoring", "v3", credentials=credentials, cache_discovery=False)
    monitoring.projects().timeSeries().create(
        name=f"projects/{project_id}", body={"timeSeries": series}
    ).execute()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print ages without writing the metric")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

    now = datetime.now(timezone.utc)
    try:
        ages = get_ages_hours(now)
        summary = ", ".join(f"{table}={age:.2f}h" for table, age in ages.items())
        if args.dry_run:
            logging.info("Data age (dry run): %s", summary)
            return 0
        write_metric(ages, now)
        logging.info("Reported data age: %s", summary)
        return 0
    except Exception:
        # No point is written on failure; the policy's absence condition covers a silent reporter.
        logging.exception("Failed to report data freshness")
        return 1


if __name__ == "__main__":
    sys.exit(main())
