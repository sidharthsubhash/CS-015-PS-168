# CS-015-PS-168

Python 3.10+ implementation of the port berth scheduling design. The repository
contains tide feasibility, berth fit, priority/queue decisions, the input
loader, the reporter and the golden-file test harness. The event simulator,
crane allocator and charges calculator are not yet in the repository.

All time values are integer minutes from the tide-table epoch. Vessel and berth
dimensions use integer decimetres; tide levels use integer centimetres. The
modules are deterministic and contain no shared mutable state.

Run the unit tests from the repository root:

```powershell
py -m unittest discover -s tests -v
```
