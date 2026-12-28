# ADR: Coupling an all-subsonic downstream plume field to the global shock field

Status: **research formulation draft; physical boundary map unresolved**
Date: 2026-11-11
Scope: planar reflected-domain MOC and constant-gamma coupled-Euler research lane

This record captures the current equations, solver seams, and decision gates
for the all-subsonic downstream case. It is not approval to set a production
claim or to add a conservative-state argument to the existing global MOC API.
The [product-suite roadmap](../product_suite_master_plan_v1.md) tracks the work
package that must close this formulation.

## Current evidence

The observed downstream trace is all-subsonic/sonic, with maximum Mach about
`0.68023`. The global all-supersonic characteristic consumer correctly rejects
it. The separate mixed-characteristic regression inserts synthetic supersonic
samples, so that test does not close the observed trace.

The current code has two distinct operators:

| Operator | Inputs and behavior | Limit |
| --- | --- | --- |
| `solve_reflected_domain_global_physical_closure` in `global_physical_closure.py` | Owns the source-band/shock remesh and accepts an optional characteristic handoff and pressure/geometry targets. | It has no conservative-state or entropy target and cannot consume the downstream packet as a global Euler boundary condition. |
| `solve_reflected_domain_coupled_euler_free_boundary` in `coupled_euler_free_boundary.py` | Solves a constant-gamma downstream research field and can consume aligned conservative-state, state/entropy-equation, and conservative-flux profiles. | It is a local downstream solve. It does not re-solve the global shock/source field. |

The state-feedback and state-equation contracts retain conservative mass,
streamwise and transverse momentum, energy, and an entropy proxy. They
explicitly keep `upstream_equation_consumed=false`,
`global_coupling_verified=false`, and production promotion blocked. The
pressure/geometry projection is therefore evidence of a local response, not a
full-state global coupling.

The conservative state tuple used by the downstream request is
`(rho, rho*u, rho*v, total_energy_density)`. Its thermodynamic pressure is
recovered with the request's constant `gamma`; an entropy proxy is carried
separately. State tuples must retain their exact station and two-dimensional
point frames and their source-closure fingerprint.

## Candidate fan-to-centerline seam measurement (2026-11-12)

The exact-source open fan has a candidate seam with the terminal centerline
sample of the retained global post-shock field. In the 9-sample source case,
the field endpoint is `(6.3423850520, 0) m` and the fan's first axis point is
`(6.3414905752, 0) m`. `compare_centerline_seam`, applied to the paired
endpoints at a `1e-10 m` position tolerance, measures a maximum coordinate
residual of `8.9447674e-4 m`. The compared characteristic signature matches:
Mach, flow angle, and gamma residuals are zero; total pressure differs by only
`1.16e-10 Pa` from floating-point arithmetic. The strict seam therefore fails
on position alone. The MOC handoff itself does not carry total temperature or
the conservative tuple. As a conditional diagnostic, reconstructing both
endpoint states with the closure request's `1500 K` total temperature and the
downstream solver's `287.05 J kg⁻¹ K⁻¹` gas constant gives
`(rho, rho*u, rho*v, E) = (0.78598821, 719.84441, 0, 940248.16344)` in SI
units on both sides; the relative component and `p/rho^gamma` entropy-proxy
differences are below `1.8e-16`. This follows from shared thermodynamic inputs
and matching Mach/angle/gamma/total-pressure data. It is not independent Euler
energy or entropy evidence, because those quantities are reconstructed rather
than retained and solved at the seam.

The measured position gap decreases as the source field is refined, while the
fan's own ray count does not change its first axis point:

| Source samples | Fan rays | Fan first-axis x minus field endpoint x |
| ---: | ---: | ---: |
| 9 | 8, 16, 32 | `-8.9447674e-4 m` |
| 17 | 8, 16, 32 | `-4.9988333e-4 m` |
| 33 | 8, 16, 32 | `-2.6361442e-4 m` |
| 65 | 8 | `-1.3528978e-4 m` |

This supports a source-field geometry/refinement effect, not a fan ray-count
error. Across each doubling of source samples, the observed gap convergence
orders are approximately `0.839`, `0.923`, and `0.962`, approaching first
order. The 65-sample gap is still about 1.35 million times the `1e-10 m`
position gate. At the fan's axis coordinate, the retained field's state
residuals at 9/17/33/65 samples are
`1.67147e-4/9.35010e-5/4.93335e-5/2.53254e-5`; relative total-pressure
residuals are
`1.15320e-9/2.91799e-10/5.09178e-11/7.48705e-12`. The strengthened
four-resolution regression asserts strict decrease in all three residual
families and passes in 127.55 s; Ruff passes. These sampled trends do not
close the interface; the N=65 position mismatch remains orders of magnitude
above tolerance. Do not shift either endpoint or accept the current gap. The unrelated
mixed-wave local ambient path at `x≈5.25 m` is a different operator and is not
the fan's centerline seam; its roughly `1.09 m` Euclidean separation from fan
points is not a coupling residual. The next formulation must solve paired
centerline geometry in the global shock/source update and carry the same
thermodynamic state through independently audited conservative mass,
momentum, energy, entropy, interface, and moving-front residuals. Replay the
coupled geometry/state seam across source closures and source/downstream mesh
refinements, including both signed orientations. Global coupling and all
promotion flags remain false.

The `maximum_absolute_state_residual` above is specifically the maximum
absolute difference in characteristic `theta`, Mach, and `gamma`; the
separate pressure metric is total pressure. Neither is a conservative Euler
state comparison. Density, both momentum components, total energy, and entropy
must be carried and independently audited in the coupled residual.

## Governing physical constraints

For a steady, two-dimensional, calorically perfect gas in each smooth region,
let

```text
U   = (rho, rho*u, rho*v, E)
F_x = (rho*u, rho*u*u + p, rho*u*v, u*(E + p))
F_y = (rho*v, rho*u*v, rho*v*v + p, v*(E + p))
E   = rho*(e + (u*u + v*v)/2)
p   = (gamma - 1)*(E - rho*(u*u + v*v)/2)
```

The field equations are `dF_x/dx + dF_y/dy = 0`. In smooth flow, entropy is
transported with the fluid; at a shock it must satisfy the compressive entropy
inequality. A solution that changes entropy or total enthalpy must retain the
full energy equation and the selected equation of state. A potential-flow
substitute cannot silently stand in for this lane.

For a steady shock curve `Gamma` with unit normal `n` directed from upstream
to downstream, the conservative jump is

```text
[F_n] = 0,    F_n = F_x*n_x + F_y*n_y
[rho*s*(u dot n)] >= 0
```

where `[q] = q_downstream - q_upstream`. The shock shape and its downstream
state are coupled unknowns. If a future solver advances physical time and the
shock moves with normal speed `V_n`, the jump becomes
`[F_n - V_n*U] = 0`; the current shape iterations are solver iterations, not
physical shock motion, so they must not use this unsteady term.

For a stationary inviscid contact surface `Sigma` against a prescribed static
ambient, the candidate conditions are pressure equality and zero normal
velocity on the plume side. If the ambient is solved as a flow field, both
sides must instead satisfy normal-velocity and pressure continuity; tangential
velocity and entropy may jump. The repository has an ambient pressure march,
not a full ambient Euler field, so the actual outer-boundary law and any
entrainment or mixing closure still need to be specified.

The symmetry centerline uses zero normal velocity and even symmetry for scalar
and axial fields. A truncated downstream boundary needs a derived outlet or
asymptotic condition compatible with the subsonic operator. It must not be
filled by arbitrary interpolation from the local downstream trace.

### Closest full-Euler jet free-boundary formulation

Pei and Xiang's two-dimensional steady full-Euler subsonic-jet problem is a
closer boundary-condition analogue than a wedge-shock result alone. They
prescribe a supersonic incoming flow and the pressure of a surrounding
quiescent gas, solve for a transonic shock and a contact as two free
boundaries, impose Rankine-Hugoniot plus entropy admissibility on the shock,
and reduce the contact conditions to pressure equality and zero normal
velocity. Their unbounded-domain solution also uses a downstream asymptotic
condition. This supports a distinct research solver for a non-mixing plume
contact; it does not establish the same solution for this plume, whose nozzle
source, geometry, ambient evolution, and low-pressure expansion branch differ.

For this solver lane, take `p = p_ambient` and `u dot n = 0` as the contact
law only while the ambient is explicitly treated as quiescent and inviscidly
separated. Any entrainment or chemistry exchange requires a separate interface
model. The implementation should own the shock and contact free boundaries
with the Euler field, rather than converting an all-subsonic trace into an
MOC characteristic. A finite computational outlet remains an approximation
to the asymptotic condition and must be accepted by truncation and transverse
refinement, not by choosing an arbitrary static-pressure ghost.

## Local finite-volume boundary and unknown audit (2026-11-11)

The current downstream implementation has a countable local discretization,
but that count does not establish a well-posed global plume problem. For
`N_x` axial cells and `N_y` transverse cells, the solver stores four
conservative values per cell and assembles four Euler balance residuals per
cell: `4 N_x N_y` field unknowns and `4 N_x N_y` finite-volume residuals. In
the retained all-subsonic regression (`N_x=8`, `N_y=4`), that is 128 field
unknowns and 128 residual equations on a fixed mesh.

The free-boundary mesh has `N_x + 1` ordinates. The inlet ordinate is fixed by
the control-section height; the remaining `N_x` ordinates are updated by an
outer shape iteration. In the default `PRESSURE_SLOPE_RESEARCH` mode, each
column uses one clipped slope predictor,
`v/u + pressure_shape_relaxation * (p - p_target) / max(p, p_target)`, to
update the next ordinate. `KINEMATIC_STREAMLINE` uses the clipped `v/u`
predictor. These are `N_x` algorithmic update relations, not a simultaneous
global free-boundary residual system. Pressure match and normal-velocity
(tangency) are checked as convergence gates; they do not supply a second
independent boundary geometry variable.

The actual boundary behavior in this local solver is:

| Boundary | Current implementation | Consequence for the all-subsonic case |
| --- | --- | --- |
| Inlet control section | Automatic global-downstream selection now uses `SUBSONIC_CHARACTERISTIC` when every control-section sample is subsonic and `FULL_STATE_RUSANOV` when every sample is supersonic. The characteristic mode uses reference total pressure, total temperature, and direction plus the interior outgoing `u-a` invariant. Explicit overrides remain available; mixed or sonic traces fail closed under automatic selection. | The automatic choice matches the local incoming-characteristic count. It does not define the global interface, contact, or outlet map, and it does not establish global coupling. |
| Centerline | `MATERIAL_WALL` applies zero mass and energy flux and pressure normal momentum, with normal velocity audited. | Supplies the local symmetry boundary. |
| Plume/ambient boundary | The default specified-pressure material-streamline flux has zero mass and energy flux and ambient-pressure normal momentum. Pressure and normal-velocity residuals are checked after each field solve. | Ambient is a prescribed pressure, not a solved ambient Euler field or a mixing/entrainment law. |
| Downstream truncation | `outlet_static_pressure_Pa=None` uses the interior physical Euler flux (zero-gradient/extrapolation). The default explicit-pressure mode builds an entropy-preserving pressure ghost and uses Rusanov flux. An opt-in `CHARACTERISTIC_PRESSURE_RESEARCH` mode sets pressure through the incoming acoustic invariant, preserves entropy and tangential velocity, and extrapolates supersonic outflow. | The retained default supplies no external static-pressure datum at a subsonic outlet. The characteristic option is a local research boundary state, not a nonreflecting or asymptotic condition; neither mode has established a physical outlet value or grid-independent truncation. |
| Shock/source field | The downstream request starts from a generated control section tied to the terminal downstream Mach and entropy handoff; the global source/shock closure is not solved as one simultaneous field with the downstream Euler cells. | The shock and source coupling still lacks a global equation and boundary map. The all-subsonic downstream trace cannot be converted into an incoming MOC characteristic. |

### Characteristic count for the observed steady boundary regimes (2026-11-12)

For the two-dimensional Euler equations, the normal coefficient matrix has
eigenvalues `u_n - c`, `u_n`, `u_n`, and `u_n + c`, where `u_n` is measured
along the outward unit normal and `c` is sound speed. A characteristic with
negative normal speed enters the computational domain. Therefore the
all-subsonic boundary counts are:

| Boundary regime | Incoming characteristic count | Required interpretation here |
| --- | ---: | --- |
| Subsonic inflow (`-c < u_n < 0`) | 3 | Three independent incoming data; at a shock-to-subsonic transition these must come from the coupled upstream field and Rankine-Hugoniot/free-shock solve. Do not impose the full four-component state as arbitrary Dirichlet data. |
| Subsonic outflow (`0 < u_n < c`) | 1 | One physical scalar datum, often static pressure when it is known; the other characteristics are outgoing. The research outlet's pressure target is not established physical data for this plume. |
| Supersonic inflow (`u_n < -c`) | 4 | The complete incoming state may be prescribed by the source only when the physical source boundary is actually supersonic. |
| Supersonic outflow (`u_n > c`) | 0 | No downstream characteristic datum is prescribed; extrapolate the outgoing solution. |

These counts follow the incoming-characteristic rule in the
[NASA report on Euler boundary conditions](https://ntrs.nasa.gov/api/citations/19890016588/downloads/19890016588.pdf?attachment=true).
They describe fixed-boundary characteristic data, not the global equation
count. The plume contact has two interface residuals for a prescribed
quiescent ambient (`p = p_ambient` and `u dot n = 0`) and an unknown contact
shape; the shock has four conservative jump equations plus an entropy
inequality and an unknown shock shape. Centerline symmetry supplies the
normal-velocity condition with even parity for scalar and axial fields. The
downstream unknown shock/contact curves, source interface, and finite outlet
must be counted together in one discrete coupled system. That global
degree-of-freedom and equation count remains unresolved; the local
`4 N_x N_y` cell balance count does not close it.

The focused regression that constructs this all-subsonic case passes and
expects the upstream characteristic handoff to stop with
`MISSING_INCOMING_CHARACTERISTIC`, `incoming_characteristic_count=0`, and
`global_coupling_verified=false`. This confirms the typed stop; it does not
validate the local field as a global closure.

A three-run boundary perturbation on the same `8 × 4` closure used
`564586.95 Pa` (the final control-section static pressure) as both the outer
ambient target and, in two runs, the explicit outlet pressure. All three runs
reported local convergence with maximum normalized Euler residuals between
`4.90e-4` and `4.94e-4`; that local status did not make them global closures.
Adding the explicit pressure outlet changed the local static-pressure field
by up to `2.13%`, Mach by `0.01294`, and velocity by `11.14 m/s`; the boundary
coordinates moved by up to `0.252 mm`. Its maximum free-boundary pressure
mismatch changed from `18.70 kPa` to `7.20 kPa`, and maximum normal velocity
from `18.16 m/s` to `9.04 m/s`. With the outlet held fixed, changing from the
full-state inlet ghost to the characteristic inlet changed static pressure by
up to `0.519%`, Mach by `0.01134`, velocity by `8.11 m/s`, and boundary
coordinates by up to `0.0129 mm`. These are coarse numerical sensitivities,
not physical tolerances or validation evidence; this comparison did not use
transverse-grid refinement or measured boundary data. The regression is
`test_all_subsonic_local_field_records_outlet_and_inlet_boundary_sensitivity`
in `../../tests/src/models/moc/test_reflected_domain.py`.

A follow-up used the explicit outlet pressure equal to the same ambient target
and extended the domain from `0.10` to `0.20` to `0.40 m`, increasing `N_x`
from 4 to 8 to 16 to hold `dx=0.025 m` fixed; `N_y=4` throughout. The first
`0.10 m` is therefore a directly aligned upstream comparison. All three
fields reported local convergence. From `0.10` to `0.20 m`, the common-region
maximum relative static-pressure and density changes were `3.37%` and
`2.32%`, maximum Mach change was `0.00877`, and the shared free-boundary
ordinates moved by up to `0.879 mm`. From `0.20` to `0.40 m`, those changes
fell to `0.357%`, `0.255%`, `0.00249`, and `0.0149 mm`, respectively. The
maximum free-boundary pressure mismatch across the full domain was
nonmonotonic (`20.62`, `7.20`, and `14.66 kPa`), so the nearfield trend does
not establish global boundary convergence. This is a useful coarse truncation
diagnostic, not a physical selection of the `0.20 m` outlet: transverse
refinement, more source closures, and provider-bound boundary observations are
still absent. The regression is
`test_all_subsonic_pressure_outlet_nearfield_changes_with_truncation_length`
in the same test module.

The follow-up refinement matrix covers two distinct source-closure
fingerprints (compression-envelope skews `(-0.75, 0.0)` and `(-0.5, 0.5)`),
the same three lengths, and `N_y=4` and `N_y=8` at fixed `dx=0.025 m`. All
12 local solves converged and kept the production claim false. The two source
variants produced nearly identical headline downstream diagnostics, so they
do not yet demonstrate broad physical case coverage. More significantly,
transverse refinement moved the free boundary by `1.06`–`1.24 mm` across the
three lengths. At `N_y=8`, extending the domain from `0.20` to `0.40 m` moved
the shared upstream free boundary by `1.425 mm`; at `N_y=4` that same change
was only `0.0149 mm`. The maximum free-boundary pressure mismatch for
`N_y=8` was `17.29`, `20.83`, and `24.85 kPa` at lengths `0.10`, `0.20`, and
`0.40 m`, respectively. Thus the favorable `N_y=4` truncation trend does not
survive transverse refinement, and local residual convergence masks a
substantial shape response. The new
`test_all_subsonic_control_pressure_outlet_truncation_is_not_transversely_stable`
locks this negative result while retaining research-only claim flags.

## Source-ambient correction (2026-11-11)

The outlet sensitivity and truncation ladders above prescribed
`564586.95 Pa`, the retained control-section terminal static pressure, as the
outer-boundary target and (in the outlet runs) the outlet pressure. The actual
ambient pressure attached to this source closure is `212165.997 Pa`, a factor
of `2.661` lower. Therefore those ladders measure local numerical sensitivity
to a control-section pressure target; they do not establish the physical
outlet/contact condition for this source case.

At the actual source ambient, the global transonic pressure budget gives an
upstream pressure floor of `239505.58 Pa` and a normal-shock reference pressure
of `509594.38 Pa`. The target is below the compression floor, so
`test_global_transonic_closure_stops_before_infeasible_compression_target`
expects the typed expansion-required stop and
`downstream_field_attempted=false`. The expansion attempt verifies the exact
source, local entropy band, mixed-wave path, and local interface, but the
continuation closure and centerline boundary gate remain open. At 32
subdivisions, the continuation remesh stops at an edge with geometric residuals
up to `1.7115e-5 m` and compatibility residuals up to `5.7403e-6`, above its
`1e-6` combined tolerance. At subdivisions 1 and 2 the local remesh gates pass,
but the compression-only reflected-boundary solver rejects sample 0 because
there is no positive compression turn. Subdivision 4 exceeds the cell Euler
residual tolerance (`1.749e-2` versus `1e-2`). These outcomes do not justify
changing the remesh or Euler tolerances.

The shock/ambient strip's terminal `C+` trace also fails, but it is not
reversed: its minimum forward margin is positive (`7.81e-5 m`). Its geometry
residual is `4.37e-9 m`, above the strict `1e-10 m` tolerance. The validator
previously reported this together with a reversed-forward failure; it now
reports the geometric residual separately. Do not reuse the higher
control-section pressure to make a downstream field converge.

## Characteristic pressure outlet comparison (2026-11-12)

Added an opt-in `CHARACTERISTIC_PRESSURE_RESEARCH` boundary mode for the
constant-gamma downstream research solver. On a subsonic outward face, it
uses the requested static pressure as the incoming acoustic datum while
retaining the outgoing isentropic invariant
`u_n + 2a/(gamma - 1)` for a positive outward normal, the interior entropy
proxy `p/rho^gamma`, and tangential velocity. Supersonic outflow uses the
physical extrapolated Euler flux. Reverse flow and a requested pressure that
would produce a non-subsonic outflow fail with a typed outlet-characteristic
status. The existing pressure
ghost/Rusanov mode remains the default.

The independent coupled-Euler auditor now reconstructs the characteristic
outlet state from the retained request and field without calling the solver's
boundary helper. A bounded `4 × 3` field trial at `0.10 m` passes local
field and independent conservative/entropy audit gates. A matched two-length
comparison holds `dx=0.025 m` and transverse cells at `N_y=3`, using lengths
`0.10 m`/`N_x=4` and `0.20 m`/`N_x=8`, for one source-closure fingerprint.
Both outlet modes pass local audits and retain production/global-closure
flags as false. Their common nearfield relative pressure changes are:

| Outlet mode | Pressure target | Nearfield pressure change | Mach change | Shared boundary displacement |
| --- | ---: | ---: | ---: | ---: |
| Pressure ghost/Rusanov | `564586.948 Pa` | `1.796%` | `0.005761` | `0.724 mm` |
| Characteristic pressure research | `564586.948 Pa` | `2.148%` | `0.005732` | `0.737 mm` |

**Correction (2026-11-12):** the characteristic-mode row above used the
incorrect minus-sign invariant and its nearfield, Mach, and displacement
values are superseded. With the positive-outward `u_n + 2a/(gamma - 1)`
invariant and an independently corrected auditor, both modes pass the local
audit at both lengths. Their maximum Euler residuals are `4.4810e-4` /
`4.9874e-4` for pressure-ghost/Rusanov and `4.9171e-4` / `4.8330e-4` for
the characteristic mode. This remains a one-source local comparison.

The target in this comparison is the control-section terminal pressure, not
the source ambient (`212165.997 Pa`). The characteristic option did not
improve this coarse truncation response and is not selected as the preferred
outlet map. This local invariant construction is not evidence of acoustic
nonreflection; NASA's [FUN3D inflow/outflow boundary report](https://ntrs.nasa.gov/api/citations/20110022658/downloads/20110022658.pdf)
describes a pressure back-boundary with velocity and temperature extrapolated,
while [NASA TM 106645](https://ntrs.nasa.gov/api/citations/19950011734/downloads/19950011734.pdf)
emphasizes subsonic-outflow sensitivity and evaluates dedicated wave-based
conditions for a different aeroacoustic problem.

At the physical source ambient, the existing compression pressure-budget gate
still stops before a downstream solve and requests an expansion-capable path.
The characteristic outlet is therefore only a controlled numerical
comparison. It does not close the global shock/source field, select the
physical finite-domain boundary, or authorize promotion.

The next physics seam is a source-bound mixed shock/expansion interface and
centerline closure that can accept the observed expansion branch and retain
conservative Euler, entropy, ambient, and geometry audits. After that field is
independently accepted, derive and validate an outlet/asymptotic condition for
the same case. Then rerun outlet length and transverse refinement with
physically justified boundary values. Until then, all outlet results remain
local diagnostics and all global, production, and FPA admission flags stay
false.

## Integrated conservation compatibility (2026-11-12)

The local finite-volume residual already sums oriented face fluxes around each
cell. For a source-free steady Euler domain, summing the four conservative
residual components over every cell cancels each shared interior face, leaving
the signed integral of the numerical flux over the external boundary:

```text
R_global = sum_over_external_faces(Fhat_n * face_length) = 0
```

For the current planar, per-unit-span downstream mesh, split that sum into the
inlet, finite outlet, plume/ambient surface, and centerline contributions.
With a non-entraining material contact and a symmetric centerline, their mass
and energy fluxes are zero, so signed inlet and outlet mass flow must balance.
The shock is internal to a single-domain solve and cancels from this integral;
in a domain-decomposed MOC/Euler solve, its two signed interface fluxes must
cancel through an independently checked Rankine-Hugoniot exchange. If a future
model adds entrainment or a distributed relaxation/source term, its integrated
contribution must be reported separately instead of being hidden in the
boundary balance.

This is a compatibility audit, not an outlet boundary condition. It can show
whether the selected inlet, outlet, and interface operators conserve the
declared domain, but it cannot determine the subsonic outlet pressure or make
an arbitrary pressure ghost physical. The operator verification packet should
retain signed mass, both momentum, and energy contributions per boundary,
any explicit source integral, exact face frames, and the summed cell residual;
an independent replay should verify that the internal-face cancellation and
boundary sum agree. Use a fully specified local case to verify this audit,
then retain its diagnostic-only label. The actual-source-ambient case must
continue to stop at the expansion-required gate until a compatible
shock/expansion field exists.

**Count result:** the local fixed-mesh finite-volume system has matching field
unknown and residual counts, and its mesh updater has one ordinate update per
free node after the pinned inlet. The physical boundary count for the global
source/shock/free-boundary problem remains unresolved. In particular, the
actual all-subsonic case still needs a justified outlet condition, a physical
ambient/contact closure, and an interface equation that couples conservative
state and entropy to the global moving shock. Do not infer global well-posedness
from the local square count or change the production/global-coupling flags.

## Boundary map and unknowns that remain to be derived

The all-subsonic trace cannot be treated as four freely prescribable Dirichlet
fields merely because each sample has four conservative components. The
subsonic portion of steady full Euler is elliptic coupled to transport
relations; its admissible boundary data depend on the chosen domain, equation
of state, shock/interface conditions, and outlet closure. A pointwise
characteristic count from a hyperbolic march does not by itself define the
boundary conditions for this elliptic/free-boundary problem.

Before selecting an operator, specify the following for the actual reflected
plume geometry:

| Boundary or interface | Known physical input | Required derivation or unknown |
| --- | --- | --- |
| Supersonic source inflow | Solver-owned source-band states and equation of state. | Exact frame, interpolation operator, and source closure supplied to the downstream field. |
| Transonic shock `Gamma` | Upstream state evaluated from the source field. | Shock curve, downstream field, conservative jump, entropy admissibility, and their coupled residual. |
| Plume/ambient surface `Sigma` | Ambient pressure march in the current lane. | Free-surface geometry and the consistent kinematic/dynamic conditions; the effect of ambient motion or mixing is not supplied by pressure alone. |
| Centerline | Reflection symmetry. | Discrete symmetry condition and its conservative residual. |
| Downstream truncation | No globally accepted outlet data in the current contract. | Outlet/asymptotic condition and evidence that moving the truncation does not alter the accepted region. |
| Observed all-subsonic station | Audited local state/entropy packet and exact source lineage. | Whether it participates through a coupled interface solve, a derived Dirichlet-to-Neumann map, or an independent comparison residual. |

Do not claim the boundary count is closed until the full unknown set and every
independent boundary/interface equation have been enumerated for a concrete
domain and the resulting discrete operator has no free or over-prescribed
modes.

## Equation-level map from the quiescent-ambient jet formulation

Pei and Xiang formulate a two-dimensional steady full-Euler jet with a
prescribed supersonic incoming field, a prescribed quiescent-ambient pressure,
an unknown subsonic region, a shock curve, and a contact curve. Their problem
statement supplies an equation template for this lane:

| Region or interface | Unknowns in the template | Equality equations / selection condition |
| --- | --- | --- |
| Smooth subsonic region `Omega+` | Four conservative fields `(rho, rho*u, rho*v, E)` | Four steady Euler balance equations. Entropy and Bernoulli data are carried by the flow, not prescribed independently at every point. |
| Shock `Gamma_shock` | One curve function | Four Rankine-Hugoniot flux jumps; compressive entropy admissibility selects the physical branch. |
| Contact `Gamma_contact` | One curve function | `p = p_ambient` and `u dot n = 0`; the ambient is prescribed quiescent gas, not another solved Euler field. |
| Upstream region | Prescribed supersonic field | Exact source field and its frame/closure lineage; it is input data for this decomposition. |
| Far field | No finite outlet in the theorem's domain | Decay toward the background state. The paper reports pressure and flow angle tending to their background values; this is an asymptotic condition. |

This is a structural equation-group count, not a proof that a discretized
plume problem is well posed: it pairs four field unknowns with four PDEs and
two free-boundary functions with six interface equalities, plus entropy
selection and the stated far-field behavior. Endpoint attachment, corner
compatibility, and operator rank still depend on the actual domain. The
published problem is a perturbation of a convex-wedge jet, not a nozzle plume;
it does not close this repository's source-to-shock map, low-pressure
expansion branch, evolving atmosphere, or finite-outlet truncation. See
[Pei and Xiang (2022)](https://doi.org/10.1137/21M1405320) for the stated
problem and its asymptotic results.

### Finite-domain truncation candidate

The jet result has no finite axial outlet and therefore does not justify the
current solver's optional pressure ghost. Its far-field behavior suggests a
separate, explicitly research-only truncation experiment: on a terminal plane
`x = L`, test `p = p_ambient` together with zero flow angle
`v/u = 0` where `u > 0`. These are candidate approximations to the asymptotic
pressure and direction, not accepted boundary data and not four-component
Dirichlet states. Derive how they enter the elliptic/transport or finite-volume
operator before wiring them into a provider.

The experiment must vary `L`, transverse extent, and mesh resolution while
holding the upstream closure and ambient pressure fixed. Independently replay
the full cell residual, signed boundary fluxes, entropy transport, shock jump,
contact pressure/tangency, outlet pressure/angle residuals, and shock/contact
geometry. Reject the candidate if the common near field does not converge or
if either terminal residual worsens under refinement. Keep the existing
actual-source-ambient expansion-required stop unchanged: this truncation
proposal does not make a compression-only continuation valid for that case.

For a right-facing terminal plane with outward normal velocity `u_n`, the
two-dimensional Euler characteristic speeds are `u_n-a`, `u_n` (twice), and
`u_n+a`. When `0 < u_n < a`, only the acoustic characteristic `u_n-a` enters
the computational domain. The research characteristic-pressure outlet uses
one scalar pressure datum for that incoming mode and preserves the outgoing
acoustic invariant, entropy, and tangential velocity. Flow angle is therefore
an asymptotic residual to measure across the terminal cell centers, not a
second pointwise outlet condition to impose alongside pressure. Applying both
conditions needs a separately derived global elliptic/free-boundary count;
the local characteristic count alone does not prove that the plume problem is
well posed or closed.

The new outlet-residual diagnostic independently reconstructs terminal
cell-center pressure and flow angle from the conservative field. It records
the explicit pressure target when present, normal Mach, exact source-closure
and field fingerprints, and the limitation that it does not reconstruct the
outlet face. These are research truncation measurements only and do not
change local convergence, global-coupling, shock-cell, or production gates.

On the retained `0.10 m`, `4 × 3` characteristic-pressure case, the terminal
cell-center pressures were `565145.734`, `561000.615`, and `539537.337 Pa`
against the requested `564586.948 Pa` outlet pressure. The maximum absolute
relative pressure residual was `4.4368%`; the maximum absolute flow angle was
`0.0489273 rad`; and the terminal normal Mach values ranged from `0.66824` to
`0.67939`. The solver and its independent local audit converged, while global
coupling and production claims remained false. This case used the terminal
control-section pressure, not the `212165.997 Pa` source ambient, and reports
cell-center values rather than outlet-face residuals. It therefore exposes a
nonzero finite-truncation response without validating the candidate boundary
map.

The extended length/transverse study ran two distinct source-closure
fingerprints over `L = 0.10, 0.20, 0.40 m`, with `N_x = 4, 8, 16` to hold
`dx = 0.025 m`, and `N_y = 4, 8`: 12 local solves total. Every field passed
the independent conservative audit, all 12 field fingerprints were distinct,
and all terminal columns remained subsonic outward. The maximum relative
terminal cell-center pressure residuals ranged from `1.067%` to `3.689%`; the
per-case maximum absolute flow angles ranged from `0.0107552` to `0.0440286
rad`; and terminal normal Mach ranged from `0.64357` to `0.67430`. The two
source envelopes gave nearly identical residuals, so this is not broad case
coverage. Pressure and angle residuals vary nonmonotonically with length and
transverse resolution, while the free boundary still moves `1.06`–`1.24 mm`
under transverse refinement. At `N_y=8`, extending `L` from `0.20` to `0.40 m`
moves the shared upstream boundary `1.425 mm`. The diagnostic test is
`test_all_subsonic_control_pressure_outlet_truncation_is_not_transversely_stable`.
These results reject the present finite-truncation candidate as a stable
near-field approximation. Both source-bound targets remain the approximately
`564.587 kPa` terminal control-section pressure, not the `212.166 kPa` source
ambient. A new source-ambient global boundary map and its own length/grid
refinement are still required.

## Current finite outlet replay (2026-12-27)

The shape movements above describe the earlier calculation. After
the inlet flux and shock corrections, 400 inner iterations are too
few for the longest domain. With the budget at 1,600, all 12 fields
pass the local conservation audit at the first shape check. The
finest 0.40 m cases take 1,169 inner iterations. All shared outer
coordinates coincide within 10⁻¹² m. The shape residuals are still
positive, between 0.188 and 0.533 mm under a 1 mm tolerance.

For the first four axial stations, the maximum relative static pressure
change from extending the domain from 0.20 m to 0.40 m is 0.295% on four
transverse cells and 0.577% on eight. The corresponding maximum Mach
changes are 0.00156 and 0.00244. Between meshes at the same length, the
largest local changes are about 0.21% in pressure and 0.0079 in Mach
after pairing adjacent transverse samples. These are comparisons of
states at common indices. Global fluxes have a separate audit.

This dependence on the outlet and mesh persists even with coincident
walls. The fields still prescribe the terminal section pressure and
remain ineligible to set a downstream plume length.

## Architecture decision gate

Two viable solver architectures remain open:

1. **Solver-owned mixed-type full-Euler domain.** A new, fidelity-isolated
   solver owns the supersonic source region, shock, subsonic downstream field,
   and plume/ambient surface. The MOC source field can provide an initial
   state or an explicitly derived inflow condition. The local coupled-Euler
   result is a comparison target, not a hard-coded four-component boundary.
2. **Domain-decomposed MOC/Euler solve.** Retain the MOC supersonic region and
   the subsonic Euler region as separate solver components, but derive and
   audit a conservative interface operator that transfers the needed state
   and flux data while satisfying the shock and free-surface equations. The
   existing pressure/geometry projection is not that operator.

The solver-owned full-Euler option is the leading prototype for a separately
named research fidelity because the closest full-Euler jet formulation solves
both shock and contact boundaries with their flow field. It remains a
prototype direction, not a selection for the existing canonical solver: first
derive how the retained nozzle/source state and expansion-required pressure
budget fit that boundary-value problem, and define a finite-domain closure
that converges to its downstream asymptotic behavior. Compare it against the
domain-decomposed option on a fully specified small case before committing to
either architecture.

Choose only after deriving the boundary data and residual count against the
actual geometry. In either architecture, keep the fast basic shock-cell
solver, reduced-order shock train, integral models, and reflected-domain
research solver behind their separate fidelity contracts. Do not retrain or
silently enlarge a lower-fidelity lane to absorb this work.

## Required discrete residual and admission evidence

The implementation must retain a component-wise residual vector with, at
minimum:

- cellwise mass, both momentum components, and total-energy balance;
- smooth-flow entropy transport or an EOS-consistent entropy-tracer residual;
- shock mass, momentum, and energy jump residuals plus entropy admissibility;
- plume/ambient pressure and kinematic residuals;
- centerline symmetry residuals;
- outlet/asymptotic residuals and truncation sensitivity;
- exact source and target closure fingerprints, coordinate frames, and
  state/flux consumption flags.

The exact component list and scales must be fixed before fitting an update.
Do not reduce cellwise evidence to only channel maxima when selecting a
correction: retain the active cells and raw component arrays so opposite
orientation controls can reveal sign or location loss. A proposal is admitted
only after an independent replay of the resulting global field, strict
component-wise non-worsening with descent, positivity, conservation, entropy,
and the moving-front response.

The first implementation packet should begin with a small closed case whose
boundary conditions are completely specified. It must reproduce the same
case under grid refinement and opposite perturbation orientations before it
is run across multiple source closures and plume cases. These checks establish
solver behavior; they do not replace provider-bound physical validation or
the missing Version 8/alignment data.

## Evidence and references

- Current API boundary: `src/exhaust_plume/models/moc/global_physical_closure.py`
  and `src/exhaust_plume/models/moc/coupled_euler_free_boundary.py`.
- Current local boundary implementation: `../../src/exhaust_plume/models/moc/coupled_euler_free_boundary.py`;
  all-subsonic stop regression: `../../tests/src/models/moc/test_reflected_domain.py`.
- State/entropy handoff: `src/exhaust_plume/validation/moc_global_mixed_regime_state_equation_contract.py`
  and `src/exhaust_plume/validation/moc_global_mixed_regime_state_feedback.py`.
- Chen, Chen, and Feldman, [“Transonic flows with shocks past curved wedges
  for the full Euler equations”](https://doi.org/10.3934/dcds.2016.36.4179).
  Their analysis derives a subsonic elliptic/free-boundary formulation for a
  specific curved-wedge problem and updates shock entropy; that result
  motivates the formulation constraints here but does not establish the
  boundary map for a free plume.
- Pei and Xiang, [“Global Subsonic Jet with Strong Transonic Shock over a
  Convex Cornered Wedge for the Two-Dimensional Steady Full Euler
  Equations”](https://doi.org/10.1137/21M1405320). This is a closer analogue
  for the shock/contact free-boundary conditions and prescribed quiescent-gas
  pressure. Its wedge geometry and perturbative existence result do not
  validate this nozzle plume or its finite-outlet numerical closure.
- Johnson, [NASA Technical Paper 1866](https://ntrs.nasa.gov/citations/19810022587),
  describes conservative type-dependent schemes for steady Euler and
  transonic small-disturbance computations, and discusses extension to full
  steady Euler. It is a numerical-method reference, not a plume validation
  source or a ready-made boundary condition for this model.

## Current disposition

The local implementation's equation and boundary counts are now recorded,
but the global boundary/interface map is still open. The exact-source
mixed-wave interface now feeds a terminal-reflection patch that produces a
locally centerline-closed field with an independent conservative Euler audit.
The source-ambient closure report carries that research result, while the
compression pressure-budget gate still stops before the canonical coupled
downstream field. This resolves the local mixed shock/expansion and centerline
slice; it does not provide a source/shock-to-all-subsonic global feedback map,
the physical outlet/contact law, or independent cross-case/global replay.

The signed integrated boundary-flux compatibility packet is now implemented
and independently replayed for source-free and entropy-source cases. The
characteristic outlet and its independent replay now use the outgoing
`u_n + 2a/(gamma - 1)` invariant for a positive outward normal; both outlet
modes pass local audit at two lengths for one source closure. The earlier
characteristic nearfield comparison used the wrong invariant and is
superseded. No physical outlet pressure or grid-independent truncation has
been established. The next engineering step is to derive the source-bound expansion-capable
boundary/interface map for the retained geometry before adding another
iteration loop. Enumerate the independent global shock and downstream-field
unknowns and equations, derive the state/entropy exchange at their interface,
and specify the ambient/contact and outlet/asymptotic laws. Any new global
candidate must consume the exact source-bound field, satisfy conservative
Euler and entropy conditions, and pass an independent moving-front replay.
After that field is accepted, derive a physically justified
outlet/asymptotic condition and validate its truncation and
transverse-refinement behavior. Until the full map is closed and independently
replayed, keep
`global_coupling_verified=false`, canonical free-boundary verification false,
production claims false, and FPA source eligibility closed for this lane.

### Nozzle geometry and source-profile audit (2026-11-14)

The active `NozzleGeometry` contract stores a throat area, exit area, circular
equivalent-section identifiers, and profile labels. It has no axial wall
contour, exit-lip tangent, or wall-pressure trace. Its derivation solves the
one-dimensional isentropic area/Mach relation, requires zero exit flow angle,
returns a uniform `NozzleExitState`, and checks the choked-throat mass-flow
invariant. This verifies internal quasi-1D consistency; it does not resolve an
actual nozzle wall or a transverse exit state.

`build_moc_euler_uniform_nozzle_exit_profile` repeats that uniform state over
all annular source faces. The separate exact MOC expansion-fan cross-section
handoff is planar and feeds a local downstream request; it is not an
axisymmetric wall-resolved nozzle solution. The body-fitted axisymmetric
Euler root therefore starts from a fixed, uniform source profile and cannot
close the nozzle contour, lip expansion, shock, and plume contact as one
source-owned field. This is a physical input gap, not a missing interpolation
or solver-iteration option.

A useful geometry analogue is Nie, Wang, and Gai's 2024 divergent-nozzle
subsonic-jet free-boundary study. Its model fixes nozzle angle and inlet
location, uses surrounding pressure and incoming mass flux, and solves for a
subsonic jet/free boundary with nozzle length free; it reports a critical
geometry compatibility limit and downstream asymptotics. The study uses a
quasilinear elliptic model for a subsonic jet. It does not provide the
repository's full-Euler transonic shock, nozzle gas solution, reacting
chemistry, or a finite-volume source profile. Use it to motivate explicit
nozzle geometry/compatibility inputs only, not as validation or as a
drop-in solver: [SIAM Journal on Mathematical Analysis, DOI
10.1137/23M162301X](https://epubs.siam.org/doi/10.1137/23M162301X).

The next physical packet must specify a separate resolved nozzle contour and
solver-owned exit-profile contract, including face coordinates/weights, EOS
or mixture, conservative states, entropy, and integrated mass, momentum, and
energy fluxes. Independently replay that profile against the nozzle solution
before coupling it through an expansion-capable full-Euler shock/contact
solve. Keep the current uniform quasi-1D and one-way fan inputs in their
existing research claim classes; neither closes global source feedback.

### Existing operator wiring audit (2026-11-12)

The current code already has the main local operators, but no accepted global
feedback path connects them:

| Operator | Current scope | Missing link |
| --- | --- | --- |
| `run_reflected_domain_global_transonic_closure` | Rebuilds and audits the compression interface; when its pressure budget is unreachable, retains a separate local source fan and returns before attempting the canonical downstream field. | The expansion fan is not solved together with the retained global shock/source field or contact. |
| `solve_reflected_domain_global_two_sided_moving_interface` | Consumes the exact locally verified shock boundary, constructs the ambient companion field, and runs a two-sided Euler moving-interface or conservative-residual solve. | Its result deliberately reports `physical_closure_verified=false`; it does not re-solve the MOC source/shock field from the downstream response. |
| Global mixed-regime full-vector response/update modules under `validation/` | Build residual proposals, audit exact consumption, and attempt fresh physical re-solves while keeping claim flags false. | The measured full-vector response has failed component-wise admission; these research probes are not the canonical model-layer outer solve. |

The implementation target is therefore a new solver-owned outer coupling path
that composes the existing source/shock and two-sided field operators, carries
the expansion geometry and full conservative state/entropy through a common
interface frame, and returns a freshly solved pair. It must not infer closure
from a consumed proposal or from the local two-sided result. Admission still
requires independent full-vector replay, both signed orientations, multiple
source and mesh refinements, and the physical contact/outlet conditions.

## Characteristic remesh midpoint conditioning correction (2026-11-12)

The exact-source 32-subdivision remesh no longer stops at its edge solve. Its
optimizer now works in a normalized local chord frame. When the source
pressure gradient is exactly zero, the two compatibility equations share a
constant characteristic invariant and are dependent; the remesh fixes the
split at half chord projection to choose a stable point from that solution
family, then checks both segment compatibility residuals independently. The
nonzero-gradient path retains the full four-equation solve. No geometry,
compatibility, pressure-lineage, or cell-Euler tolerance was relaxed.

On the retained source closure, subdivisions `1, 2, 4, 8, 16, 32` produce
maximum cell-Euler residuals `1.0695e-3`, `6.4372e-3`, `8.5058e-3`,
`8.9467e-3`, `9.4297e-3`, and `9.5481e-3`, respectively, against the
declared `1e-2` limit. At 32 subdivisions the local remesh contains 7,168
cells and passes an independent geometry, compatibility, topology, pressure,
and cell-Euler audit; all 32 segment lengths on each characteristic edge
agree to about `1.3e-11` relative spread. The residual grows as the mesh is
refined and approaches its limit, so this is a local gate improvement, not
evidence of Euler residual convergence or a globally accepted field.

The next local reflected/free-boundary solve now fails explicitly in the
ambient attachment marcher at sample 1 because that state does not require a
positive compression turn. The expansion-required source still stops before
canonical downstream-field admission. A separate expansion-capable
attachment/contact boundary map, the strict terminal-trace geometry gate,
global moving-front closure, and cross-case/outlet refinement remain open.
Keep all global, canonical, production, shock-cell promotion, and FPA source
eligibility flags false.

## Expansion-state law versus expansion geometry (2026-11-12)

The signed `MocMixedWavePathResult` can derive an isentropic pressure-lowering
state using the source total pressure and the `C-` invariant
`theta + nu = constant`. That is a local state law. The continued-band
free-boundary operator separately constructs a downstream angle profile and
passes it to `solve_marched_attached_shock_with_ambient_centerline_physical_field`,
which only fits attached compression shocks. A negative signed turn therefore
cannot supply the missing fan/frontier geometry or close the contact boundary.

The failure is now represented as `EXPANSION_REQUIRED` by the attached-shock
marcher and propagated through the remesh free-boundary and continuation
closure reports. It identifies the unsupported wave geometry at its sample;
it does not claim an expansion fan was solved. The source-ambient regression
still fails closed at sample 1, with local remesh and independent remesh audit
passing while global closure, chain promotion, and production claims remain
false.

### Source-point fan from the audited interface profile (2026-11-12)

The pressure-floor branch now retains a point-source Prandtl--Meyer fan built
from the exact outermost supersonic sample of the independently audited
upstream interface profile. In the retained case, the source is
`(6.27451509, 0.06929849) m`, with static pressure `239505.5815 Pa`, total
pressure `764819.1793 Pa`, Mach `1.4024615`, and ambient target
`212165.9975 Pa`. The profile's last sample reproduces the minimum upstream
pressure, so the fan source and the hard-stop pressure floor share the same
sample and lineage.

The local fan contains nine source states and eight triangular sectors. Its
terminal isentropic pressure matches ambient, its expansion-family
`theta - nu` invariant is retained along the fan, and its `C-` compatibility
invariant is retained from each source state to the centerline. The local
pressure, source, geometry, and compatibility gates pass. The nozzle-lip
solver now delegates to this point-source primitive, keeping its existing
behavior while allowing exact source coordinates from an audited profile.

This is a local open fan. It does not intersect the full retained source
field, determine the plume/contact boundary, close terminal characteristics,
or form a globally conservative downstream field. The next solver step is
to couple the expansion sheet to the source field and ambient/contact
boundary, including terminal compatibility in the free-boundary residual.
The global Euler/free-boundary closure, cross-case refinement, physical
shock-cell acceptance, and provider validation remain open. Keep canonical,
production, promotion, and FPA eligibility flags false.

The focused regression passes (`1 passed`, 113.45 s) for source-profile
resolutions 9, 17, 33, and 65:

```sh
pytest -q tests/src/models/moc/test_reflected_domain.py \
  -k source_expansion_fan_axis_seam_refines_with_source_field_resolution
```

It requires the fan-axis/field-endpoint gap and the common-coordinate state,
total-pressure, dimensioned conservative-state, and entropy residuals to
decrease with refinement. It also verifies that the finest geometry gap is
still above tolerance and that the dimensionalized comparison is not an
independent conservative-state audit. This is convergence-trend evidence for
the open seam, not a coupled boundary or globally accepted field.

A fresh 9-sample source-ambient run also returns a converged local
mixed-regime band: the fan pressure gate, entropy-characteristic band,
mixed-wave interface, and terminal-patch physical field with its independent
audit all pass. The top-level result still reports
`global-transonic-closure-compression-target-unreachable` and
`downstream_field_attempted=false`. The code path confirms why: the fan is
retained on the expansion-attempt result, while the mixed-wave interface is
called with only the entropy-characteristic field and ambient pressure. The
locally audited terminal patch therefore does not consume or close the
fan/field seam. The next implementation must carry the expansion-sheet and
contact/interface conditions into the same solver-owned global residual and
state update; composing these separately passing local results is not closure.

**2026-11-12 terminal-patch domain check:** a fresh replay of that same
9-sample case measured the terminal-patch field's x extent as
`[5.25335155, 5.26012666] m`; the separately retained expansion fan starts at
`x=6.27451509 m`. The `1.01438843 m` gap means the audited terminal patch does
not even cover the fan-source plane. A passing patch audit therefore cannot
serve as fan inlet data or as evidence that the fan has been consumed. The
ordinary global-coupled Euler control section begins at `x=5.26625062 m` and
its default `0.20 m` domain ends at `x=5.46625062 m`; the fan source is still
`0.80826447 m` beyond that outlet. The existing integration regression now
locks both separations. Thus neither the audited terminal patch nor the
current downstream Euler box reaches the expansion fan. The next solver
contract must construct the expansion-sheet/frontier from the exact source
profile in a shared coordinate frame, then solve its contact and conservative
Euler continuation together. Keep the local patch, open fan, and downstream
Euler candidate as separate evidence until that coupled map independently
replays.

## Fixed-front target point/cell tolerance audit (2026-11-12)

The target sampler compared an edge cross product, with units of square
metres, directly against a point-to-cell tolerance expressed in metres. Its
coverage decision therefore varied with polygon edge length. The corrected
predicate uses the signed perpendicular distance to each oriented convex-cell
edge, in metres, and accepts clockwise or counterclockwise vertex order. It
rejects degenerate polygons and invalid tolerances. Eight focused tests and
the existing fixed-front integration test pass.

This fixes diagnostic sampling of a fixed-front reconciliation result. It
does not provide the expansion-capable source-ambient boundary map, solver-
owned global coupling, physical acceptance, or cross-case refinement. Keep
global closure, production shock-cell fitting, canonical promotion, and FPA
eligibility false.

## Fan-origin finite-volume follow-up (2026-11-12)

The terminal patch and legacy control-section Euler box measured above remain
upstream of the expansion fan. A separate typed request now starts a fresh
coupled-Euler domain at an audited interior fan cross-section and uses the
exact source-face conservative states. This corrects the historical statement
that no downstream Euler candidate reaches the fan; it does not change either
legacy path or turn the one-way fan inlet into global source/shock feedback.

The focused regression now runs the exact retained source ambient
(`212165.997 Pa`) with a fixed `0.02 m` downstream length at `(Nx, Ny)`
resolutions `(6,8)`, `(12,8)`, and `(12,16)`. All three fields pass their
independent local coupled-Euler audits. Maximum free-boundary pressure
residuals decrease from approximately `21.05` to `12.48` to `9.03 kPa`; the
normal-velocity residual fractions decrease from `4.85%` to `3.14%` to `2.24%`.
The final pressure residual remains about `4.3%` of ambient, and the largest
normal-velocity fraction remains about `2.2%`. These values demonstrate a
local mesh response under the research solver's declared tolerances, not
accepted contact or outlet closure. Each request preserves exact fan-plane
coordinates, source closure, profile fingerprint, and consumed inlet states;
physical/global and production flags remain false. The next step must put this
fan sheet, downstream Euler state, source/shock geometry, contact, centerline,
and outlet into one solver-owned residual/update with independent replay.

## Domain extension and free-boundary law probe (2026-11-12)

At fixed axial spacing `0.003333 m`, transverse count 16, actual ambient, and
unchanged pseudo-time and shape-iteration limits, the two free-boundary update
laws behave differently at `L=0.05 m`:

| Update law | Local result | Maximum Euler residual | Contact pressure residual | Normal-velocity fraction | Mach range |
| --- | --- | ---: | ---: | ---: | ---: |
| Pressure-slope research | Residual failure after 20,551 pseudo iterations | `9.8445e-4` | `158.858 kPa` | `48.97%` | `1.458–2.404` |
| Kinematic streamline | Independent local audit passes after 3,868 pseudo iterations | `2.1208e-4` | `9.089 kPa` | `2.149%` | `1.456–1.502` |

The kinematic field remains wholly supersonic and contains no captured shock;
it is not a shock-cell solution. At `L=0.10 m`, `Nx=30`, `Ny=16` and the
same `0.003333 m` axial spacing, the kinematic update stops with residual
failure after 20,704 pseudo iterations. Its maximum Euler residual is
`6.6343e-4` against `5e-4`, contact-pressure residual `74.053 kPa`, and
normal-velocity fraction `19.43%`; the field remains wholly supersonic
(`Mach=1.449–1.648`). The 0.10 m response therefore fails both field and
contact gates before producing the expected shock structure. A 0.20 m
pressure-slope trial at `Nx=24`, `Ny=16` also fails positivity, with a
nonphysical maximum Mach above `1466` and a maximum normalized Euler residual
of `27.50`.

The direct conclusion is limited to this source closure and research
operator: the short 0.02 m mesh trend does not extend to a physically adequate
shock-cell field. The kinematic law improves the 0.05 m contact residual, but
its failure by 0.10 m shows that changing the geometry predictor alone does
not supply the missing shock/contact/outlet coupling. Do not increase the
iteration budget, reduce CFL, or reuse the converged 0.05 m field as physical
shock evidence. The next solver change must resolve the shock and contact
with the downstream Euler state and derived outlet in one coupled problem,
then replay the full residual under length and mesh refinement.

## Case-bound unknown/equation audit and architecture comparison (2026-11-13)

The concrete reference case is the exact-source fan-origin continuation
retained in the test and evidence log. It uses source ambient
`212165.99747295343 Pa`, reference total temperature `1500 K`, gas constant
`287.05 J kg⁻¹ K⁻¹`, an eight-sample supersonic fan-plane inlet, and a
`0.20 m` downstream box with `N_x=24`, `N_y=8` (`dx=8.333333 mm`). Its
conservative inlet states are dimensionalized from retained characteristic
states, total pressure, total temperature, and constant-gamma gas assumptions.
The result's cell Mach range is `1.456848–1.492035`. This exact lineage and
local field support a discrete audit, but the inlet energy and entropy were
reconstructed with shared assumptions, and the field is not a globally
coupled shock solution.

For that fixed mesh, the current unknown/equation count is concrete:

| Block | Count in the retained `24 × 8` case | What the current operator supplies |
| --- | ---: | --- |
| Conservative field | `4 N_x N_y = 768` unknowns | `768` cellwise Euler balance residuals. This is square only while mesh and boundaries are held fixed. |
| Fan-plane inlet | Eight face states, four conservative components each | `32` prescribed values. They are generated from the exact fan under the declared thermodynamic assumptions, not solved with the downstream field. |
| Plume/ambient curve | `N_x + 1 = 25` ordinates, with the inlet ordinate pinned; `24` moving ordinates | The outer loop applies `24` shape predictors. These are algorithmic updates, not rows of a simultaneous physical residual. Ambient pressure enters the top boundary flux; pressure mismatch and normal velocity are checked after each field solve. |
| Shock/source interface | Not represented as unknowns in this fan-origin downstream request | The upstream closure and fan are fixed inputs. The local Euler request does not solve global shock geometry, its Rankine–Hugoniot exchange, or source feedback. |
| Downstream outlet | Eight terminal faces | The pressure target is the source ambient, but its admissible use depends on the outward normal Mach of each face. The exact face-normal characteristic map is not part of the retained field summary. |
| Centerline | Lower mesh boundary | Symmetry flux is applied and normal velocity is measured; this does not close the omitted global source/shock equations. |

If the `24` free ordinates are included as unknowns, this local formulation
has `792` nominal unknowns but only `768` assembled cell residuals plus the
algorithmic shape updates. The pressure law is embedded in the top flux and
the tangency condition is presently a convergence measurement; the code does
not assemble a coupled residual vector for those moving ordinates. This
identifies a missing equation block, not a proof that adding pressure and
tangency as independent rows would be correct: the final count depends on the
strong/weak boundary treatment and must avoid double-counting the pressure law
already present in the flux.

### Outlet consequence and implementation change

The fan-origin request builder previously selected the default
`PRESSURE_GHOST_RUSANOV` outlet while also setting the ambient as a finite
outlet pressure. That mode constructs and feeds a pressure ghost on every
terminal face. The Euler characteristic count depends on face-normal velocity:
subsonic outward flow has one incoming acoustic datum, while supersonic
outward flow has none. The request builder now defaults to the existing
`CHARACTERISTIC_PRESSURE_RESEARCH` mode. It applies the requested pressure
through the incoming acoustic invariant on subsonic faces and uses the
interior Euler flux on supersonic faces. The pressure-ghost mode remains
available as an explicit research control so earlier numerical ladders can
be reproduced without being mistaken for characteristic treatment.

The existing fan-to-Euler integration regression passes with this split
(`1 passed in 88.14 s`): the pressure-ghost control retains its former local
convergence, while the default characteristic-aware request at `L=0.05 m`
returns the typed `FREE_BOUNDARY_FAILURE` because contact pressure/tangency do
not close. The same-fidelity restart ladder passes when each legacy
pressure-ghost request is selected explicitly (`1 passed in 47.45 s`). Ruff
passes on the request builder and affected regression files. This is a useful
negative physical-boundary result, not global closure. An independent
face-normal replay of the same characteristic-aware `L=0.05 m`, `N_x=6`,
`N_y=8` case finds all eight terminal normals pointing downstream. Their
normal Mach values are `1.531151`, `1.538489`, `1.551620`, `1.571734`,
`1.600011`, `1.650755`, `1.801428`, and `3.065023`; ambient pressure is
consumed on zero faces. The typed regression asserts the range and
zero-pressure-consumption regime. This case has a supersonic outlet, and the
earlier pressure-ghost convergence was driven by a state that the
characteristic-aware boundary correctly leaves extrapolated. The field still
fails its moving-contact pressure/tangency gate. Do not reuse this finite
outlet pressure as a contact condition or infer global convergence from the
local face replay.

### Architecture comparison

An underexpanded plume is a wave-interaction problem. NASA's experimental
report describes nozzle-lip Prandtl–Meyer expansion, reflection from the jet
boundary, compression-wave coalescence into shocks, and repeated shock-cell
structure ([NASA report](https://ntrs.nasa.gov/api/citations/19820022412/downloads/19820022412.pdf)).
This supports modeling expansion, ambient boundary, and reflected shocks as
one coupled flow topology; it does not prescribe this project's turbulence,
chemistry, or radiative closure. Pei and Xiang's full-Euler theorem provides a
free-boundary structure for a shock and quiescent-ambient contact, but its
convex-wedge jet is not a nozzle plume
([SIAM paper](https://epubs.siam.org/doi/10.1137/21M1405320)).

| Architecture | Fit to the missing physics | Main unresolved cost or risk |
| --- | --- | --- |
| Solver-owned mixed-type full-Euler domain | One solver can own source expansion, shock-cell reflections, shock transitions, subsonic pockets, and the ambient contact. It avoids treating a reconstructed fan section as an independently solved source/shock seam. | Requires a separate research fidelity with explicit source/nozzle inflow, EOS and entropy treatment, contact law, topology handling, and a finite-domain boundary that passes characteristic and truncation audits. |
| Domain-decomposed MOC/Euler | Preserves the existing MOC source field and can limit the Euler domain to regions needing a conservative subsonic solve. | Requires a solver-owned geometric interface with conservative flux/RH exchange, entropy admissibility, and feedback into shock/source geometry. The sampled fan inlet alone is not that operator: energy/entropy are reconstructed, and the retained source/fan centerline seam is geometrically open. |

The evidence favors a **solver-owned full-Euler research prototype as the
leading architecture for global shock-cell physics**, while retaining
domain-decomposition as a comparison if its conservative interface map can
be derived. This is not a selection for the existing canonical solver or a
production claim. Keep the five existing fidelity lanes separate and do not
enlarge the fast exploratory solver to carry this work.

### Single-domain residual contract and local axisymmetric root (2026-11-13)

The residual contract below remains the proposed planar full-Euler design.
A separate axisymmetric no-swirl body-fitted prototype now implements a local
simultaneous field/contact root in
`axisymmetric_euler_body_fitted_solver.py`. It solves the conservative cell
states and downstream contact radii together while holding the analytical
nozzle-exit profile fixed and using the existing characteristic pressure
outlet. The square system has `4*N_x*N_r + N_x` unknowns and rows. It does not
include source-profile feedback, an interior shock, or the missing global
source/shock boundary map, so it is not the global solver proposed here.

Its contact audit reconstructs log density, axial/radial velocity, and log
pressure from annular area-centroid samples, using a limited harmonic slope
when at least three radial cells are available. The 10 MPa underexpanded
four-axial-cell continuation at `N_r=2,4,8,16,32` closes the scaled equation,
global-balance, and contact-tangency gates. The reconstructed relative
contact-pressure defect decreases from `0.76339677` to `0.16264814`, but
remains above the `1e-3` pressure tolerance; all five outcomes are therefore
`equation-root-but-physical-gates-failed`. This is numerical refinement
evidence for the local operator, not plume acceptance.

An independent axial continuation over the same `0.2 m` domain at fixed
`N_r=8` gives pressure defects `0.23555854`, `0.47540074`, and `0.73655656`
for `N_x=2,4,8`. Equation, balance, and tangency checks close, while the
pressure defect grows. The radial and axial trends therefore do not establish
joint mesh convergence. The uniform area-ratio nozzle contract carries no
resolved wall contour or lip-expansion profile, making a missing source
expansion/shock coupling a plausible cause; this experiment does not isolate
the cause. The global formulation must resolve that source/shock handoff
before either mesh ladder can support physical acceptance.

A longer `1.2 m`, `N_x=24`, `N_r=8` body-fitted pseudo-time probe also failed
to settle. At CFL `0.1`, positivity backtracking stopped at iteration 422. At
CFL `0.02`, the 2,400-iteration field/balance/pressure/tangency defects were
`0.1276/0.2449/0.5591/0.1391`; continuing to 3,600 iterations improved the
field residual to `0.0602` but worsened balance to `0.4708`, left pressure at
`0.5592`, and moved the terminal contact radius from `0.0773 m` to
`0.0250 m`. This control-only continuation is nonconvergent evidence, not a
physical plume solution. Increasing pseudo-time or domain length on the
fixed-source local prototype is not the next acceptance path; close the
canonical source-expansion/shock/contact system and then require joint
axial/radial and domain refinement.

The leading prototype should begin at a source-bound nozzle-exit plane and
solve through the expansion and downstream shock cells in one conservative
field. Its baseline is a two-dimensional, steady, inviscid, constant-gamma
research model. This is a bounded physical hypothesis; it does not represent
chemistry, turbulence, entrainment, or radiative source terms. A fan-plane
MOC inlet remains a useful local comparison, but its one-way prescribed state
cannot establish feedback through the source and shocks.

For a fixed `N_x × N_y` cell mesh, let each cell carry
`U=(rho, rho*u, rho*v, E)`. Represent the contact by `N_x + 1` ordinates,
with the nozzle-lip ordinate fixed and the other `N_x` ordinates unknown. A
candidate square nonlinear system therefore has `4*N_x*N_y + N_x`
unknowns. Assemble the same number of rows:

| Residual block | Rows | Discrete meaning |
| --- | ---: | --- |
| Conservative Euler balances | `4*N_x*N_y` | Cell-integrated mass, two momentum, and total-energy balances with a conservative, entropy-stable face flux. |
| Contact kinematics | `N_x` | One normalized outward-normal-velocity residual per contact panel: `(-u_c*delta_y + v_c*delta_x)/(c_ref*sqrt(delta_x^2 + delta_y^2)) = 0`, using a declared boundary trace reconstruction. |

The dimensional contact-kinematic block is implemented by
`contact_kinematic_residuals_m_s` in
`exhaust_plume.models.moc.free_boundary_residual` and is used by the existing
coupled-Euler cell residual evaluation. That path supplies the top-row cell
center velocity for each panel; it is a low-order audit estimate, not a
reconstructed face state. The planar coupled-Euler path still updates geometry
in an outer shape loop and does not solve this combined planar residual. The
axisymmetric root prototype described above is a separate local formulation
with a reconstructed contact trace.

The planar result's `field_contact_residual_vector` property packs the four
signed, locally normalized Euler components per cell, followed by the signed
contact normal velocities normalized by the maximum cell speed. Its checked
length is `4*N_x*N_y + N_x` when the exact request mesh is retained. This is a
diagnostic assembly over the current local result; the vector is not consumed
by the pseudo-time or outer shape update.

The quiescent ambient pressure enters the contact numerical flux as
`(0, p_ambient*n_x, p_ambient*n_y, 0)`. This embeds the pressure-traction
law in the cell balance; it is not an additional scalar row. Reconstruct
contact pressure independently and require its mismatch to decrease under
mesh refinement. If the selected flux does not produce that behavior, the
boundary discretization fails and must be replaced. Do not append a pressure
row without removing or reformulating the corresponding boundary-flux
condition; that would change the equation count without a derived boundary
map.

The nozzle-exit data are source inputs. At a supersonic inlet, the four
conservative components are supplied from one identified nozzle solution; at
a subsonic inlet, impose only its three incoming characteristics. The
centerline uses symmetry fluxes. The finite outlet applies only physically
justified incoming characteristic data face by face; an all-supersonic face
receives none. Any subsonic outlet datum and its sensitivity to domain length
must be qualified before it is used as physical closure.

The source contract must retain a transverse conservative profile and its
geometry measure, not only a scalar exit Mach or a post-expansion fan sample.
It must identify the nozzle solution, EOS/mixture, face coordinates and
weights, and the integrated mass, both momentum, and total-energy fluxes. The
profile geometry must match the Euler discretization (planar or axisymmetric)
so that the inlet flux integral is comparable to the nozzle solution. The
existing fan-plane Euler case holds that downstream fan profile fixed and
cannot test expansion feedback. The current `NozzleExitState` stores a uniform
state and a circular-area mass-flow estimate; it is not by itself a resolved
planar finite-volume inlet profile. Do not silently reinterpret it as one.

In this single-domain formulation, shocks are conservative weak solutions
inside the Euler field, not separate geometric unknowns. The implementation
must preserve entropy admissibility and independently replay jump and flux
balances across extracted shock traces. If explicit shock fitting is later
needed, its shock coordinates and Rankine–Hugoniot residuals require a new
unknown/equation count. The full-Euler free-boundary literature supports the
need to couple shock and ambient-contact physics, but its wedge geometry does
not validate this nozzle discretization ([Pei and Xiang](https://epubs.siam.org/doi/10.1137/21M1405320)).

This count is only a formulation proposal. Tests verify residual row order
and the `4*N_x*N_y + N_x` count on a small assembled state. A finite-difference
check shows full rank for the fixed-inlet contact-geometry block on a
four-panel flat mesh. The current fan-origin downstream Euler/contact block
has also been finite-difference linearized at fixed exact inlet data on one
`N_x=6`, `N_y=8` local case: rank `198/198`, condition number `567.997` at
relative step `1e-6`. This is a local numerical identifiability result for the
existing residual kernel. It does not include nozzle/source or shock unknowns,
source feedback, or an accepted physical outlet map, and the solver does not
consume this Jacobian in a simultaneous update. It therefore does not establish
rank or closure of the proposed single-domain plume operator. Before a plume
solve, derive and assemble the source/shock/interface equations, independently
rank-check the complete operator on small meshes, verify that the contact flux
is consistent with pressure and no-penetration limits, and run
manufactured/free-boundary plus length and mesh refinements. Keep the fan-plane
MOC/Euler results, pressure-ghost controls, and all current local solves below
the global-closure and production gates.

### 2026-11-13 complete-vector response recheck

The opt-in `P3_43II` physical-response regression passes (`1 passed in
356.14 s`) and independently confirms that the existing response basis is not
yet a global solve. Its 15-control/35-channel response matrix has rank 15, but
the bounded update has no componentwise-feasible proposal. In a separate
state-matched research path, the fresh 35-channel recheck is verified and its
norm decreases, but `downstream_coupled_conservative_transverse_momentum`
worsens by `2.6189737046e-9`; the strict admission gate correctly rejects it.
The stress path explicitly selects the full-state Rusanov inlet and does not
qualify that all-subsonic boundary law. Another retained path requests an
upstream transition state at Mach `3.0169766` and `20.298 kPa`, while the exact
frontier contains Mach `1.487412–1.584860` and zero matching states; its
solver-owned shock placement reports the pressure target unreachable with a
best relative residual of `0.583728`.

These distinct stops point to a missing physical source/shock map, not a reason
to loosen the componentwise gate. A geometry-bound factory now maps the
repository's derived isentropic quasi-1D circular nozzle output to an explicit
uniform axisymmetric annular profile. It checks the exit radius, area/Mach
relation, thermodynamic state, full radial extent, exit mass flow, and choked
throat flow; the fingerprint covers both nozzle geometry and exit state. Nine
focused profile tests pass. A separate axisymmetric no-swirl Euler residual assembler
now consumes the profile with exact radial-face and inlet-station matching,
annular finite-volume face measures, and the cylindrical radial-momentum
pressure source. The combined profile/residual suite passes 14 tests; Ruff and
scoped whitespace checks pass. Uniform-flow preservation and nonuniform
global-balance reconciliation pass. The profile remains a uniform top-hat
assumption, not a resolved radial source field, and the residual is not a
nonlinear flow solver. Source-output, global-coupling, and production claims
remain false.

The next solver tranche is a separate axisymmetric no-swirl Euler research lane driven
by this geometry-matched nozzle-exit profile. First add manufactured-solution
and radial/axial grid-refinement audits to the residual operator. Then add a
nonlinear solver that consumes the exact source-profile fingerprint and state
at the inlet. Only after those gates should it assemble the complete
source/inlet, shock/interface, contact, centerline, and facewise outlet
residual. Keep the
current Cartesian MOC/Euler cross-section and full-state Rusanov experiments as
comparison evidence; do not reinterpret them as axisymmetric source physics or
promote their candidates.

### Axisymmetric quiescent-contact panel law (2026-11-13)

The separate axisymmetric no-swirl lane now has a local panel law for a
piecewise-linear plume contact. For a downstream generator segment with
`dx > 0`, endpoint radii `r_0,r_1 > 0`, and `dr = r_1-r_0`, define

```text
L = sqrt(dx^2 + dr^2)
n = (-dr, dx)/L
A = pi*(r_0 + r_1)*L
```

where `n` points out of the plume toward the quiescent ambient. The integrated
boundary traction is `(0, p_ambient*n_x*A, p_ambient*n_r*A, 0)`. The operator
also returns `p_interior-p_ambient` and `u dot n` so a coupled solve can audit
pressure compatibility and no penetration. Its result validates that its
state-derived diagnostics and traction match the retained state and panel.
Focused cylindrical, frustum, tangent-flow, signed-residual, invalid-input,
and tamper-replay tests pass.

This operator is not connected to `axisymmetric_euler_finite_volume_residual`.
That assembler currently uses rectangular fixed-radius annular cells and
caller-supplied outer radial traces. A moving contact requires conservative
cell volumes and face measures on the body-fitted/cut-cell geometry, with the
ambient traction replacing the current outer-face flux. The pressure defect
is an independent compatibility diagnostic; do not add it as a second scalar
row while retaining the ambient traction law as a prescribed flux. The
kinematic defect supplies the local no-penetration condition. The full
source/inlet, shock/entropy, contact geometry, centerline, and facewise outlet
unknown/equation count remains open. This panel result is local research
evidence only; source matching, global coupling, independent plume validation,
and production eligibility remain false.

### Body-fitted axisymmetric residual block (2026-11-13)

The first body-fitted residual uses the source profile's inlet annuli to define
fixed normalized radial coordinates `eta_j = r_j(x_0)/R(x_0)`. At axial
station `i`, its radial faces are `r_ij = eta_j*R_i`, with `R_0` fixed by the
source profile. This maps each contact ordinate to the interior mesh without
interpolating the inlet state. For a cell bounded by inner/outer radial lines
`r_in(x)` and `r_out(x)`, each linear in `x`, its exact volume is

```text
V = pi*dx/3 * (r_out0^2 + r_out0*r_out1 + r_out1^2
              - r_in0^2 - r_in0*r_in1 - r_in1^2)
```

The axial-face area is `pi*(r_out^2-r_in^2)`. Each sloped radial face uses
frustum area `pi*(r_0+r_1)*sqrt(dx^2+dr^2)` and normal `(-dr,dx)/L` toward
increasing `eta`. For a cellwise constant pressure, the integrated radial
geometric source is `pi*p*dx*(w_0+w_1)`, where `w_k = r_out,k-r_in,k`. This
balances the radial pressure tractions for a static pressure-matched field,
including on a tapered contact.

The implemented local block therefore contains `4*N_x*N_r` field values and
field balances plus `N_x` downstream contact ordinates and `N_x` kinematic
`u dot n` rows. Ambient pressure traction is already applied in the cell
balance; contact pressure mismatch remains an independent audit quantity,
not another equation row. The tested result reconciles the volume-integrated
cell vector with the summed inlet, outlet, contact, geometric-source, and
volumetric-source terms.

The earlier body-fitted pseudo-time iteration still takes caller-supplied
contact seeds and an analytical uniform top-hat inlet; its field states and
contact ordinates are iterated, but its source/shock feedback and entropy
admission remain absent. The new root solves that local field/contact system
simultaneously, but still fixes the same source profile and does not place a
shock. The first-order residual has local conservation checks and the root has
a bounded radial pressure-defect refinement study; neither establishes
physical flow acceptance or mesh/domain independence. The complete
source/shock/inlet/centerline/outlet unknown count and characteristic map
remain open.

### Contact-shape kinematic update (2026-11-13)

For each panel, the no-penetration equation on
`n=(-dR,dx)/sqrt(dx^2+dR^2)` reduces to
`dR/dx=u_r/u_x` when the axial velocity is positive. The local geometry
update integrates this relation from the source-pinned inlet radius and can
under-relax the downstream ordinates. Unit relaxation yields exact tangency
for the panel velocity used by the update; an under-relaxed step retains a
measurable kinematic residual.

This is a mesh update based on a supplied Euler state, not a coupled steady
solver. It leaves the state unchanged and does not enforce contact pressure;
the latter remains an independent gate on the ambient-traction finite-volume
solve. A solver-owned closure must iterate the field and shape together and
admit only when the field residual, pressure defect, kinematic residual, and
global balance pass simultaneously. The source/shock branch, entropy
condition, and facewise outlet map also remain outside this local update.

### Upstream interface entropy refinement metric (2026-11-13)

The canonical upstream-strip offset refinement must distinguish two entropy
quantities. The target-boundary consistency residual is computed from the
caller-retained target conservative state and target entropy profile, so it is
constant across offsets for one exact request. It remains an input-closure
audit, not a refinement metric. The offset ladder now separately reports the
maximum solved-cell entropy mismatch against that target profile and uses
this offset-sensitive value for its entropy-trend gate.

For 7- and 9-sample source closures at offsets `1e-3, 5e-4, 1e-4, 5e-5 m`,
the solved-cell entropy mismatch increases monotonically toward the target
frontier in both cases. The input-side residual stays constant within each
case. The gate therefore remains open for the correct reason: the local strip
does not approach the requested entropy state under offset refinement. The
metric correction changes neither the physical thresholds nor the global,
free-boundary, or production claim ceiling.

### Joint axisymmetric mesh refinement probe (2026-11-13)

A warm-started diagonal refinement of the separate axisymmetric body-fitted
root was run on the same `0.2 m` domain with a fixed uniform nozzle-exit
profile (`P0=10 MPa`, `T0=1200 K`), characteristic static-pressure outlet,
and `101325 Pa` ambient. For `(N_x,N_r)=(2,2),(4,4),(8,8)`, the maximum
relative contact-pressure defects are `0.50289628`, `0.65718388`, and
`0.73655656`. All three roots close the scaled field/contact equation,
integrated balance, and contact kinematics; each remains
`equation-root-but-physical-gates-failed` because contact pressure exceeds
`1e-3`. The terminal radii are `0.07298256`, `0.07594421`, and `0.07733985 m`.

This diagonal is one refinement path, not a joint-convergence proof. Its
countertrend reinforces the already measured fixed-`N_r` axial countertrend
and does not isolate the cause. The prototype still fixes a top-hat source,
does not solve a nozzle contour or source/shock feedback, and has no physical
acceptance. Do not extend its iteration or relabel its local root; implement
the canonical source-expansion/shock/contact coupling, then repeat a
mesh/domain study with unchanged physical gates.

### Contact-trace pressure reconstruction sensitivity (2026-11-13)

A separate default-initialization `N_x=N_r=8` local root was inspected at the
first contact panel. With ambient pressure `101325 Pa`, the outermost radial
cell pressure is `173118.24 Pa` (`+70.85%`). A secant extrapolation of log
pressure from the outer two radial-cell centroids gives `171467.34 Pa`
(`+69.23%`); the existing limited log-primitive reconstruction gives
`170670.10 Pa` (`+68.44%`). The contact-normal velocity fraction for that
panel is `1.40e-6`.

The pressure mismatch therefore remains large under these distinct trace
estimates; it is not explained by the limiter alone. The separate default
initialization reports a maximum defect of `0.684`, compared with `0.737` on
the continuation-warm-start diagonal case at the same mesh. Initialization
affects the research outcome, and neither value approaches the `1e-3`
physical gate. Keep the current independent pressure gate and address the
solver's source/shock/contact physics rather than tuning the trace metric.

### Sparse coupled-root Jacobian and 16×16 diagonal refinement (2026-11-13)

The body-fitted coupled root now provides a finite-difference sparsity matrix
for its exact local dependency stencil: each cell-balance row depends on the
cell and its axial/radial face neighbors plus the two contact ordinates that
bound the axial panel; each contact-kinematic row depends on the outer radial
trace cells and the same panel ordinates. A centered finite-difference audit
on a small nonuniform state finds no residual derivative outside the declared
pattern.

Sparse trust-region least squares uses LSMR with `atol=btol=1e-12`,
`conlim=1e12`, a `10*n` iteration cap, and no extra regularization. The
default/shorter iterative linear solve stalled outside the strict equation
gate on the axial ladder; the tighter configuration restores local root
closure without changing residual equations or physical thresholds. The
complete body-fitted solver module passes (`29 passed`), Ruff passes, and the
independent sparsity audit is included in that module.

The warm-started diagonal ladder now includes `(N_x,N_r)=(16,16)`, or 1040
field/contact unknowns and equations. The maximum relative contact-pressure
defects across `(2,2),(4,4),(8,8),(16,16)` are
`0.50289628, 0.65718388, 0.73655656, 0.77641447`. At the final mesh, scaled
equation, field, global-balance, and tangency residuals are
`2.93e-11, 3.27e-11, 8.37e-10, 2.61e-12`; pressure remains far above `1e-3`,
and the terminal radius is `0.07752556 m`. This is an extended local
refinement diagnostic, not physical convergence: the top-hat source, missing
source/shock feedback, and open pressure gate remain unchanged.
