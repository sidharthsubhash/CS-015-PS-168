"""Berth hire, overstay, demurrage, despatch and rebate (BR-16 to BR-22).

Pure functions. All money is integer paise and all times integer minutes.
"""

from .reporter import Account

HIRE_PAISE_PER_GRT_HOUR = 450
DEMURRAGE_PAISE_PER_HOUR = 2_500_000
OVERSTAY_GRACE_MINUTES = 4 * 60
REBATE_WAIT_MINUTES = 24 * 60


def _started_hours(minutes: int) -> int:
    return -(-max(0, minutes) // 60)


def _half_up(numerator: int, denominator: int) -> int:
    return (2 * numerator + denominator) // (2 * denominator)


def settle(
    vessel_id: str,
    grt: int,
    occupied_from: int,
    completion: int,
    departure: int,
    working_minutes: int,
    laytime_minutes: int,
    weather_minutes: int = 0,
    port_delay_minutes: int = 0,
    shift_minutes: int = 0,
    wait_minutes: int = 0,
    tide_blocked_minutes: int = 0,
) -> Account:
    """Build one vessel's account.

    working_minutes is the TOTAL clock time from work start to completion,
    including weather, shift and breakdown delays. Do not subtract them first:
    pass them in weather_minutes, shift_minutes and port_delay_minutes and they
    are removed here. EventSimulator.times() and shift_minutes() give these.
    """
    hire = HIRE_PAISE_PER_GRT_HOUR * grt * _started_hours(departure - occupied_from)
    # Hire already counts every hour once, so the surcharge adds 1x to make 2x.
    overstay = HIRE_PAISE_PER_GRT_HOUR * grt * _started_hours(
        departure - completion - OVERSTAY_GRACE_MINUTES
    )
    used = working_minutes - weather_minutes - port_delay_minutes - shift_minutes
    excess = used - laytime_minutes
    demurrage = _half_up(DEMURRAGE_PAISE_PER_HOUR * excess, 60) if excess > 0 else 0
    despatch = _half_up(DEMURRAGE_PAISE_PER_HOUR * -excess, 120) if excess < 0 else 0
    congestion = wait_minutes - tide_blocked_minutes
    rebate = _half_up(hire, 10) if congestion > REBATE_WAIT_MINUTES else 0
    return Account(vessel_id, hire, overstay, demurrage, despatch, rebate)
