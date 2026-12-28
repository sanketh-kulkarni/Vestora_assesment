"""Unit tests for outage detection rules and edge cases."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from outages import Check, analyze_checks, find_outages, is_failed

DEFAULT_CSV_PATH = Path(__file__).resolve().parent / "checks.csv"


def make_check(timestamp: str, service: str = "billing", status_code: int = 200, response_ms: int = 100) -> Check:
    return Check(
        checked_at=datetime.strptime(timestamp, "%Y-%m-%d %H:%M"),
        service=service,
        status_code=status_code,
        response_ms=response_ms,
    )


class TestFailureRule(unittest.TestCase):
    def test_status_code_boundary(self) -> None:
        self.assertFalse(is_failed(200, 100))
        self.assertFalse(is_failed(404, 100))
        self.assertFalse(is_failed(499, 100))
        self.assertTrue(is_failed(500, 100))
        self.assertTrue(is_failed(503, 100))

    def test_response_time_boundary(self) -> None:
        # Exactly 2000 ms passes; only strictly more than 2000 ms fails.
        self.assertFalse(is_failed(200, 2000))
        self.assertFalse(is_failed(404, 2000))
        self.assertTrue(is_failed(200, 2001))


class TestOutageDetection(unittest.TestCase):
    def test_two_failures_is_not_an_outage_three_is(self) -> None:
        checks = [
            make_check("2026-03-02 06:00", status_code=500),
            make_check("2026-03-02 06:05", response_ms=2500),
            make_check("2026-03-02 06:10", status_code=200, response_ms=2000),
            make_check("2026-03-02 06:15", status_code=502),
            make_check("2026-03-02 06:20", response_ms=2001),
            make_check("2026-03-02 06:25", status_code=503),
        ]
        outages = find_outages(checks)
        self.assertEqual(len(outages), 1)
        self.assertEqual(outages[0].start_time.strftime("%Y-%m-%d %H:%M"), "2026-03-02 06:15")
        self.assertEqual(outages[0].failed_checks, 3)
        self.assertEqual(outages[0].length_minutes, 15)

    def test_out_of_order_rows_and_duplicates_are_handled(self) -> None:
        csv_content = "\n".join(
            [
                "checked_at,service,status_code,response_ms",
                "2026-03-02 06:10,login,503,100",
                "2026-03-02 06:00,login,500,100",
                "2026-03-02 06:05,login,200,2001",
                "2026-03-02 06:05,login,200,2001",  # repeated row
                "2026-03-02 06:15,login,404,2000",  # passes both rules
            ]
        )
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as tmp:
            tmp.write(csv_content)
            tmp_path = Path(tmp.name)

        try:
            analysis = analyze_checks(tmp_path)
            self.assertEqual(analysis.repeated_rows, 1)
            login = analysis.services["login"]
            self.assertEqual(login.total_checks, 4)
            self.assertEqual(login.passed_checks, 1)
            self.assertAlmostEqual(login.pass_percentage, 25.00, places=2)
            self.assertEqual(len(login.outages), 1)
            self.assertEqual(login.outages[0].length_minutes, 15)
        finally:
            tmp_path.unlink(missing_ok=True)


class TestChecksDataset(unittest.TestCase):
    def test_step_one_answers_for_provided_csv(self) -> None:
        analysis = analyze_checks(DEFAULT_CSV_PATH)
        self.assertEqual(analysis.repeated_rows, 12)
        self.assertEqual(
            {name: len(summary.outages) for name, summary in analysis.services.items()},
            {"billing": 7, "login": 3, "reports": 3, "search": 4},
        )
        self.assertIsNotNone(analysis.longest_outage)
        assert analysis.longest_outage is not None
        self.assertEqual(analysis.longest_outage.service, "billing")
        self.assertEqual(
            analysis.longest_outage.start_time.strftime("%Y-%m-%d %H:%M"),
            "2026-03-02 10:10",
        )
        self.assertEqual(analysis.longest_outage.length_minutes, 40)
        self.assertEqual(
            {name: round(summary.pass_percentage, 2) for name, summary in analysis.services.items()},
            {"billing": 67.27, "login": 83.64, "reports": 81.82, "search": 77.27},
        )


if __name__ == "__main__":
    unittest.main()