from datetime import datetime as D

from styleengine.evaluate import next_window


def test_window():
    assert next_window("22:00", 480, D(2026, 12, 27, 15, 0)) == (D(2026, 12, 27, 22), D(2026, 12, 28, 6))
    assert next_window("22:00", 480, D(2026, 12, 28, 1, 0)) == (D(2026, 12, 27, 22), D(2026, 12, 28, 6))
    assert next_window("22:00", 480, D(2026, 12, 28, 6, 0)) == (D(2026, 12, 28, 22), D(2026, 12, 29, 6))
