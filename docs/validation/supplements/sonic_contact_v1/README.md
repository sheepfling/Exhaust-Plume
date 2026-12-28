# Can a different startup resolve a choked inlet contact?

[View the pressure distances](../../../coverage/sonic_face.html#npr-sonic-5/50/0.1/pressure-cells/peak_departure/long) ·
[Original entrance](../sonic_entrance_v1/README.md) ·
[Pressure trials](trials.csv) · [Startup comparisons](repeatability.csv) ·
[Regions](regions.csv) · [Cell transfers](handoffs.csv)

The [protocol](protocol.json) selects long entrances where an
upstream contact prevented a forward solution during iteration. At
a reservoir pressure five times ambient, the earlier 64-ring trial
stopped while the other nine reached the numerical decay criterion.
That single failure withholds a shock endpoint across all four winds.

Use the [two-sided startup](../mixed_contact_v1/README.md). During
the iteration a temporary upstream wave can draw its state from
the right. At convergence, require the same strictly forward flux
operator and outlet checks as before. Keep the same Mach 1 injection,
entrance length and 60,000-iteration budget. The startup steps have
no physical distance in the plume.

## Reading the result

Run all ten trials at 40 startup steps per ring. Independently
repeat the 12- and 32-ring trials and every refused contact at
100 steps per ring. Require the full pressure checks and two weak
cycles in succession with every ring within 1% of ambient. Compare
each slower result to its corresponding main trial. Compare every
successful original grid with its new main trial. Each pair must
agree in cycle count and match within 0.1% in pressure distance for
all four winds. Counts on different grids can vary.

[comparison.json](comparison.json) preserves each attempt and
the admission decision. In the viewer, open the pressure checks
to compare the previous trial and both startup rates. A retained
field uses the 32-ring main trial with three mixing resolutions,
the original geometry and the cell transfer checks. A failed
comparison withholds the pressure train. The uniform atmosphere,
damping model and mixing law still limit the resulting estimates.
There is no change to the number of physical guide settings.

## Results

Twenty of the 26 trials reach pressure decay. All four 64-ring
calculations stop at the iteration limit. At 48 rings the 4.8
case loses contact and the 5 case runs out of iterations. For
both ratios the earlier gas estimate therefore remains in force.
The [later transfer](../sonic_transfer_v1/README.md) checks how
far the stationary calculation must extend.

## Reproduce

```sh
PYTHONPATH=src python3 -m scripts.validate_sonic_contact --check
PYTHONPATH=src python3 -m scripts.coverage_sonic_face --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_sonic_contact.py
```
