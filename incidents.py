"""Confirmed outages. End index is exclusive."""
import re

VALID = set('UD')


def windows(series):
    if set(series) - VALID:
        raise ValueError('Expected U or D')
    return [match.span() for match in re.finditer('D{2,}', series)]


def minutes(series, interval=1):
    if interval <= 0:
        raise ValueError('Positive interval required')
    samples = sum(end - start for start, end in windows(series))
    return interval * samples


def loss(duration, rate):
    if rate < 0 or duration < 0:
        raise ValueError('Negative cost input')
    return duration * rate
