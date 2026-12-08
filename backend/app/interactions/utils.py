from datetime import datetime, timedelta, timezone

TIMEFRAMES = {
    "1h": timedelta(hours=1),
    "1d": timedelta(days=1),
    "15d": timedelta(days=15),
    "30d": timedelta(days=30),
    "1y": timedelta(days=365),
}

PREVIEW_LENGTH = 120


def timeframe_start(timeframe: str) -> datetime | None:
    """Earliest created_at for a timeframe like '1d'; None for 'all' or an unknown value."""
    delta = TIMEFRAMES.get(timeframe)
    return datetime.now(timezone.utc) - delta if delta else None


def message_preview(text: str) -> str:
    return text[:PREVIEW_LENGTH] + "..." if len(text) > PREVIEW_LENGTH else text
