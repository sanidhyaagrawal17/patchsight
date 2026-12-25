from datetime import datetime, timezone

from src.cron import matches_cron, parse_cron_field


def test_cron_step_and_range_parsing():
    assert parse_cron_field("*/15", 0, 59) == {0, 15, 30, 45}
    assert parse_cron_field("1-5", 0, 6) == {1, 2, 3, 4, 5}
    assert parse_cron_field("10-20/5", 0, 59) == {10, 15, 20}
    # Monday 2025-01-06 09:30 UTC (cron_dow = 1)
    assert matches_cron(datetime(2025, 1, 6, 9, 30, tzinfo=timezone.utc), "*/15", "9", "1-5")
    # Sunday 2025-01-05 09:30 UTC (cron_dow = 0)
    assert not matches_cron(datetime(2025, 1, 5, 9, 30, tzinfo=timezone.utc), "*/15", "9", "1-5")
