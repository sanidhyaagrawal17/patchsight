from datetime import datetime, timezone


def parse_cron_field(expr: str, min_val: int, max_val: int) -> set[int]:
    """Parse a single cron field supporting *, step (*/n, a-b/n), ranges (a-b), and lists."""
    values: set[int] = set()
    for part in expr.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"Empty cron token in '{expr}'")
        step = 1
        if "/" in part:
            base, step_str = part.split("/", 1)
            step = int(step_str)
            if step <= 0:
                raise ValueError("Cron step must be positive")
        else:
            base = part

        if base == "*":
            start, end = min_val, max_val
        elif "-" in base:
            start_s, end_s = base.split("-", 1)
            start, end = int(start_s), int(end_s)
        else:
            start = end = int(base)
            if "/" in part:
                end = max_val

        if start < min_val or end > max_val or start > end:
            raise ValueError(f"Cron range {start}-{end} out of bounds [{min_val}, {max_val}]")
        values.update(range(start, end + 1, step))
    return values


def matches_cron(dt: datetime, minute_expr: str, hour_expr: str, dow_expr: str) -> bool:
    """Return True if dt matches the cron minute, hour, and day-of-week (0=Sun..6=Sat)."""
    minutes = parse_cron_field(minute_expr, 0, 59)
    hours = parse_cron_field(hour_expr, 0, 23)
    dows = parse_cron_field(dow_expr, 0, 6)
    cron_dow = (dt.weekday() + 1) % 7
    return dt.minute in minutes and dt.hour in hours and cron_dow in dows


def is_within_window(dt: datetime, start_utc: datetime, end_utc: datetime) -> bool:
    """Check whether timezone-aware dt falls within [start_utc, end_utc] after UTC normalization."""
    if dt.tzinfo is None or start_utc.tzinfo is None or end_utc.tzinfo is None:
        raise ValueError("All datetimes must be timezone-aware")
    ts = dt.astimezone(timezone.utc)
    return start_utc.astimezone(timezone.utc) <= ts <= end_utc.astimezone(timezone.utc)
