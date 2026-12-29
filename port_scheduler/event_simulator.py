"""Clock, event queue, work progress, weather stops and breakdowns (BR-12 to BR-15).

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
    original_minutes: int = 0
    completion: int | None = None
    broke_at: int | None = None  # latest breakdown; hours are rounded from here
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

    def stopped_minutes(self, start: int, end: int) -> int:
        return sum(max(0, min(end, e) - max(start, s)) for s, e in self.stops)

    def _add_stop(self, start: int, end: int) -> None:
        merged: list[tuple[int, int]] = []
        for s, e in sorted(self.stops + [(start, end)]):
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
            else:
                merged.append((s, e))
        self.stops = merged

    def _add_working(self, start: int, minutes: int) -> int:
        """Clock time at which `minutes` of work after `start` are finished."""
        end = start + minutes
        for s, e in self.stops:
            if e > start and s < end:
                end += e - max(s, start)
        return end

    def _rate(self, job: Job) -> int:
        return job.bulk_rate or sum(self.cranes[c].moves_per_hour for c in job.cranes) * 85

    def _advance(self, job: Job, minute: int) -> None:
        if minute <= job.as_of:
            return
        worked = minute - job.as_of - self.stopped_minutes(job.as_of, minute)
        job.done = min(job.total, job.done + worked * self._rate(job))
        job.as_of = minute

    def _project(self, job: Job) -> None:
        """Work out the completion time again after any change."""
        job.version += 1
        if job.broke_at is None:
            job.completion = self._add_working(job.work_start, job.original_minutes)
        else:
            remaining, start, rate = job.total - job.done, job.as_of, self._rate(job)
            if job.join:
                join_at, crane_id = job.join
                before = (join_at - start - self.stopped_minutes(start, join_at)) * rate
                if before < remaining:
                    remaining, start = remaining - before, join_at
                    rate += self.cranes[crane_id].moves_per_hour * 85
            if rate == 0:
                job.completion = None  # waits for a crane
                return
            exact = self._add_working(start, _ceil_div(remaining, rate))
            since = exact - job.broke_at - self.stopped_minutes(job.broke_at, exact)
            job.completion = self._add_working(job.broke_at, _ceil_div(since, 60) * 60)
        for crane_id in job.cranes + ((job.join[1],) if job.join else ()):
            self.cranes[crane_id].free_at = job.completion
        self.push(job.completion, "PROJECTED", (job.vessel_id, job.version))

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
            self.cranes[crane_id].free_at = minute

    def times(self, vessel_id: str) -> tuple[int, int, int]:
        """(working, weather, port delay) minutes for the charges calculator."""
        job = self.jobs[vessel_id]
        working = job.completion - job.work_start
        weather = self.stopped_minutes(job.work_start, job.completion)
        return working, weather, max(0, working - weather - job.original_minutes)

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
            job.broke_at = minute
            if incoming:
                job.join = None
            else:
                job.cranes = tuple(c for c in job.cranes if c != crane_id)
            self._project(job)
            if job.join:
                continue
            spare = find_replacement(job.cranes, job.rail, self.cranes, minute)
            if spare is None:
                continue
            without = job.completion
            join_at = max(minute, self.cranes[spare].free_at) + RELOCATION_MINUTES
            job.join = (join_at, spare)
            self._project(job)
            last_hour = old is not None and old - minute <= 60
            if last_hour and without is not None and job.completion >= without:  # D-11
                job.join = None
                self.cranes[spare].free_at = minute
                self._project(job)
            else:
                self.push(join_at, "CRANE_JOIN", job.vessel_id)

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
