import unittest
from datetime import datetime
from analysis import find_outages, is_failed

class OutageTests(unittest.TestCase):
    def test_latency_threshold_is_strictly_greater_than_1500(self):
        base = {
            "checked_at": datetime(2026, 10, 1, 9, 0),
            "service": "auth",
            "status_code": 200,
            "response_ms": 1500,
        }
        self.assertFalse(is_failed(base))
        base["response_ms"] = 1501
        self.assertTrue(is_failed(base))

    def test_four_consecutive_failures_create_one_practice_outage(self):
        rows = []
        for minute in (0, 10, 20, 30):
            rows.append({
                "checked_at": datetime(2026, 10, 1, 9, minute),
                "service": "auth",
                "status_code": 503,
                "response_ms": 100,
            })
        outages = find_outages(rows)
        self.assertEqual(len(outages), 1)
        self.assertEqual(outages[0]["duration_minutes"], 40)

if __name__ == "__main__":
    unittest.main()
