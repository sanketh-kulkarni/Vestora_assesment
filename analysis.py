import csv
from datetime import datetime

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

def is_failed(row):
    """Practice rule: a check fails on HTTP 500+ or latency above 1500 ms."""
    return int(row["status_code"]) >= 500 or int(row["response_ms"]) > 1500

def load_checks(path):
    """Load CSV, remove duplicate service/timestamp checks, and count duplicates."""
    unique = {}
    repeated_rows = 0

    with open(path, newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            checked_at = datetime.strptime(raw["checked_at"], TIME_FORMAT)
            key = (raw["service"], checked_at)
            if key in unique:
                repeated_rows += 1
                continue
            row = {
                "checked_at": checked_at,
                "service": raw["service"],
                "status_code": int(raw["status_code"]),
                "response_ms": int(raw["response_ms"]),
            }
            unique[key] = row

    checks = list(unique.values())
    checks.sort(key=lambda row: (row["service"], row["checked_at"]))
    return checks, repeated_rows

def find_outages(checks, interval_minutes=10, min_failed_checks=4):
    """
    Practice rule: an outage is at least four consecutive failed checks
    for one service. A passing check ends a failure streak.
    """
    outages = []
    services = sorted({row["service"] for row in checks})

    for service in services:
        service_checks = [r for r in checks if r["service"] == service]
        streak = []

        def save_streak():
            if len(streak) >= min_failed_checks:
                outages.append({
                    "service": service,
                    "start": streak[0]["checked_at"],
                    "end": streak[-1]["checked_at"],
                    "failed_checks": len(streak),
                    "duration_minutes": len(streak) * interval_minutes,
                })

        for row in service_checks:
            if is_failed(row):
                streak.append(row)
            else:
                save_streak()
                streak = []
        save_streak()
    return sorted(outages, key=lambda o: (o["service"], o["start"]))
