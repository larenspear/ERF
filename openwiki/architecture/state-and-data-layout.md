---
type: data-model
title: State variables, staggering and data layout
description: The layout of ERF's prognostic data. Covers the conserved cell-centered state (rho, rho*theta, rho*KE, passive scalars, moisture), staggered face velocities and momenta, the hydrostatic base state, old/new time levels, terrain and map-factor metric arrays, and the IndexDefines component and boundary-condition slot contracts.
tags: [state, data-layout, staggering, indexdefines, base-state, terrain-metrics, map-factors]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-97ad413fea158fb119deffd0
    resource: repo://Source/ERF_IndexDefines.H
  - id: openwiki-source-aecad9b145d96da2aeb54c7f
    resource: repo://Source/ERF_MakeNewArrays.cpp
  - id: openwiki-source-10a2d147a16dc9c322bf646f
    resource: repo://Source/ERF.H
  - id: openwiki-source-aec6d44fb9abe18e22d31454
    resource: repo://Source/TimeIntegration/ERF_Advance.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# State variables, staggering and data layout

ERF stores the solution as AMReX `MultiFab`s, held per AMR level in members of the `ERF` class (`Source/ERF.H`). `Source/ERF_IndexDefines.H` defines the component indices, and `ERF::init_stuff` in `Source/ERF_MakeNewArrays.cpp` allocates the arrays. Every kernel in the code depends on these indices, so read this page before you change the state layout or add a variable.

## Solution containers

Each level `lev` has two time levels, `vars_new[lev]` and `vars_old[lev]`. Each is a `Vector<MultiFab>` indexed by `Vars::`:

| `Vars::` | Centering | Contents |
|---|---|---|
| `cons` | cell-centered | Conserved scalars (see below) |
| `xvel` | x-face (`IntVect(1,0,0)`) | u |
| `yvel` | y-face | v |
| `zvel` | z-face | w (Cartesian vertical velocity) |

This is an Arakawa C-grid: velocities live on the faces normal to their direction. `ERF::Advance` swaps the new and old pointers at the start of each level step, so the previous step's "new" becomes this step's "old". The time integrator works on *momenta*. `rU_old/rU_new`, `rV_*`, and `rW_*` are face-centered scratch momenta, built from the velocities with `VelocityToMomentum` (density averaged onto faces) and converted back with `MomentumToVelocity` (`Source/Utils/ERF_Utils.H`). Inside `Advance`, the integrator state is a `Vector<MultiFab>` indexed by `IntVars::{cons, xmom, ymom, zmom}` that aliases `S_old/rU_old/...` and `S_new/rU_new/...`.

Ghost cells come from `ComputeGhostCells(solverChoice)` (`Source/ERF.H`):

- Velocities use `ComputeGhostCells`.
- The conserved state uses `ComputeGhostCells + 1`, so momenta can be formed on every face that has a velocity ghost value.
- The base count is at least 2, or 3 with numerical diffusion. It's always 4 with an embedded boundary (EB), and otherwise grows with the widest advection stencil selected. WENO7 needs 4.

With `terrain_type = EB`, the state and momenta are defined with the level's `EBFactory`.

## Conserved components (`Vars::cons`)

The component order is fixed at compile time:

| Index macro | Meaning |
|---|---|
| `Rho_comp` = 0 | density ρ |
| `RhoTheta_comp` = 1 | ρθ (potential temperature) |
| `RhoKE_comp` = 2 | ρ·TKE, for Deardorff LES, k-equation RANS, or MYNN PBL |
| `RhoScalar_comp` = 3 | First passive scalar (always present) |
| `RhoDust_comp...` | `NSCALARS_DUST` dust scalars, only when `ERF_NUM_DUST_SCALARS > 0` |
| `RhoSmoke_comp` | Smoke scalar, only with `ERF_USE_FIRE` |
| `RhoQ1_comp`...`RhoQ11_comp` | Moisture and other microphysics variables, starting at `RhoScalar_comp + NSCALARS` |

`NDRY = 3` and `NSCALARS = 1 + NSCALARS_DUST + NSCALARS_SMOKE`. On level 0 the actual component count is `NDRY + NSCALARS + micro->Get_Qstate_Size()`. The microphysics model decides how many `RhoQ*` slots exist and what they mean. Finer levels copy the count from the level below. Compile-time maxima size static tables: `NMOIST_max = 11` (six mass mixing ratios plus five number concentrations), and `NVAR_max` adds room for up to five non-moist species with two components each.

Primitive variables, the conserved values divided by ρ, use `Prim*_comp = Rho*_comp - 1`. For example, `PrimTheta_comp = 0`. The diffusion and primitive-variable arrays use this indexing.

## Boundary-condition slots (`BCVars`)

Boundary conditions aren't indexed by conserved component. They use `BCVars`:

- `Rho_bc_comp`, `RhoTheta_bc_comp`, `RhoKE_bc_comp`, `RhoScalar_bc_comp`, `RhoQ1_bc_comp`..., followed by `xvel_bc`, `yvel_bc`, and `zvel_bc` at `NBCVAR_max`.
- **All passive scalars share one slot.** `cons_bc_comp(n)` maps conserved component `n` to its BC slot: scalars map to `RhoScalar_bc_comp`, and components above the scalars shift down by `NSCALARS - 1`. Boundary-plane files are also stored by these slots (`ReadBndryPlanes::plane_slot`).
- `cons_bc_run_contiguous` tells FillPatch code whether consecutive components can be filled as one run.

Related enums in the same header include `RealBdyVars`, `WRFBdyVars`, and `MetGridBdyVars` for real-data lateral boundary variables, and `EddyDiff::` for the turbulent diffusivity components. `EddyDiff::` separates horizontal and vertical diffusivities and adds PBL countergradient terms and RANS diagnostics. `ERF_BC` lists the physical boundary types (`inflow`, `outflow`, `open`, `no_slip_wall`, `slip_wall`, `periodic`, and so on).

## Base state

`base_state[lev]` is a cell-centered `MultiFab` with `BaseState::num_comps` components:

| `BaseState::` | Meaning |
|---|---|
| `r0_comp` | Hydrostatic density ρ₀ |
| `p0_comp` | Hydrostatic pressure p₀ |
| `pi0_comp` | Exner function π₀ |
| `th0_comp` | Base potential temperature θ₀ |
| `qv0_comp` | Base water vapor |

The base state is the hydrostatic reference: the dycore works with perturbations ρ′ and p′ relative to it, and the anelastic equations use ρ₀ and θ₀. It's built at initialization from the input sounding, the WRF/metgrid data, or a problem-defined profile, and it's rebuilt on regrid. `base_state_new` is the copy at the end of a stage for moving terrain. See [Initialization](../integrations/real-data-initialization.md).

## Geometry and metric arrays

These arrays are allocated for every level whatever the mesh:

| Member | Centering | Meaning |
|---|---|---|
| `z_phys_nd[lev]` | nodal | Physical height of each node. It's the terrain-following coordinate, and it's flat (or stretched) without terrain. |
| `z_phys_cc[lev]` | cell | Physical height of cell centers |
| `detJ_cc[lev]` | cell | Cell volume Jacobian (1 on a uniform grid) |
| `ax`, `ay`, `az` | faces | Face area fractions or metrics. They're 1 by default and hold EB area fractions or terrain metrics. |
| `mapfac[lev][MapFacType::*]` | cell / u-face / v-face | Map scale factors `m_x`, `u_x`, `v_x` |
| `z_sfc_nd[lev]` | 2D nodal | Terrain surface height |
| `z_t_rk[lev]` | z-face | Mesh velocity for `MovingFittedMesh` |

`z_phys_nd_src`/`z_phys_nd_new`, `detJ_cc_src/new`, and `ax_src`/... exist only for moving terrain. `zlevels_stag[lev]` holds the nominal staggered heights for `StretchedDz` and `VariableDz` meshes, and `stretched_dz_h/d` holds the cell thicknesses. `MapFacType` assumes isotropic projections: the `m_y`, `u_y`, and `v_y` aliases equal the `x` indices. The map-factor form of the equations is in `Docs/sphinx_doc/MapFactors.rst`.

How these arrays are filled for each mesh type is in [Mesh types and terrain](../mesh/terrain-eb-and-immersed-boundaries.md).

## Other persistent per-level arrays

- `gradp[lev][GpVars::gpx|gpy|gpz]`: face-centered pressure gradient that the source terms reuse.
- `pp_inc[lev]`: pressure increment for anelastic or pseudo-incompressible projection. `pi_upw_dir`, `pi_adv_rt`, and `pi_src` hold pseudo-incompressible bookkeeping (see [Projection](../dycore/projection-and-linear-solvers.md)).
- `avg_xmom/ymom/zmom` and `lagged_delta_rt`: averages over acoustic substeps that advect the scalars.
- `Tau`, `eddyDiffs_lev`, `SFS_*`: stresses, eddy diffusivities, and subfilter fluxes (see [Turbulence](../physics/turbulence-diffusion-and-pbl.md)).
- `qmoist[lev]`: diagnostic microphysics fields that aren't part of `cons`.
- `sst_lev`, `tsk_lev`, `lmask_lev`: time slices of SST, skin temperature, and the land mask on the 2D surface BoxArray `ba2d[lev]`.
- `advflux_reg[lev]`: `YAFluxRegister`s for conservative coarse-fine refluxing.
- `fine_mask[lev]`: marks cells covered by the next finer level.

## Auxiliary prognostic state

`Source/AuxiliaryState/` defines a generic layer for additional transported fields that don't live in `cons`. `AuxiliaryStateLayout` (a schema id plus named components with units) describes them, and `AuxiliaryInertTracer` implements one. Its stage, mapped-transport, diffusion, and projection helpers reuse the dycore's mass fluxes. The generic layer knows nothing about microphysics or bins.

## Extension notes

- To add a conserved scalar, change `NSCALARS` (or the dust count) rather than inserting fields before `RhoQ1_comp`. Many kernels assume the moisture block starts at `RhoScalar_comp + NSCALARS`.
- A new microphysics model gets its `RhoQ*` slots through `Get_Qstate_Moist_Size()` and `Get_Qstate_NonMoist_Size()` (see [Microphysics](../physics/microphysics-and-particles.md)). `initializeMicrophysics` asserts that the total fits in `NVAR_max`.
