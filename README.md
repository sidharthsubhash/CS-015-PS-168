# CS-015-PS-168

Python 3.10+ implementation of the port berth scheduling design. The repository
contains tide feasibility, berth fit, priority/queue decisions, the input
loader, the reporter, the golden-file test harness, the event simulator,
crane allocator and charges calculator. There is no command-line entry point yet.

All time values are integer minutes from the tide-table epoch. Vessel and berth
dimensions use integer decimetres; tide levels use integer centimetres. The
modules are deterministic; only the event simulator holds mutable state.

Run the unit tests from the repository root:

```powershell
py -m unittest discover -s tests -v
```

Run the simulator, crane and charges demo:

```powershell
py demo_my_part.py
```
