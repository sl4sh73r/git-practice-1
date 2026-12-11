"""Boundary conditions and isolated notification tests."""
import unittest
from unittest.mock import Mock, patch

import analytics
import probes
from storage import connect, migrate
from analytics import Period, summarize


class Monitoring(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.cfg = dict(title="API", target=99, rate=100, team="API", escalate=3)

    def simulate(self, series):
        notify = Mock()
        for ts, state in enumerate(series):
            self.db.execute("INSERT INTO checks VALUES('api',?,?,0,NULL)", (ts,state))
            for _ in range(2):
                probes.transition(self.db,"api",self.cfg,ts,notify)
        return notify

    def summary(self, end):
        return summarize(self.db,"api",self.cfg,Period(0,end))

    def test_one_message_each(self):
        notify = self.simulate("UDDDDU")
        self.assertEqual([x.args[0] for x in notify.call_args_list], ["API_ONCALL","LEAD","API_ONCALL"])
        self.assertEqual(self.summary(6)["mttr"],4)

    def test_maintenance(self):
        self.simulate("UDMDU")
        result = self.summary(5)
        self.assertEqual((result["samples"], result["minutes"]), (4,0))

    def test_exclusive(self):
        self.simulate("UDDU")
        self.assertIsNone(self.summary(3)["mttr"])
        self.assertEqual(self.summary(3)["status"], "сбой")
        self.assertEqual(self.summary(4)["cost"], 200)

    def test_empty(self):
        self.assertIsNone(self.summary(5)["uptime"])
        with self.assertRaises(ValueError):
            Period(5,5)

    def test_migration(self):
        migrate(self.db)
        migrate(self.db)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM checks").fetchone()[0],45)

    def test_strategies(self):
        self.assertIs(probes.factory({"tcp":[]}), probes.tcp)
        self.assertIs(probes.factory({"ping":"a"}), probes.ping)
        with self.assertRaises(ValueError):
            probes.factory({})

    def test_maintenance_skips_network(self):
        self.cfg["maintenance"] = [["1970-01-01T00:00","1970-01-01T01:00"]]
        with patch("probes.probe") as ping:
            probes.tick(self.db, {"api":self.cfg}, 0)
            ping.assert_not_called()

    def test_raw_day(self):
        self.simulate("UDU")
        self.assertEqual(self.summary(3)["minutes"],0)
        self.assertAlmostEqual(self.summary(3)["daily"][0][1],200/3)

    def test_period_gap(self):
        self.simulate("DDD")
        self.db.execute("DELETE FROM checks WHERE ts=1")
        self.assertEqual(self.summary(3)["minutes"],0)

    def test_chain_order(self):
        self.assertIs(probes.factory({"tcp": [], "url": "a"}), probes.tcp)

    def test_legacy_measures(self):
        import metrics
        rows = [dict(status="up",response_ms="300"),dict(status="down",response_ms="0")]
        self.assertEqual(metrics.successful_times(rows), [300])
        self.assertEqual(metrics.p95_response(rows), 300)
        self.assertEqual(metrics.avg_response(rows), 300)

    def test_warning_goes_to_team(self):
        self.cfg["severity"] = "warning"
        notify = self.simulate("DDU")
        self.assertEqual([x.args[0] for x in notify.call_args_list], ["API","API"])
