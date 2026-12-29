import copy
import unittest
from datetime import date

from freshness_gate import FreshnessError, classify_claims, parse_claim_date


def payload(changes=None, current=None):
    return {
        "important_changes": changes or [],
        "current_limits_or_prices": current or [],
        "duplicates": [],
        "stale_or_undated": [],
        "verify_on_official_page": [],
        "uncertainties": [],
    }


def change(day):
    item = {
        "fact": "example",
        "source_url": "https://example.com/news",
        "evidence": "example evidence",
        "source_type": "primary",
    }
    if day is not ...:
        item["date"] = day
    return item


class ParseClaimDateTests(unittest.TestCase):
    def test_date_and_datetime(self):
        self.assertEqual(parse_claim_date("2026-12-30"), date(2026, 12, 30))
        self.assertEqual(
            parse_claim_date("2026-12-30T23:30:00+09:00"), date(2026, 12, 30)
        )
        self.assertEqual(
            parse_claim_date("2026-12-30 01:00:00Z"), date(2026, 12, 30)
        )

    def test_missing_and_invalid(self):
        self.assertIsNone(parse_claim_date(None))
        self.assertIsNone(parse_claim_date("  "))
        with self.assertRaises(FreshnessError):
            parse_claim_date("2026-02-30")
        with self.assertRaises(FreshnessError):
            parse_claim_date("30/12/2026")
        with self.assertRaises(FreshnessError):
            parse_claim_date(20261230)


class ClassifyClaimsTests(unittest.TestCase):
    def classify(self, data, future_days=60):
        return classify_claims(
            data,
            start=date(2026, 11, 30),
            end=date(2026, 12, 30),
            future_days=future_days,
        )

    def test_all_change_buckets_and_boundaries(self):
        result = self.classify(
            payload(
                [
                    change("2026-11-30"),
                    change("2026-12-30"),
                    change("2026-11-29"),
                    change("2027-02-28"),
                    change("2027-03-01"),
                    change(...),
                    change("2026-02-30"),
                ]
            )
        )
        summary = result["summary"]
        self.assertEqual(summary["accepted"], 2)
        self.assertEqual(summary["stale"], 1)
        self.assertEqual(summary["future_scheduled"], 1)
        self.assertEqual(summary["future_out_of_range"], 1)
        self.assertEqual(summary["undated"], 1)
        self.assertEqual(summary["invalid_date"], 1)
        self.assertEqual(result["window"]["future_until"], "2027-02-28")

    def test_current_snapshot_keeps_undated_and_invalid_dates(self):
        result = self.classify(
            payload(
                current=[
                    {"fact": "limit", "source_url": "https://example.com"},
                    {"fact": "price", "date": "not-a-date"},
                    {"fact": "dated", "date": "2026-12-01"},
                ]
            )
        )
        self.assertEqual(result["summary"]["current_snapshot"], 3)
        self.assertEqual(result["summary"]["undated_current"], 1)
        self.assertEqual(result["summary"]["invalid_current_date"], 1)

    def test_input_is_not_mutated_and_output_is_deterministic(self):
        data = payload([change("2026-09-21")])
        before = copy.deepcopy(data)
        first = self.classify(data)
        second = self.classify(data)
        self.assertEqual(data, before)
        self.assertEqual(first, second)
        self.assertEqual(first["important_changes"]["stale"][0]["item"], data["important_changes"][0])

    def test_invalid_window_and_shape(self):
        with self.assertRaises(FreshnessError):
            classify_claims(
                payload(), start=date(2026, 12, 31), end=date(2026, 12, 30)
            )
        with self.assertRaises(FreshnessError):
            self.classify(payload(), future_days=-1)
        with self.assertRaises(FreshnessError):
            self.classify(payload(), future_days=True)
        with self.assertRaises(FreshnessError):
            self.classify({"important_changes": {}})
        with self.assertRaises(FreshnessError):
            self.classify([])

    def test_non_object_items_are_classified_not_crashing(self):
        result = self.classify(payload(["oops"], current=["oops"]))
        self.assertEqual(result["summary"]["invalid_date"], 1)
        self.assertIn(
            "invalid_current_item",
            result["current_limits_or_prices"][0]["flags"],
        )
        self.assertEqual(result["summary"]["invalid_current_item"], 1)


if __name__ == "__main__":
    unittest.main()
