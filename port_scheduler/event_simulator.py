"""Clock, event queue, work progress, weather, breakdowns and shifts (BR-12 to BR-15, BR-22).

Work is held in integer units, so no floats are used:
containers: total = TEU * 6000, per minute = sum(moves per hour) * 85
bulk:       total = tonnes * 60, per minute = berth rate in tonnes per hour
"""

import heapq
from dataclasses import dataclass

from .crane_allocator import CraneState, find_replacement

RELOCATION_MINUTES = 60
# The design leaves "type rank" open: free resources before taking arrivals.
RANK = {
    "WORK_COMPLETE": 0,
    "PROJECTED": 1,
    "CRANE_BREAKDOWN": 2,
    "WEATHER_STOP": 3,
    "CRANE_JOIN": 4,
    "ACTUAL_ARRIVAL": 5,
}


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


@dataclass
class Job:
    vessel_id: str
    work_start: int
    quantity: int
    cranes: tuple[str, ...] = ()
    rail: tuple[str, ...] = ()
    bulk_rate: int = 0
    done: int = 0
    as_of: int = 0
    join: tuple[int, str] | None = None  # (minute, incoming crane)
    join_requested: int = 0
    shift: tuple[int, int] | None = None  # (start, end) of the one allowed shift
    original_minutes: int = 0
    completion: int | None = None
    rate_changed_at: int | None = None  # hours are rounded from here
    closed: bool = False
    version: int = 0

    @property
    def total(self) -> int:
        return self.quantity * (60 if self.bulk_rate else 6000)


class EventSimulator:
    def __init__(self, cranes: dict[str, CraneState], on_arrival=None, dispatch=None):
        self.cranes = cranes
        self.on_arrival = on_arrival or (lambda sim, minute, vessel_id: None)
        self.dispatch = dispatch or (lambda sim, minute: None)
        self.jobs: dict[str, Job] = {}
        self.stops: list[tuple[int, int]] = []
        self._queue: list = []
        self._sequence = 0

    def push(self, minute: int, kind: str, data) -> None:
        heapq.heappush(self._queue, (minute, RANK[kind], self._sequence, kind, data))
        self._sequence += 1

    def load_events(self, events) -> None:
        """Queue the loader's Event records."""
        for event in events:
            data = event.params["minutes"] if event.type == "WEATHER_STOP" else event.target
            self.push(event.minute, event.type, data)

    def stopped_minutes(self, start: int, end: int, job: Job | None = None) -> int:
        """Weather minutes in a span, plus the job's shift minutes if a job is given."""
        return sum(max(0, min(end, e) - max(start, s)) for s, e in self._stops_for(job))

    def _stops_for(self, job: Job | None) -> list[tuple[int, int]]:
        if job is None or job.shift is None:
            return self.stops
        return self._merge(self.stops + [job.shift])

    @staticmethod
    def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
        merged: list[tuple[int, int]] = []
        for s, e in sorted(spans):
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
            else:
                merged.append((s, e))
        return merged

    def _add_stop(self, start: int, end: int) -> None:
        self.stops = self._merge(self.stops + [(start, end)])

    def _add_working(self, start: int, minutes: int, job: Job) -> int:
        """Clock time at which `minutes` of work after `start` are finished."""
        end = start + minutes
        for s, e in self._stops_for(job):
            if e > start and s < end:
                end += e - max(s, start)
        return end

    def _open_jobs(self) -> list[Job]:
        return [job for job in self.jobs.values() if not job.closed]

    def _claim(self, crane_id: str) -> None:
        """A crane is free only when every job holding or reserving it has finished."""
        ends = [
            job.completion
            for job in self._open_jobs()
            if job.completion is not None
            and (crane_id in job.cranes or (job.join and job.join[1] == crane_id))
        ]
        if ends:
            self.cranes[crane_id].free_at = max(ends)

    def _release(self, crane_id: str, minute: int) -> None:
        self.cranes[crane_id].free_at = minute
        self._claim(crane_id)
        if not any(crane_id in job.cranes for job in self._open_jobs()):
            self._retime_joins(crane_id, minute)

    def _retime_joins(self, crane_id: str, available: int) -> None:
        """Move a reserved crane's arrival when its current job ends earlier or later."""
        for job in self._open_jobs():
            if job.join and job.join[1] == crane_id:
                join_at = max(job.join_requested, available) + RELOCATION_MINUTES
                if join_at != job.join[0]:
                    job.join = (join_at, crane_id)
                    self._project(job)
                    self.push(join_at, "CRANE_JOIN", job.vessel_id)

    def _rate(self, job: Job) -> int:
        return job.bulk_rate or sum(self.cranes[c].moves_per_hour for c in job.cranes) * 85

    def _advance(self, job: Job, minute: int) -> None:
        if minute <= job.as_of:
            return
        worked = minute - job.as_of - self.stopped_minutes(job.as_of, minute, job)
        job.done = min(job.total, job.done + worked * self._rate(job))
        job.as_of = minute

    def _project(self, job: Job) -> None:
        """Work out the completion time again after any change."""
        job.version += 1
        if job.rate_changed_at is None:
            job.completion = self._add_working(job.work_start, job.original_minutes, job)
        else:
            remaining, start, rate = job.total - job.done, job.as_of, self._rate(job)
            if job.join:
                join_at, crane_id = job.join
                before = (join_at - start - self.stopped_minutes(start, join_at, job)) * rate
                if before < remaining:
                    remaining, start = remaining - before, join_at
                    rate += self.cranes[crane_id].moves_per_hour * 85
            if rate == 0:
                job.completion = None  # waits for a crane
                return
            anchor = job.rate_changed_at
            exact = self._add_working(start, _ceil_div(remaining, rate), job)
            since = exact - anchor - self.stopped_minutes(anchor, exact, job)
            job.completion = self._add_working(anchor, _ceil_div(since, 60) * 60, job)
        self.push(job.completion, "PROJECTED", (job.vessel_id, job.version))
        for crane_id in job.cranes + ((job.join[1],) if job.join else ()):
            self._claim(crane_id)
        for crane_id in job.cranes:
            self._retime_joins(crane_id, job.completion)

    def start_job(self, job: Job) -> None:
        job.as_of = job.work_start
        rate = self._rate(job)
        if rate <= 0:
            raise ValueError("a job needs cranes or a bulk handling rate")
        job.original_minutes = _ceil_div(_ceil_div(job.total, rate), 60) * 60  # BR-12, BR-13
        self.jobs[job.vessel_id] = job
        self._project(job)

    def _close(self, job: Job, minute: int) -> None:
        self._advance(job, minute)
        job.completion, job.closed = minute, True
        for crane_id in job.cranes + ((job.join[1],) if job.join else ()):
            self._release(crane_id, minute)

    def times(self, vessel_id: str) -> tuple[int, int, int]:
        """(working, weather, port delay) minutes for the charges calculator."""
        job = self.jobs[vessel_id]
        working = job.completion - job.work_start
        weather = self.stopped_minutes(job.work_start, job.completion)
        delay = working - weather - self.shift_minutes(vessel_id) - job.original_minutes
        return working, weather, max(0, delay)

    def shift_minutes(self, vessel_id: str) -> int:
        """Shift time inside the working period, not already counted as weather."""
        job = self.jobs[vessel_id]
        span = (job.work_start, job.completion)
        return self.stopped_minutes(*span, job) - self.stopped_minutes(*span)

    def shift_vessel(
        self,
        minute: int,
        vessel_id: str,
        duration: int,
        vessel_priority: int,
        incoming_priority: int,
        cranes: tuple[str, ...] = (),
        rail: tuple[str, ...] = (),
        bulk_rate: int = 0,
    ) -> None:
        """Port-decided move to another berth (BR-22, D-14). No charge is raised."""
        job = self.jobs[vessel_id]
        if job.closed:
            raise ValueError("work is already complete")
        if job.shift is not None:
            raise ValueError("at most one shift per vessel")
        if incoming_priority >= vessel_priority:
            raise ValueError("a shift is only allowed for a higher priority class")
        others = [j for j in self._open_jobs() if j is not job]
        for c in cranes:
            busy = any(c in j.cranes or (j.join and j.join[1] == c) for j in others)
            if busy or self.cranes[c].broken:
                raise ValueError(f"crane {c} is not available")
        if not (cranes or bulk_rate):
            raise ValueError("the new berth needs cranes or a bulk handling rate")
        self._advance(job, minute)
        old_rate, old_cranes = self._rate(job), job.cranes
        old_join, job.join = job.join, None
        job.cranes, job.rail, job.bulk_rate = cranes, rail, bulk_rate
        job.shift = (minute, minute + duration)
        if self._rate(job) != old_rate:
            job.rate_changed_at = minute
        self._project(job)
        for c in old_cranes + ((old_join[1],) if old_join else ()):
            if c not in cranes:
                self._release(c, minute)

    def _breakdown(self, minute: int, crane_id: str) -> None:
        self.cranes[crane_id].broken = True
        for job in self.jobs.values():
            if job.closed:
                continue
            incoming = job.join is not None and job.join[1] == crane_id
            if not incoming and crane_id not in job.cranes:
                continue
            old = job.completion
            self._advance(job, minute)
            job.rate_changed_at = minute
            if incoming:
                job.join = None
            else:
                job.cranes = tuple(c for c in job.cranes if c != crane_id)
            self._project(job)
            if job.join:
                continue
            reserved = {j.join[1] for j in self._open_jobs() if j.join}
            spare = find_replacement(job.cranes, job.rail, self.cranes, minute)
            if spare in reserved:
                spare = None
            if spare is None:
                continue
            without = job.completion
            join_at = max(minute, self.cranes[spare].free_at) + RELOCATION_MINUTES
            job.join, job.join_requested = (join_at, spare), minute
            self._project(job)
            last_hour = old is not None and old - minute <= 60
            if last_hour and without is not None and job.completion >= without:  # D-11
                job.join = None
                self._project(job)
                self._release(spare, minute)
            else:
                self.push(job.join[0], "CRANE_JOIN", job.vessel_id)

    def _handle(self, minute: int, kind: str, data) -> None:
        if kind == "ACTUAL_ARRIVAL":
            self.on_arrival(self, minute, data)
        elif kind == "CRANE_BREAKDOWN":
            self._breakdown(minute, data)
        elif kind == "WEATHER_STOP":  # data is the duration in minutes
            running = [job for job in self.jobs.values() if not job.closed]
            for job in running:
                self._advance(job, minute)
            self._add_stop(minute, minute + data)
            for job in running:
                self._project(job)
        elif kind == "CRANE_JOIN":
            job = self.jobs[data]
            if not job.closed and job.join and job.join[0] == minute:
                self._advance(job, minute)
                job.cranes = tuple(sorted(job.cranes + (job.join[1],), key=job.rail.index))
                job.join = None
                self._project(job)
        elif kind == "PROJECTED":
            job = self.jobs[data[0]]
            if not job.closed and job.version == data[1]:
                self._close(job, minute)
        elif kind == "WORK_COMPLETE":
            job = self.jobs.get(data)
            if job and not job.closed:
                self._close(job, minute)

    def run(self) -> None:
        while self._queue:
            minute, _, _, kind, data = heapq.heappop(self._queue)
            self._handle(minute, kind, data)
            self.dispatch(self, minute)
