# How much of a shock train is hidden by the cell limit?

[Inspect the zero-damping calculation](../../../coverage/pressure_tail.html) ·
[Trial controls](trials.csv) · [Pressure by cycle](cycles.csv) ·
[Original and extended results](comparison.json) · [Long histories](tail_cycles.csv) ·
[Long-run checks](tail.json)

In the [damping comparison](../relaxation_tm84521_v1/README.md) a Mach 2
jet with β = 1.85 still oscillated at the 64-cell limit. On 32 rings
the largest pressure difference in that cycle was 18.52% of ambient.
The specified decay threshold is 1%. The nozzle and pressure condition
come from the [off-axis survey](../radial_tm84521_v1/README.md).
The long pressure histories are calculations. The published traverses
end much earlier.

The comparison removes the imposed decay of radial velocity. Waves
can still weaken through shock losses and numerical diffusion. The
pressure calculation follows the undiluted reference jet. The path
coordinate then accounts for contraction of the core as surrounding
air enters the stream. Both distances are in nozzle exit diameters (D).

## What happened at the limits?

On 32 rings the 256-cycle calculation matches all 19,200 original
stations exactly. At cycle 256, the maximum pressure difference is
still 5.80% of ambient. The last complete cycle ends at 646.20 D in
the undiluted reference and 87.17 D along the modeled plume path.
Neither position establishes pressure decay.

With the limits raised again, the 32-ring calculation first reaches
two consecutive cycles within 1% of ambient at the end of cycle
565. This is at 1,425.78 D on the reference jet and 129.97 D on
the modeled plume. The largest relative flux error over 170,283
stations is below 1.71 × 10⁻¹¹. The pressure ratio in the final
cycle ranges from 0.99010 to 1.00993. The local stagnation
pressure increase check reaches 0.04984%.

At cycle 64 the finer grid of 64 rings reaches 42.85 D along
the path with a 32.60% peak pressure departure. The coarser grid
reaches 42.83 D with 18.52%. Similar lengths for a given number
of cycles can mask a large difference in the remaining amplitude.

The finer grid reaches the threshold only on cycles 2,260 and
2,261. Its last peak departures are 1.00072%, 0.99929% and
0.99777%. The 64-ring result includes 1,362,531 stations.
Even with a small flux residual the count has no support as a
grid-independent prediction.

| Rings | First qualifying pair | Reference distance / D | Modeled path / D | Maximum discharge imbalance |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 564–565 | 1,425.78 | 129.97 | 1.71 × 10⁻¹¹ or less |
| 64 | 2,260–2,261 | 5,706.37 | 260.75 | 1.57 × 10⁻¹² or less |

The cycle outlets share the forward march. Compute the absolute change
between successive outlets before rounding and divide by the first
outlet value for each flux. Leave the first row blank. At 32 and
64 rings every change in mass flow, thrust including pressure and
energy flux is below 2 × 10⁻¹⁵. Differences this small depend on
floating-point rounding. The check against the nozzle discharge uses
every section, including those between outlets.

The computed end depends on the selected pressure tolerance, the
grid and the radial damping assumption. None of these long counts
enters the plume size estimates.

## Checks on every cycle

The [first follow-up](protocol.json) compares 64 cycles and 75,000
accepted steps with 256 cycles and 300,000 steps. The initial state,
grid, pressure tolerance, inlet and numerical method stay fixed. During
each replay compare the coordinates, ring radii, density, both velocity
components, Mach number, pressure and temperature at every original
station bit for bit. Recheck the mass, axial impulse and total enthalpy
flux from the gas at each disk and the total pressure change across
each complete cycle. Compare the original trial against the pressure
study before reporting the result.

The [long calculation](tail_protocol.json) uses the same state at the
inlet transfer, including the sign of radial motion, pressure extrema
in the open cycle and the count of consecutive weak cycles. It uses
the same time stepping and reconstruction as the stored runs. Audit
small blocks and release their arrays. Save the end index, pressure
range, fluxes and integrated path of every complete cycle. The last
disk of a cycle also supplies the first pressure sample of the next.
A block boundary does not restart the wave. Compare every earlier
cycle against the stored histories.

Two consecutive cycles must each stay within 1% of ambient on all
rings for the entire cycle. A sonic limit, a local pressure warning,
or exhausting either budget without reaching this criterion leaves
no supported decay distance. The long controls allow up to 16,384
cycles and ten million accepted steps. The extra calculations do
not override the original stops, change the paired statistics or
supply new sizing fields.

## Every original 64-cycle stop without radial damping

[Interactive comparison](../../../coverage/undamped.html) ·
[Trial register](undamped.csv) · [Cycle histories](undamped_cycles.csv) ·
[Grid pairs](undamped_pairs.csv) · [Protocol](undamped_protocol.json) ·
[Summary and hashes](undamped.json)

Of 50 calculations at zero imposed damping, 28 reached the earlier
64-cycle limit. Repeating those with larger budgets preserves their
first 64 cycles. All 28 reach the two-cycle pressure threshold. The
other 22 originally stopped at the axial sonic limit (13), contact
condition (7) or outlet check (2). Extra distance cannot clear those
checks, so these rows retain their original stops.

The extensions contain 35,978 complete cycles. Across all stations
the maximum relative flux residual is below 8.48 × 10⁻¹⁰. Between
successive cell outlets the largest changes relative to the first
outlet stay below 2.25 × 10⁻¹⁰ in mass and energy flow and
2.59 × 10⁻¹¹ in thrust. Two 64-ring trials still carry a pressure
warning, at design Mach 1.5 with β = 1.34 and at Mach 2 with
β = 2.00. Their cycle counts remain visible but their endpoint
distances are blank.

| Grid | Endpoints without a pressure warning | Completed cycles | Modeled pressure reach / D |
| --- | ---: | ---: | ---: |
| 32 rings | 16 | 321–722 | 44.16–147.77 |
| 64 rings | 10 | 1,401–2,831 | 89.43–260.75 |

Compare only the ten settings that give an endpoint on both grids.
The 64-to-32-ring ratios range from 3.83 to 4.23 in cycle count
and 1.96 to 2.06 in distance. The median ratios are 4.000 and
2.005. The counts keep increasing as the grid changes, even when
conservation is tight. These controls test the effect of numerical
dissipation. None supplies a physical length for the sizing guide.

## Reproduce

After the [parent comparison](../relaxation_tm84521_v1/README.md),
run these commands from the repository root.

```sh
PYTHONPATH=src python3 -m scripts.validate_cell_limit --check
PYTHONPATH=src python3 -m scripts.validate_pressure_tail --check
PYTHONPATH=src python3 -m scripts.validate_undamped_trains --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_cell_limit.py tests/src/validation/test_pressure_tail.py tests/src/validation/test_undamped_trains.py
```

Omit `--check` to regenerate the output in that order.
