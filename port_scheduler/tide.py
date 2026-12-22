"""Tide lookup and two-hour transit feasibility (BR-02 to BR-04)."""

from dataclasses import dataclass

MINUTES_PER_HOUR = 60
TRANSIT_MINUTES = 2 * MINUTES_PER_HOUR
TIDE_TABLE_DAYS = 14
HOURS_PER_DAY = 24
TIDE_TABLE_HOURS = TIDE_TABLE_DAYS * HOURS_PER_DAY


def _require_integer(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")


@dataclass(frozen=True)
class TideTable:
    """Fourteen days of hourly tide levels, in integer centimetres."""

    hourly_levels_cm: tuple[int, ...]

    def __post_init__(self) -> None:
        levels = tuple(self.hourly_levels_cm)
        if len(levels) != TIDE_TABLE_HOURS:
            raise ValueError(
                f"tide table must contain exactly {TIDE_TABLE_HOURS} hourly levels"
            )
        for index, level in enumerate(levels):
            _require_integer(level, f"hourly_levels_cm[{index}]")
        object.__setattr__(self, "hourly_levels_cm", levels)

    @property
    def horizon_minutes(self) -> int:
        return len(self.hourly_levels_cm) * MINUTES_PER_HOUR

    def level_at_minute(self, minute: int) -> int:
        """Return the step-function tide level covering an absolute minute."""
        _require_integer(minute, "minute")
        if minute < 0 or minute >= self.horizon_minutes:
            raise ValueError("minute is outside the tide table")
        return self.hourly_levels_cm[minute // MINUTES_PER_HOUR]

    def minimum_level_during(self, start_minute: int, duration_minutes: int) -> int:
        """Return the minimum level in all hourly cells overlapping an interval."""
        _require_integer(start_minute, "start_minute")
        _require_integer(duration_minutes, "duration_minutes")
        if start_minute < 0:
            raise ValueError("start_minute cannot be negative")
        if duration_minutes <= 0:
            raise ValueError("duration_minutes must be positive")
        end_minute = start_minute + duration_minutes
        if end_minute > self.horizon_minutes:
            raise ValueError("interval extends beyond the tide table")

        first_hour = start_minute // MINUTES_PER_HOUR
        last_hour = (end_minute - 1) // MINUTES_PER_HOUR
        return min(self.hourly_levels_cm[first_hour : last_hour + 1])


@dataclass(frozen=True, order=True)
class TidalWindow:
    """A half-open run of consecutive qualifying tide hours, in minutes."""

    start_minute: int
    end_minute: int

    def __post_init__(self) -> None:
        _require_integer(self.start_minute, "start_minute")
        _require_integer(self.end_minute, "end_minute")
        if self.start_minute < 0 or self.end_minute <= self.start_minute:
            raise ValueError("tidal window must have a positive, nonnegative range")


def required_tide_level_cm(vessel_draft_dm: int, berth_draft_dm: int) -> int:
    """Calculate draft + 1 m - berth draft in centimetres (BR-02, BR-03)."""
    _require_integer(vessel_draft_dm, "vessel_draft_dm")
    _require_integer(berth_draft_dm, "berth_draft_dm")
    if vessel_draft_dm < 0 or berth_draft_dm < 0:
        raise ValueError("drafts cannot be negative")
    return (vessel_draft_dm + 10 - berth_draft_dm) * 10


def _validate_search(required_level_cm: int, earliest_start_minute: int) -> None:
    _require_integer(required_level_cm, "required_level_cm")
    _require_integer(earliest_start_minute, "earliest_start_minute")
    if earliest_start_minute < 0:
        raise ValueError("earliest_start_minute cannot be negative")


def is_transit_feasible(
    tide_table: TideTable,
    required_level_cm: int,
    entry_start_minute: int,
) -> bool:
    """Check that the full half-open two-hour transit meets the tide threshold."""
    _validate_search(required_level_cm, entry_start_minute)
    if entry_start_minute + TRANSIT_MINUTES > tide_table.horizon_minutes:
        return False
    return (
        tide_table.minimum_level_during(entry_start_minute, TRANSIT_MINUTES)
        >= required_level_cm
    )


def earliest_feasible_transit_start(
    tide_table: TideTable,
    required_level_cm: int,
    earliest_start_minute: int,
) -> int | None:
    """Find the earliest feasible entry, including starts between hourly samples."""
    _validate_search(required_level_cm, earliest_start_minute)
    latest_start = tide_table.horizon_minutes - TRANSIT_MINUTES
    for candidate in range(earliest_start_minute, latest_start + 1):
        if is_transit_feasible(tide_table, required_level_cm, candidate):
            return candidate
    return None


def tidal_windows(
    tide_table: TideTable, required_level_cm: int
) -> tuple[TidalWindow, ...]:
    """Return all contiguous hourly windows at or above the required level."""
    _require_integer(required_level_cm, "required_level_cm")
    windows: list[TidalWindow] = []
    start_hour: int | None = None

    for hour, level in enumerate(tide_table.hourly_levels_cm):
        if level >= required_level_cm:
            if start_hour is None:
                start_hour = hour
        elif start_hour is not None:
            windows.append(
                TidalWindow(
                    start_hour * MINUTES_PER_HOUR,
                    hour * MINUTES_PER_HOUR,
                )
            )
            start_hour = None

    if start_hour is not None:
        windows.append(
            TidalWindow(
                start_hour * MINUTES_PER_HOUR,
                tide_table.horizon_minutes,
            )
        )
    return tuple(windows)
