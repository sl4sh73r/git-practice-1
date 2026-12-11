"""Reproduce the 15 red/green cycles in an isolated directory."""
import difflib
import subprocess
import sys
import tempfile
from pathlib import Path

STEPS = [
    ("empty", "windows('')", "[]", "def windows(series):\n    return []"),
    ("pair", "windows('DD')", "[(0, 2)]", "    return [(0, 2)] if series == 'DD' else []"),
    ("long", "windows('DDD')", "[(0, 3)]", """    if series.startswith('DD'):
        return [(0, len(series))]
    return []"""),
    ("offset", "windows('UDD')", "[(1, 3)]", """    start = series.find('DD')
    return [(start, len(series))] if start >= 0 else []"""),
    ("recovery", "windows('DDU')", "[(0, 2)]", """    start = series.find('DD')
    end = series.find('U', start)
    return [(start, end if end >= 0 else len(series))] if start >= 0 else []"""),
    ("repeat", "windows('DDUDD')", "[(0, 2), (3, 5)]", """    return [match.span() for match in re.finditer('D{2,}', series)]"""),
    ("invalid", "windows('X')", "ValueError", """    if set(series) - set('UD'):
        raise ValueError('Expected U or D')
    return [match.span() for match in re.finditer('D{2,}', series)]"""),
    ("minutes", "minutes('DD')", "2", "def minutes(series):\n    return 2"),
    ("isolated", "minutes('DUD')", "0", "    return sum(end - start for start, end in windows(series))"),
    ("interval", "minutes('DD', 5)", "10", """def minutes(series, interval=1):
    return interval * sum(end - start for start, end in windows(series))"""),
    ("bad_interval", "minutes('DD', 0)", "ValueError", """    if interval <= 0:
        raise ValueError('Positive interval required')
    return interval * sum(end - start for start, end in windows(series))"""),
    ("cost", "loss(0, 100)", "0", "def loss(duration, rate):\n    return 0"),
    ("paid", "loss(3, 125)", "375", "    return duration * rate"),
    ("bad_rate", "loss(1, -1)", "ValueError", """    if rate < 0:
        raise ValueError('Negative rate')
    return duration * rate"""),
    ("bad_duration", "loss(-1, 10)", "ValueError", """    if rate < 0 or duration < 0:
        raise ValueError('Negative cost input')
    return duration * rate"""),
]


def run(root):
    result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", "test_incidents"],
                            cwd=root, capture_output=True, text=True)
    print(result.stderr)
    return result.returncode


def replay(root):
    code = root / "incidents.py"
    tests = root / "test_incidents.py"
    source = '"""Confirmed outages. End index is exclusive."""\n'
    code.write_text(source)
    suite = "import unittest\n\nimport incidents as inc\n\n\nclass IncidentTests(unittest.TestCase):\n"
    for number, (name, call, expected, fix) in enumerate(STEPS, 1):
        print(f"ROUND {number} RED: {call} -> {expected}")
        suite += f"\n    def test_{number:02}_{name}(self):\n"
        if expected == 'ValueError':
            suite += f"        with self.assertRaises(ValueError):\n            inc.{call}\n"
        else:
            suite += f"        self.assertEqual(inc.{call}, {expected})\n"
        tests.write_text(suite)
        if run(root) != 1:
            raise RuntimeError("Expected red")
        old = source
        if number in (1, 8, 12):
            source += "\n\n" + fix
        elif fix.startswith("def"):
            source = source[:source.rindex("def ")] + fix
        else:
            source = source[:source.index("\n", source.rindex("def ")) + 1] + fix
        if number == 6:
            source = source.replace("\n", "\nimport re\n", 1)
        source += "\n"
        print("\n".join(difflib.unified_diff(old.splitlines(), source.splitlines(), lineterm="")))
        code.write_text(source)
        print(f"ROUND {number} GREEN")
        if run(root):
            raise RuntimeError("Regression")
        if number in (7, 11):
            source = source.replace("set('UD')", "VALID").replace("import re\n", "import re\n\nVALID = set('UD')\n") if number == 7 else source.replace("    return interval * sum(end - start for start, end in windows(series))", "    samples = sum(end - start for start, end in windows(series))\n    return interval * samples")
            code.write_text(source)
            print("REFACTOR")
            if run(root):
                raise RuntimeError("Regression after refactoring")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        replay(Path(folder))
