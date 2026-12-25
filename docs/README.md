# Radiant Plume documentation

**Radiant Plume** is the human-facing capability-family name for the exhaust-plume work in this repository.

> Visualize the plume. Evaluate its signature. Compose the focal plane.

Radiant Plume provides propulsive-plume capabilities for integration into a
larger infrared simulation environment. The package name, provider lifecycle,
and versioned `plume.*` contracts remain stable.

## Start here

- [Unified branch and verification status](product_suite_candidate_reconciliation_v1.md)
  covers the December integration and outstanding checks.
- [Product suite master plan](product_suite_master_plan_v1.md) — program sequence,
  product boundaries, fidelity policy, dependencies, and release criteria.
- [Product suite execution roadmap](product_suite_execution_roadmap_v1.md) —
  the live technical queue, current status, and next work packet.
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
