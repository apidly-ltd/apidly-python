"""A launch carries the price it was shown at; a higher one raises with both prices and is not sent again."""

import unittest

from apidly import ConflictError, shown_price

try:
    from .test_sdk import make
except ImportError:  # discovered with `-s tests`, where tests is not a package
    from test_sdk import make  # type: ignore[no-redef]

QUOTE = {
    "totalHourlyMicros": "980000",
    "consentHourlyMicros": None,
    "storageHourlyMicros": "40000",
    "transferPriceMicrosPerGb": "20000",
}
FIELDS = {
    "shownHourlyMicros": "980000",
    "shownMaxHourlyMicros": "980000",
    "shownStorageHourlyMicros": "40000",
    "shownTransferMicrosPerGb": "20000",
}


class ShownPriceTest(unittest.TestCase):
    def test_every_launch_takes_the_price_of_an_estimate(self) -> None:
        client, stub = make(*[(201, {"deployment": {"id": "dep_1"}})] * 3)
        price = shown_price(QUOTE)
        client.servers.create("p", "t", "x", 40, **price)
        client.servers.clone("ins_1", **price)
        client.deployments.launch_again("dep_1", **price)
        for call in stub.calls:
            self.assertEqual({k: call["body"].get(k) for k in FIELDS}, FIELDS)

    def test_nothing_is_sent_without_a_price(self) -> None:
        client, stub = make((201, {"deployment": {"id": "dep_1"}}))
        client.servers.clone("ins_1")
        self.assertEqual(stub.calls[0]["body"], {})

    def test_dry_run_of_a_copy(self) -> None:
        client, stub = make(
            (200, {"dryRun": True, "quote": QUOTE}),
            (200, {"dryRun": True, "quote": QUOTE}),
        )
        self.assertEqual(client.servers.clone("ins_1", dry_run=True)["quote"], QUOTE)
        client.deployments.launch_again("dep_1", dry_run=True)
        self.assertEqual(
            [c["query"] for c in stub.calls], [{"dryRun": "1"}, {"dryRun": "1"}]
        )
        # An older API ignores the query and would launch for real; it refuses a field it does not know.
        self.assertEqual(
            [c["body"] for c in stub.calls],
            [{"shownHourlyMicros": "999999999999999"}] * 2,
        )

    def test_scheduled_launch(self) -> None:
        client, stub = make((201, {"scheduledAction": {"id": "sch_1"}}))
        client.scheduled_actions.create(
            "launch",
            "2026-12-05T00:00:00Z",
            deployment_id="dep_1",
            shown_hourly_micros="980000",
        )
        self.assertEqual(stub.calls[0]["body"]["shownHourlyMicros"], "980000")

    def test_a_higher_price_raises_with_both_prices(self) -> None:
        client, stub = make(
            (
                409,
                {
                    "error": {
                        "code": "price_changed",
                        "message": "The price changed.",
                        "shownPrice": {"hourlyMicros": "980000"},
                        "currentPrice": {"hourlyMicros": "990000"},
                    }
                },
            )
        )
        with self.assertRaises(ConflictError) as raised:
            client.servers.clone("ins_1", **shown_price(QUOTE))
        self.assertEqual(raised.exception.code, "price_changed")
        details = raised.exception.details or {}
        self.assertEqual(details["currentPrice"], {"hourlyMicros": "990000"})
        self.assertEqual(len(stub.calls), 1)


if __name__ == "__main__":
    unittest.main()
