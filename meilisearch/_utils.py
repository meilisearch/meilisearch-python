import re
from datetime import datetime
from functools import lru_cache

import pydantic

_ISO_DATE_TIME_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})?$"
)


@lru_cache(maxsize=1)
def is_pydantic_2() -> bool:
    try:
        # __version__ was added with Pydantic 2 so we know if this errors the version is < 2.
        # Still check the version as a fail safe incase __version__ gets added to verion 1.
        if int(pydantic.__version__[:1]) >= 2:  # type: ignore[attr-defined]
            return True

        # Raise an AttributeError to match the AttributeError on __version__ because in either
        # case we need to get to the same place.
        raise AttributeError  # pragma: no cover
    except AttributeError:  # pragma: no cover
        return False


def iso_to_date_time(iso_date: datetime | str | None) -> datetime | None:
    """Handle conversion of iso string to datetime.

    The microseconds from Meilisearch are sometimes too long for python to convert so this
    strips off the last digits to shorten it when that happens.
    """
    if not iso_date:
        return None

    if isinstance(iso_date, datetime):
        return iso_date

    match = _ISO_DATE_TIME_RE.match(iso_date)
    if match is None:
        raise ValueError(f"Invalid iso date format: {iso_date!r}")

    base, fraction, _offset = match.groups()
    # Meilisearch leaves out the fraction when it is zero, e.g. "2050-11-13T00:00:00Z",
    # and may send more than 6 fractional digits, which fromisoformat cannot parse.
    # Truncate the fraction to microseconds and drop the timezone designator so the
    # result stays a naive datetime, as before.
    normalized = f"{base}.{fraction[:6]}" if fraction else base
    return datetime.fromisoformat(normalized)
