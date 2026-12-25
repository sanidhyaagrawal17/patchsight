from datetime import datetime, timedelta, timezone

from src.cron import is_within_window


def test_scheduled_window_timezone_offset():
    ist = timezone(timedelta(hours=5, minutes=30))
    start_utc = datetime(2025, 1, 1, 10, 0, tzinfo=timezone.utc)
    end_utc = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    # 16:30 IST == 11:00 UTC (inside window)
    assert is_within_window(datetime(2025, 1, 1, 16, 30, tzinfo=ist), start_utc, end_utc)
    # 11:00 IST == 05:30 UTC (outside window even though local clock says 11:00!)
    assert not is_within_window(datetime(2025, 1, 1, 11, 0, tzinfo=ist), start_utc, end_utc)
