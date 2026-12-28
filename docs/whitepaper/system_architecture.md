# System architecture and interface map

This page is the Mermaid-renderable companion to the mathematical discussion
in [`main.tex`](main.tex). It describes boundaries present in the source tree;
it is not a claim that every model supports every product. Provider
capabilities, readiness assessments, and claim ceilings remain provider- and
lane-specific.

## System-level data paths

```mermaid
flowchart LR
  subgraph MODELS["Model and data sources"]
    GAS["Gas states and nozzle"]
    ZONE["Zone and shock-cell models"]
    TRAIN["Reduced-order shock train"]
    INT["Straight and curved integral models"]
    MOC["Planar MOC research lane"]
    ASSET["Signature-table asset"]
    PROFILE["Explicit gray or LTE optical profile"]
    RAYREQ["Explicit ray request"]
    GAS --> ZONE
    GAS --> TRAIN
    GAS --> INT
    GAS --> MOC
  end

  subgraph ADAPTERS["Readiness-gated adapters"]
    VISADAPT["Visual provider adapters"]
    SUPPORT["Standardized model geometry/support"]
    MODEL_SIG["Model-to-signature bridge"]
    TABLE["Table-lookup provider"]
    GRAY["Gray ray-transfer provider"]
    FAR["Far-field projected-area operator"]
    ZONE --> VISADAPT
    TRAIN --> VISADAPT
    INT --> VISADAPT
    MOC --> VISADAPT
    ZONE -. "supported lane only" .-> SUPPORT
    TRAIN -. "supported lane only" .-> SUPPORT
    INT -. "supported lane only" .-> SUPPORT
    MOC -. "research-only adapter" .-> SUPPORT
    SUPPORT --> MODEL_SIG
    PROFILE --> MODEL_SIG
    MODEL_SIG --> GRAY
    RAYREQ --> GRAY
    ASSET --> TABLE
    GRAY --> FAR
  end

  subgraph CONTRACTS["Versioned provider lifecycle and products"]
    LIFE["Provider → session → immutable snapshot<br/>capability + typed request"]
    VIS["Visual sectioned-tube result"]
    SIG["Spectral radiant-intensity result"]
    RAY["Resolved ray-transfer result"]
    VISADAPT --> LIFE
    TABLE --> LIFE
    GRAY --> LIFE
    LIFE --> VIS
    LIFE --> SIG
    LIFE --> RAY
    FAR --> SIG
  end

  subgraph CONSUMERS["Downstream consumers and evidence"]
    EXPORT["Serialization, mesh, plots, galleries"]
    SENSOR["Explicit sensor/FPA operators"]
    VALID["Validation and comparison reports"]
    VIS -.-> EXPORT
    SIG -.-> EXPORT
    RAY -.-> SENSOR
    SIG -.-> SENSOR
    VIS -.-> VALID
    SIG -.-> VALID
    RAY -.-> VALID
    MOC -.-> VALID
  end

  LEGACY["Legacy study CLI"] --> ZONE
```

Solid arrows indicate a modeled or product path represented by the current
implementation. Dashed arrows indicate a conditional adapter, downstream
consumer, or evidence relationship; they do not imply automatic promotion or
cross-product inference. In particular, a visual envelope is not itself a
flow field, a table lookup is not a solved radiation model, and a ray result
does not by itself define detector counts. The legacy study CLI remains a
separate entry point from the versioned provider lifecycle.

## Full-plume visualization

The [full-plume study](../full_plumes.md) has a separate command path
through `exhaust-plume-visualize --full`. A still-air discharge and its
pressure solution supply the reference states. The program subtracts
the nozzle velocity from the ground-frame air velocity and computes
entrainment, section positions and gas properties for the resulting
vector. The study keeps a missing pressure-cell count distinct from a
pressure-matched control with zero cycles.

```mermaid
flowchart LR
  INPUT["Full plume case"] --> DISCHARGE["Nozzle and reference pressure"]
  INPUT --> MOTION["Air relative to nozzle"]
  DISCHARGE --> COUPLED["Pressure mapping and mixing"]
  MOTION --> COUPLED
  DISCHARGE --> WINDOW["Vacuum or rarefied window"]
  COUPLED --> POS["Following or transverse flow"]
  COUPLED --> CUT["Opposing flow to forward cut"]
  COUPLED --> TURN["Oblique turn after transfer"]
  POS --> OWN["Unique gas regions and flux audit"]
  CUT --> OWN
  TURN --> OWN
  WINDOW --> OWN
  OWN --> OUT["Profiles, meshes and gas inventories"]
```

The forward cut and optional turn are alternative fields. A single
field uses one owner at a given location. A directly opposing jet has
no modeled return branch. The [direction comparison](../coverage/wind_angles.html)
keeps unavailable fields in its ledger and distinguishes a cut from
the local mixing endpoint. These outputs support visualization and
numerical checks. The signature and focal-plane products require
additional optical and instrument inputs.

## Prescribed mission-time composition

```mermaid
flowchart LR
  SCHED["Caller-declared, ordered MissionState schedule"] --> TL["MissionTimeline.sample_at(t)<br/>bounded interpolation; no extrapolation"]
  CURSOR["Immutable MissionCursor"] --> TL
  TL --> STATE["Sampled MissionState<br/>pose + interpolated numeric controls + held context"]

  STATE --> VRES["visualization_at(state)<br/>caller-owned flow/model resolver"]
  VRES --> VIS["Canonical visual snapshot<br/>prescribed-transient provenance"]
  STATE --> ORES["optical_profile_at(state)<br/>caller-owned source/optics resolver"]
  VIS --> READY["Readiness assessment"]
  ORES --> READY
  READY -->|"ready"| SIG["Fresh spectral-signature evaluation"]
  READY -->|"blocked"| BLOCK["Visual retained + typed block reasons"]
  ORES --> PATH["Optional atmospheric-path resolver"]
  PATH --> SIG
  STATE --> RAY["ray_transfer_at(state)"]
  STATE --> INST["Explicit geometry, detector,<br/>exposure, background, ADC resolvers"]
  RAY --> CHECK["Exact time / pose / dynamic / ambient<br/>snapshot-lineage checks"]
  STATE --> CHECK
  CHECK --> FPA["Expected FPA electron image<br/>optional deterministic ADC expectation"]
  INST --> FPA

  SIG -. "fresh evaluations; no product interpolation" .-> OUT["Exact-time product samples"]
  VIS -. "compatible schemas; no geometry interpolation" .-> OUT
  FPA -. "compatible measurement space; no pixel interpolation" .-> OUT
```

`products/mission_timeline.py` is a composition seam, not a transient flow
solver. The application supplies the ordered schedule and every model-specific
resolver. Named finite numeric controls in `continuous_state` interpolate
linearly with a fixed key schema across schedule nodes and contribute to the
exact dynamic-state fingerprint. Discrete operating-point IDs and context
Discrete operating-point IDs and context mappings remain held from the lower
node. The schedule does not infer engine depletion, nozzle state, atmosphere,
chemistry, radiative properties, or instrument response from throttle or
altitude. A signature is evaluated afresh at each requested time
and is readiness-gated; the FPA path additionally checks that the ray result's
immutable snapshot has the exact mission time, pose, dynamic-state digest, and
ambient-state digest. Product timelines contain compatible exact-time samples;
they do not interpolate geometry, signature values, or pixels between those
samples.

The exported evaluator boundaries are:

| Public interface | Caller-owned resolvers / inputs | Product contract | Key guardrails |
| --- | --- | --- | --- |
| `MissionVisualizationEvaluator` | `visualization_at(state)`, typed visual request | Canonical sectioned-tube visual product at the prescribed mission state | Fresh model resolution per requested time; playback timeline checks one model lane/frame/schema and never interpolates geometry |
| `MissionSignatureEvaluator` | `visualization_at(state)`, `optical_profile_at(state)`, optional atmospheric-path resolver and sampling | Fresh spectral signature at each exact or interpolated schedule state; compatible `SignatureTimeline` for increasing requested times | No neighboring-result reuse or temporal signature interpolation; source, optics, and atmospheric path remain explicit |
| `MissionProductEvaluator` | A visual evaluator plus optional optical-profile and atmospheric-path resolvers | Visual result plus readiness assessment; signature only when ready | A blocked signature preserves the visual product and typed reasons; no silent lower-fidelity fallback |
| `MissionFpaEvaluator` | Ray-transfer, pixel-geometry, detector, exposure, and optional background/path/digitization resolvers | Source-bound expected-electron image and optional deterministic ADC expectation | Exact snapshot time/pose/context-digest equality; compatible wavelength/measurement space; no pixel interpolation, camera inference, or sampled noise |

## Provider lifecycle

```mermaid
sequenceDiagram
  actor C as Consumer
  participant P as Provider
  participant S as Session
  participant X as Immutable snapshot
  participant E as Capability evaluator
  C->>P: inspect descriptor and capabilities
  C->>P: create_session(definition, configuration)
  P-->>C: session metadata and session
  C->>S: create_snapshot(time, pose, dynamic state, ambient state)
  S-->>C: snapshot metadata and snapshot
  C->>X: evaluate(versioned capability, typed request)
  X->>E: validate capability and request type
  E-->>X: typed product result
  X-->>C: result + claims + applicability + provenance + status
  C->>S: close()
```

The common lifecycle is expressed by the protocols in
`src/exhaust_plume/contracts/lifecycle_v1.py`. Concrete providers may expose
provider-specific definition/configuration types, but the semantic boundary
remains capability negotiation followed by a typed request/result. Legacy
surfaces are adapted at explicit compatibility seams rather than treated as a
second canonical product model.

## Primary wire interfaces

| Capability | Request | Result | Contract invariants |
| --- | --- | --- | --- |
| `plume.visual.sectioned-tube@1` | `VisualSectionedTubeRequest`: output frame, sampling limits/LOD, optional channels | `VisualSectionedTubeResult`: ordered sections, radii, orientation, channels, bounds, summary | Arc length strictly increases; orientations are unit quaternions; channel values align with sections; geometry/display semantics only |
| `plume.signature.spectral-radiant-intensity@1` | `SpectralSignatureRequest`: frame, unit source-to-observer directions, positive increasing wavelength axis, optional operating-point ID, partial-result policy | `SpectralSignatureResult`: direction × wavelength `J_lambda`, mask/status, optional standard uncertainty | Matrix shapes agree; intensities and supplied uncertainty are finite/nonnegative; failed rows are invalid and use neutral placeholders; units are `W sr^-1 m^-1` |
| `plume.optical.spectral-ray-transfer@1` | `SpectralRayTransferRequest`: frame, finite origins, unit directions, finite intervals `0 <= t_min < t_max`, positive increasing wavelength axis | `SpectralRayTransferResult`: ray × wavelength source radiance and background transmittance, mask/status, hit mask, optional optical depth/interval | A valid miss has zero source, unit transmission, zero optical depth; a failed ray is distinct and invalid; radiance units are `W m^-2 sr^-1 m^-1` |

The DTO and schema authorities are `src/exhaust_plume/contracts/` and the
canonical facade is `src/exhaust_plume/api/v1.py`. Capability identity carries
the major version (for example, `@1`); unsupported capabilities and versions
are typed negotiation failures. The registry also contains supporting
spatial-support, axisymmetric-zone-field, local-field, projected-area,
engineering-flux-section, and image-spectral-radiance identities. A registry
entry alone does not mean all providers implement it; inspect that provider's
descriptor and evaluator.

## Important subsystem seams

| Subsystem | Boundary / data passed | Governing relation or acceptance evidence | Maturity boundary |
| --- | --- | --- | --- |
| Gas and nozzle | Explicit gas state → nozzle geometry and exit state | Thermodynamic state identities, area–Mach inversion, choked-flow consistency | Valid only under declared gas/nozzle assumptions |
| Zone and shock cell | Nozzle/ambient state → bounded zone and first-cell geometry | Isentropic and Prandtl–Meyer relations, shock jumps, geometric stop semantics | Engineering approximation; not a resolved field |
| Reduced-order train | First-cell handoff → finite calibrated continuation | Step recurrence, sensitivity, and explicit termination state | Experimental visual envelope |
| Integral models | Flux/state handoff → straight or curved centerline/state sequence | Mass, vector momentum, energy/tracer bookkeeping, entrainment closure | Provider-specific validation remains pending |
| Planar MOC | Characteristic/shock data → field/interface/closure candidates | Characteristic invariants, Rankine–Hugoniot flux, discrete Euler residuals, topology, free-boundary and refinement audits | Research-only until global closure and external validation gates pass |
| Geometry | Support/polygons/rays → intersections and projected areas | Frame, containment, interval, and projected-area invariants | Geometry evidence, not flow or radiation evidence |
| Visual products | Solver-zone geometry through `api/adapters.py` → sectioned-tube DTO → mesh/export/preview | Ordered sections, finite dimensions, valid channels, placeholder rejection, and adapter/renderer tests | Visualization-only mapping; it does not infer flow or radiation |
| Prescribed mission-time composition | `MissionTimeline` / `MissionCursor` → `MissionState` → caller-owned visual, optical, ray, and instrument resolvers → exact-time visual/signature/FPA products | Linear translation and named continuous-control interpolation with a fixed key schema; shortest-path quaternion SLERP; lower-node hold for categorical contexts; strict schedule and range checks; control values included in source-state digest; timeline compatibility tests | Prescribed inputs and callback composition only; no vehicle dynamics, engine-depletion, plume-transient, chemistry, or sensor-noise model is inferred |
| Compatibility and runtime support | Legacy request/lifecycle envelopes and deprecated plume aliases → explicit canonical adapters; packaged logging configuration | Capability/version round trips, explicit result adapters, legacy index/count validation and warnings, packaged logger-load test | Compatibility and diagnostics only; no added model fidelity or physics evidence |
| Spectral/ray products | Table asset, or geometry plus caller-owned optics → signature/ray DTO | Interpolation policy, gray transfer, source/transmission separation, projected-area integration | Tabulated, gray-approximate, or caller-bound spectral engineering by lane |
| Validation and sensor/FPA | Explicit source product + measurement/operator configuration → report or expected sensor output | Named operators, residuals, refinement, provenance, uncertainty and synthetic fixtures | Operator output is not external validation without independent observations |

## Source-tree module inventory (2026-12-28 working tree)

This census counts files in `src/exhaust_plume/` by package directory.
The inventory contains 498 Python files and one
YAML resource (499 files total). Use the role descriptions for navigation
and consult the subsystem table and implementation for behavior.

`tests/test_whitepaper_tex_integrity.py::test_architecture_module_census_matches_current_package_tree`
checks package, model-subpackage, and validation-prefix counts against the
current source paths. This guards census freshness only; it does not imply
file-by-file semantic review or test coverage.

| Package group | Files | Navigation role |
| --- | ---: | --- |
| `api/` | 13 | Canonical facade, adapters, and API compatibility boundary |
| `compat/` | 2 | Explicit legacy compatibility surfaces |
| `contracts/` | 29 | Versioned DTOs, schemas, protocols, and lifecycle contracts |
| `etc/` | 2 | Packaged runtime configuration/resources |
| `geometry/` | 5 | Frames, support geometry, and geometric operations |
| `log/` | 3 | Logging setup and packaged logging integration |
| `models/` | 166 | Gas/nozzle, plume, shock, integral, and MOC model families |
| `products/` | 49 | Product construction, transformations, and workflows |
| `providers/` | 20 | Capability implementations and provider adapters |
| `radiation/` | 6 | Radiation and gray-transfer primitives |
| `util/` | 21 | Shared numerical and domain utilities |
| `validation/` | 181 | Lane-specific diagnostics, replay, comparison, and acceptance evidence |
| Package root | 2 | `__init__.py` and shared constants |

The two largest model/evidence clusters break down as follows. Model counts are
by subpackage; validation counts are by filename prefix, so `other` is simply
the remainder and is not a curated subsystem label.

| Cluster | Structural group | Files |
| --- | --- | ---: |
| `models/` | `moc/` | 114 |
| `models/` | `plume/` | 25 |
| `models/` | `shock_cells/` | 6 |
| `models/` | `nozzle/` | 8 |
| `models/` | `gas/` | 4 |
| `models/` | `shock_train/` | 6 |
| `models/` | `integral/` | 2 |
| `models/` | package `__init__.py` | 1 |
| `validation/` | `moc_*.py` | 160 |
| `validation/` | `fpa_*.py` | 5 |
| `validation/` | `shock_train*.py` | 3 |
| `validation/` | `lane_*.py` | 1 |
| `validation/` | `measurement*.py` | 1 |
| `validation/` | `sensor*.py` | 1 |
| `validation/` | other files, including package initializer | 10 |

The MOC implementation and validation support are intentionally represented
as mathematical/workflow families and named acceptance gates in this map,
not as a claim that all 274 files across `models/moc/` and `validation/moc_*.py`
have received an individual equation-to-code audit. The same distinction
applies to helpers in other large packages: file counts show scale, while the
equation crosswalk, evidence register, tests, and lane status define what has
actually been reviewed and what each result can support. The generated
[`source_index.md`](source_index.md) separately enumerates every package
module, exact mirrored test paths, and static test imports resolved through
explicit package re-exports. These references aid navigation only; they do not
assert that a test exercises a module, and a missing match does not establish
that the module is untested.

## Interface rules that prevent accidental claims

1. Geometry, unresolved spectral intensity, and resolved ray transfer are
   distinct products; one result is not a nullable or overloaded version of
   another.
2. A provider's descriptor and the request's capability identity determine
   support. Product naming or the existence of a class does not widen a
   provider's applicability.
3. Results preserve the request/snapshot relationship, status, applicability,
   claims, provenance, and warnings. Partial results are explicit; invalid
   samples are not silently presented as valid zeros.
4. Model-to-signature adapters require an explicit optical profile. A flow
   temperature, density, visual channel, or shape does not independently
   imply species populations, emissivity, absorption, atmospheric transfer,
   detector response, or noise.
5. Measurement operators are separately declared. FPA expected-electron or
   expected-ADC outputs are deterministic operator results unless an explicit
   noise model is supplied; neither is automatically a measured image.
6. Local tests establish named software properties. External predictive
   claims additionally require independently sourced data, a declared
   measurement operator, applicability, uncertainty, and provenance.

## Source and test anchors

| Boundary | Source anchors | Representative tests |
| --- | --- | --- |
| Lifecycle, DTOs, schemas | `src/exhaust_plume/contracts/`, `src/exhaust_plume/api/v1.py` | `tests/src/contracts/`, `tests/src/api/` |
| Zone-to-visual adapter | `src/exhaust_plume/api/adapters.py` | `tests/src/api/test_existing_zone_adapter.py` |
| Compatibility and logging | `src/exhaust_plume/api/compatibility.py`, `src/exhaust_plume/compat/legacy_plume.py`, `src/exhaust_plume/log/`, `src/exhaust_plume/etc/logging_config.yaml` | `tests/src/api/test_canonical_api.py`, `tests/src/compat/test_legacy_plume.py`, `tests/src/log/test_log.py` |
| Model visualization and visual products | `src/exhaust_plume/products/model_visualization.py`, `src/exhaust_plume/products/visual.py`, `src/exhaust_plume/providers/*visual.py` | `tests/src/products/test_model_visualization.py`, `tests/src/providers/` |
| Prescribed mission-time composition | `src/exhaust_plume/products/mission_timeline.py` | `tests/src/products/test_mission_timeline.py`; scalar and named-control interpolation, key-schema validation, cursor, exact playback, signature re-evaluation, readiness blocking, FPA lineage, and incompatible-timeline cases |
| Model signature and gray transfer | `src/exhaust_plume/products/model_signature.py`, `src/exhaust_plume/providers/gray_ray_transfer.py`, `src/exhaust_plume/radiation/` | `tests/src/products/test_model_signature.py`, `tests/src/providers/test_gray_ray_transfer.py`, `tests/src/radiation/` |
| Table signature | `src/exhaust_plume/products/signature.py`, `src/exhaust_plume/providers/signature_table.py` | `tests/src/products/test_signature_mvp.py`, `tests/src/providers/test_signature_table.py` |
| Validation and measurement | `src/exhaust_plume/validation/` | `tests/src/validation/` |

The companion is a navigational system map. The versioned contract models,
schemas, source implementations, and lane acceptance records remain
authoritative when details change.
