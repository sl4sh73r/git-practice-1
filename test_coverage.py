import unittest
from analytics import summarize, Period
from storage import connect


class Coverage(unittest.TestCase):
    def measure(self, states):
        db = connect(':memory:')
        self.addCleanup(db.close)
        db.executemany("INSERT INTO checks VALUES('x',?,?,1,200)",
                       [(i, s) for i, s in enumerate(states) if s != '-'])
        return summarize(db, 'x', dict(title='X', target=99, rate=1),
                         Period(0, len(states)))

    def test_gap(self):
        r = self.measure('U-UU')
        self.assertEqual((r['coverage'], r['missing'], r['decision']),
                         (75, 1, 'недостаточно данных'))

    def test_planned(self):
        r = self.measure('UMU')
        self.assertEqual((r['coverage'], r['planned'], r['samples']), (100, 1, 2))

    def test_outage_wins(self):
        self.assertEqual(self.measure('-DD')['decision'], 'пауза')

    def test_empty_period(self):
        self.assertEqual(self.measure('---')['decision'], 'недостаточно данных')

    def test_ready(self):
        self.assertEqual(self.measure('UU')['decision'], 'можно выпускать')
