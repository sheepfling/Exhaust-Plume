# Radiant Plume documentation

**Radiant Plume** is the human-facing capability-family name for the exhaust-plume work in this repository.

> Visualize the plume. Evaluate its signature. Compose the focal plane.

Radiant Plume provides propulsive-plume capabilities for integration into a
larger infrared simulation environment. The package name, provider lifecycle,
and versioned `plume.*` contracts remain stable.

## Start here

- [See straight and curved plumes together](coverage/pairs.html) for 21 circular nozzles.
  Select a gas region or a pressure cell to read its size and properties.
- [Inspect returning gas](coverage/gas_return.html#cutaway) under
  direct opposition. Compare the [subsonic sizes and limits](validation/supplements/opposed_gas_v1/README.md).
- [Follow returning dye](coverage/return_flow.html) when a round
  water jet turns back past the opening. Compare observed widths in
  the [cold study](validation/supplements/opposed_return_v1/README.md).
- [Set wind from ahead or behind](coverage/rear_wind.html). See which
  gas regions and shock trains fit before a forward cut. Compare
  [three bearings](coverage/vehicle_standard.html) or include
  [experimental pressure trains](coverage/vehicle_combined.html).
  The [wind guide](full_plumes.md#moving-vehicle-across-the-sizing-guide)
  explains the difference between a cut and a mixing endpoint.
- [Compare plume sizes](coverage/sizes.html) across 9,732 settings in still air or crosswind.
  Choose a nozzle, gas and atmosphere in the [controlled sweep](coverage/gas.html).
  Explore the [other sizes and wind speeds](coverage/shapes.html),
  [choked openings](coverage/sonic_shapes.html) and [conditional bends](coverage/turn_shapes.html).
  Use **What changes with wind?** for matched comparisons and
  [pack the offline guide](full_plumes.md#use-the-guide-without-a-connection) for a single local file.
  [Download sizes at four concentrations](coverage/plume_estimates_v1.csv),
  [inspect pressure limits](coverage/pressure_limits.html) or
  [explore detailed geometry](coverage/full.html).
  [Overlay a pair](coverage/full.html#T2-A2-G2-under-wind?pair=10)
  and compare [sizes and gas properties](coverage/full_plumes_v1.csv),
  [gas by region and cell](coverage/full_regions_v1.csv),
  [additional wind and choked cases](coverage/additional_plumes_v1.csv),
  [supplemental regions](coverage/additional_regions_v1.csv),
  [recovery limits](coverage/mixing_limits_v1.csv),
  [pressure assumptions](coverage/pressure_adjustment_v1.csv),
  [air uptake assumptions](coverage/shear_sensitivity_v1.csv),
  [measured widths and gas properties](coverage/thx5.html),
  [off-design pressure measurements](coverage/mixed.html),
  [cold jet rates](coverage/round_jets.html),
  [dilution in wind](coverage/wind_dilution.html),
  [core contraction](coverage/shrinkage.html),
  [threshold sensitivity](coverage/full_sensitivity_v1.csv),
  [pressure measurements](coverage/pressure.html),
  [sonic exits](coverage/sonic.html),
  [early cell spacing](validation/supplements/mercier_sonic_spacing_v1/README.md),
  [velocity, width and temperature measurements](coverage/mixing.html) and
  [observed trajectories](coverage/crosswind.html). Check the
  [wind limits for weak jets](coverage/wind_limits.html) and compare
  [expansion in thin air and vacuum](coverage/expansion.html),
  [radial expansion](coverage/angular.html) and the
  [sonic free-jet reference](coverage/expansion_reference.html). The
  [sizing guide](full_plumes.md) covers point queries and GLB export.
- [Coverage matrix and master roadmap](product_suite_master_plan_v1.md) sets
  priorities, acceptance criteria and the next work for all three products.
- Inspect [straight shock cells](coverage/regions.html) or
  [straight and washed integral regions](coverage/washed.html). Compare
  still air with crosswind, sample a point or [export one case](product_mvp.md#simple-spatial-regions).
- Follow the [straight shock trains](coverage/train.html) through successive
  cells. Check [conservation and stop reasons](coverage/train_march_v1.csv),
  [grid refinement](coverage/train_refinement_v1.csv) and
  [relaxation sensitivity](coverage/train_sensitivity_v1.csv).
- [Interactive coverage matrix](coverage/index.html) opens offline. Filter
  [operating groups](coverage/matrix_v1.csv) and inspect [cases](coverage/probes_v1.csv).
- [Unified branch and verification status](product_suite_candidate_reconciliation_v1.md)
  records the December integration and outstanding checks.
- [Technical packet archive](product_suite_execution_roadmap_v1.md) preserves
  earlier implementation details and solver investigations.
- [Visualization survey](visualization_survey_v1.md) — plume products and the views they support.
- [Visualization demo backlog](visualization_demo_backlog_v1.md) — demo build and walkthrough.
- [Radiant Plume capability family](radiant_plume.md) — branding, scope, the product and capability map, naming policy, and maturity boundaries.
- [MVP product alignment](mvp_product_alignment.md) — canonical product/code boundaries and allowed derivations.
- [Interface contracts v1](interface_contracts_v1.md) — technical capability identities and lifecycle semantics.
- [Product MVP guide](product_mvp.md) — executable visualization and signature workflows, the downstream FPA boundary, and current limitations.
- [Mathematical model](mathematical_model.tex) — governing equations and current analytical plume model.
- [Validity envelope](validity_envelope.md) — current finite study envelope and validation matrix.

## Product map

| Suite product | Presentation name | Technical output | Product boundary |
| --- | --- | --- | --- |
| **Visualization** | Radiant Plume Shape | `plume.visual.sectioned-tube@1` | Renderer-neutral plume geometry and supported field views; visualization does not establish radiometric validity. |
| **Signature** | Radiant Plume Signature | `plume.signature.spectral-radiant-intensity@1` | Unresolved source spectral radiant intensity; current table-backed results remain engineering data, not externally validated physical spectra. |
| **Focal-Plane Array (FPA)** | Focal-Plane Array | `plume.image.spectral-radiance@1` | Composes eligible ray data through camera and detector operators. Measured-image acceptance remains open. |

**Sightline** labels the resolved ray-transfer capability,
`plume.optical.spectral-ray-transfer@1`. It supports downstream image
formation. No provider currently advertises a validated FPA image capability.
