import unittest

import incidents as inc


class IncidentTests(unittest.TestCase):

    def test_01_empty(self):
        self.assertEqual(inc.windows(''), [])

    def test_02_pair(self):
        self.assertEqual(inc.windows('DD'), [(0, 2)])

    def test_03_long(self):
        self.assertEqual(inc.windows('DDD'), [(0, 3)])

    def test_04_offset(self):
        self.assertEqual(inc.windows('UDD'), [(1, 3)])

    def test_05_recovery(self):
        self.assertEqual(inc.windows('DDU'), [(0, 2)])

    def test_06_repeat(self):
        self.assertEqual(inc.windows('DDUDD'), [(0, 2), (3, 5)])

    def test_07_invalid(self):
        with self.assertRaises(ValueError):
            inc.windows('X')

    def test_08_minutes(self):
        self.assertEqual(inc.minutes('DD'), 2)

    def test_09_isolated(self):
        self.assertEqual(inc.minutes('DUD'), 0)

    def test_10_interval(self):
        self.assertEqual(inc.minutes('DD', 5), 10)

    def test_11_bad_interval(self):
        with self.assertRaises(ValueError):
            inc.minutes('DD', 0)

    def test_12_cost(self):
        self.assertEqual(inc.loss(0, 100), 0)

    def test_13_paid(self):
        self.assertEqual(inc.loss(3, 125), 375)

    def test_14_bad_rate(self):
        with self.assertRaises(ValueError):
            inc.loss(1, -1)

    def test_15_bad_duration(self):
        with self.assertRaises(ValueError):
            inc.loss(-1, 10)
