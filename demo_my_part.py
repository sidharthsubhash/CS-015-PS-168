"""One vessel, a crane breakdown and a weather stop, then its account."""

from port_scheduler.charges import settle
from port_scheduler.crane_allocator import CraneState, allocate_cranes
from port_scheduler.event_simulator import EventSimulator, Job
from port_scheduler.reporter import format_time, vessel_accounts

rail = ("C1", "C2", "C3", "C4")
sim = EventSimulator({c: CraneState(25) for c in rail})
cranes = allocate_cranes(1800, rail, sim.cranes, 0)  # 180 m ship
sim.start_job(Job("V1", work_start=0, quantity=850, cranes=cranes, rail=rail))
print("Cranes:", cranes, "| planned finish:", format_time(sim.jobs["V1"].completion))

sim.push(600, "CRANE_BREAKDOWN", "C2")
sim.push(720, "WEATHER_STOP", 120)
sim.run()

job = sim.jobs["V1"]
working, weather, delay = sim.times("V1")
print("Cranes:", job.cranes, "| actual finish:", format_time(job.completion))
print("Minutes: working", working, "weather", weather, "port delay", delay)
account = settle(
    "V1", 20000, 0, job.completion, job.completion, working, 18 * 60,
    weather_minutes=weather, port_delay_minutes=delay,
)
print(vessel_accounts([account]))
