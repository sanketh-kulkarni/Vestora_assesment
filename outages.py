"""Core logic and CLI for detecting service outages from health checks."""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

CHECK_INTERVAL_MINUTES = 5
MIN_OUTAGE_CHECKS = 3
FAILURE_STATUS_CODE = 500
FAILURE_RESPONSE_MS = 2000
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M"
DEFAULT_CSV_PATH = Path(__file__).resolve().parent / "checks.csv"


@dataclass(frozen=True)
class Check:
    checked_at: datetime
    service: str
    status_code: int
    response_ms: int

    @property
    def failed(self) -> bool:
        return is_failed(self.status_code, self.response_ms)


@dataclass(frozen=True)
class Outage:
    service: str
    start_time: datetime
    end_check_time: datetime
    failed_checks: int

    @property
    def length_minutes(self) -> int:
        return self.failed_checks * CHECK_INTERVAL_MINUTES

    def to_dict(self) -> dict[str, object]:
        return {
            "service": self.service,
            "start_time": self.start_time.strftime(TIMESTAMP_FORMAT),
            "end_check_time": self.end_check_time.strftime(TIMESTAMP_FORMAT),
            "failed_checks": self.failed_checks,
            "length_minutes": self.length_minutes,
        }


@dataclass(frozen=True)
class ServiceSummary:
    service: str
    total_checks: int
    passed_checks: int
    failed_checks: int
    pass_percentage: float
    outages: list[Outage]

    def to_dict(self) -> dict[str, object]:
        return {
            "service": self.service,
            "total_checks": self.total_checks,
            "passed_checks": self.passed_checks,
            "failed_checks": self.failed_checks,
            "pass_percentage": round(self.pass_percentage, 2),
            "outage_count": len(self.outages),
            "outages": [outage.to_dict() for outage in self.outages],
        }


@dataclass(frozen=True)
class Analysis:
    repeated_rows: int
    services: dict[str, ServiceSummary]
    longest_outage: Outage | None


def is_failed(status_code: int, response_ms: int) -> bool:
    """Return True when status_code >= 500 or response_ms > 2000."""
    return status_code >= FAILURE_STATUS_CODE or response_ms > FAILURE_RESPONSE_MS


def load_checks(csv_path: str | Path) -> tuple[dict[str, list[Check]], int]:
    """Load, deduplicate on (service, checked_at), and sort checks by time."""
    seen: set[tuple[str, datetime]] = set()
    repeated_rows = 0
    by_service: dict[str, list[Check]] = defaultdict(list)

    with Path(csv_path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            service = row["service"].strip()
            checked_at = datetime.strptime(row["checked_at"].strip(), TIMESTAMP_FORMAT)
            key = (service, checked_at)
            if key in seen:
                repeated_rows += 1
                continue
            seen.add(key)

            by_service[service].append(
                Check(
                    checked_at=checked_at,
                    service=service,
                    status_code=int(row["status_code"]),
                    response_ms=int(row["response_ms"]),
                )
            )

    sorted_by_service = {
        service: sorted(checks, key=lambda check: check.checked_at)
        for service, checks in sorted(by_service.items())
    }
    return sorted_by_service, repeated_rows


def find_outages(checks: list[Check]) -> list[Outage]:
    """Find runs of 3 or more consecutive failed checks for a single service."""
    ordered_checks = sorted(checks, key=lambda check: check.checked_at)
    outages: list[Outage] = []
    current_run: list[Check] = []

    for check in ordered_checks:
        if check.failed:
            current_run.append(check)
        else:
            if len(current_run) >= MIN_OUTAGE_CHECKS:
                outages.append(
                    Outage(
                        service=current_run[0].service,
                        start_time=current_run[0].checked_at,
                        end_check_time=current_run[-1].checked_at,
                        failed_checks=len(current_run),
                    )
                )
            current_run = []

    # Flush a trailing outage if the series ends on failed checks.
    if len(current_run) >= MIN_OUTAGE_CHECKS:
        outages.append(
            Outage(
                service=current_run[0].service,
                start_time=current_run[0].checked_at,
                end_check_time=current_run[-1].checked_at,
                failed_checks=len(current_run),
            )
        )

    return outages


def analyze_checks(csv_path: str | Path = DEFAULT_CSV_PATH) -> Analysis:
    """Compute deduplication counts, outages, longest outage, and pass rates."""
    checks_by_service, repeated_rows = load_checks(csv_path)
    summaries: dict[str, ServiceSummary] = {}
    all_outages: list[Outage] = []

    for service, checks in checks_by_service.items():
        total = len(checks)
        failed = sum(1 for check in checks if check.failed)
        passed = total - failed
        pass_percentage = (passed / total) * 100 if total else 0.0
        outages = find_outages(checks)

        summaries[service] = ServiceSummary(
            service=service,
            total_checks=total,
            passed_checks=passed,
            failed_checks=failed,
            pass_percentage=pass_percentage,
            outages=outages,
        )
        all_outages.extend(outages)

    longest_outage = (
        max(all_outages, key=lambda outage: outage.length_minutes)
        if all_outages
        else None
    )
    return Analysis(
        repeated_rows=repeated_rows,
        services=summaries,
        longest_outage=longest_outage,
    )


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    csv_path = Path(args[0]) if args else DEFAULT_CSV_PATH
    analysis = analyze_checks(csv_path)

    print(f"1. Repeated rows: {analysis.repeated_rows}")
    print("   Outages per service:")
    for service, summary in analysis.services.items():
        print(f"   - {service}: {len(summary.outages)}")

    print("\n2. Longest outage:")
    if analysis.longest_outage is not None:
        outage = analysis.longest_outage
        print(
            f"   - service: {outage.service}, "
            f"start: {outage.start_time.strftime(TIMESTAMP_FORMAT)}, "
            f"length: {outage.length_minutes} minutes "
            f"({outage.failed_checks} failed checks)"
        )
    else:
        print("   - None")

    print("\n3. Pass percentage per service:")
    for service, summary in analysis.services.items():
        print(
            f"   - {service}: {summary.pass_percentage:.2f}% "
            f"({summary.passed_checks}/{summary.total_checks})"
        )


if __name__ == "__main__":
    main()