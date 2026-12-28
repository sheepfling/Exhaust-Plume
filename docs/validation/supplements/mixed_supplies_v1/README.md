# Gas comparisons at 800 K

[Compare shapes](../../../coverage/pairs.html#round-4-0/pa-101325/0.1/cells/1?pressure=mixed&gas=1.2-800) ·
[Matched results](../../../coverage/mixed_comparison_v1.csv) ·
[Coverage matrix](../../../product_suite_master_plan_v1.md)

The [selection](protocol.json) adds two heat capacity ratios to the
[reference pressure calculation](../mixed_start_v1/protocol.json).
All cases use the same molar mass, 2.0265 MPa reservoir and 0.01 m²
throat. The ambient temperatures and pressures are fixed for each
comparison, even when the discharge changes. A pressure setting
described as matched at γ = 1.4 can therefore have waves for γ = 1.2
or 1.67.

Each gas has 136 eligible supersonic launches in the continuum part
of the survey. The exit pressure must be between one quarter and
four times ambient. A parallel discharge exactly at ambient pressure
requires no external pressure train and is excluded. A nonzero
lip slope can still require turning. The geometry comparison uses
both still air and a 50 m/s transverse wind.

## How to read a result

The 544 wind cases were already in the size guide. The preferred
results give 126 trains and 418 bulk estimates. The experimental
calculation changes the inlet and the pressure grids. Its pressure
trial count, cell counts and positions remain separate from the
preferred results.

- [All 2,720 trials](trials.csv) include the stopping reason. A
  rejected pressure trial leaves the requested endpoint blank.
- [Gas and geometry by region](regions.csv) use the 32-ring
  pressure field and the finest of three aligned mixing grids.
  Select one partition at a time when adding volumes or masses.
- [Cell boundaries](handoffs.csv) track the actual ring fluxes.
  Each subsequent cycle starts on the previous outlet disk.
- [γ = 1.2](fields_g1.2_t800.json) and [γ = 1.67](fields_g1.67_t800.json)
  contain the launch decisions, numerical checks, retained geometry
  and replay inputs.
- The [mesh ledger](../../../coverage/mixed_supplies_meshes_v1.json)
  checks the full and cutaway GLBs and matches their gas inventories.

The [other temperature series](../mixed_temperatures_v1/README.md)
repeat the same comparison at 500 and 1,500 K. Varying γ is an
ideal-gas sensitivity study. The model does not represent variable
heat capacity, chemical reactions, radiation or condensation.

## Reproduce

Run from the source tree with the package installed. The combined
page needs the original and additional gas and temperature studies.

```sh
python3 -m scripts.coverage_mixed_supplies --check
python3 -m scripts.coverage_pairs --check
node scripts/check_mixed_meshes.cjs --supplies --check
```
