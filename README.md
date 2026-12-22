# CS-015-PS-168

Python 3.10+ implementation of the port berth scheduling design. This initial
slice contains Sidharth's owned modules: tide feasibility, berth fit, and
priority/queue decisions. The event simulator, crane allocator, input loader,
reporter, and charges calculator remain separate team modules.

All time values are integer minutes from the tide-table epoch. Vessel and berth
dimensions use integer decimetres; tide levels use integer centimetres. The
modules are deterministic and contain no shared mutable state.

Run the unit tests from the repository root:

```powershell
py -m unittest discover -s tests -v
```
