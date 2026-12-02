---
type: algorithm
title: MRI integrator, slow RHS and acoustic substepping
description: How ERF advances the dycore on one level. Covers advance_dycore, the MRISplitIntegrator's RK3 (compressible, with or without acoustic substeps) and RK2/MidPoint (anelastic and pseudo-incompressible) stage loops, the slow_rhs_pre/slow_rhs_post/acoustic_substepping/no_substep lambdas, the implicit vertical acoustic substep variants, the beta_s off-centering, and how the substep ratio is chosen.
tags: [dycore, time-integration, mri, runge-kutta, acoustic-substepping, compressible, anelastic, implicit]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-a29d982dcf2854bdb65d1237
    resource: repo://Source/DataStructs/ERF_DataStruct.H
  - id: openwiki-source-aecad9b145d96da2aeb54c7f
    resource: repo://Source/ERF_MakeNewArrays.cpp
  - id: openwiki-source-7a0604e8df0e6108e3ad6e9c
    resource: repo://Source/TimeIntegration/ERF_AdvanceDycore.cpp
  - id: openwiki-source-39011c4dbdda5c877f5b94ab
    resource: repo://Source/TimeIntegration/ERF_ComputeTimestep.cpp
  - id: openwiki-source-d9c756caf6d467b48a0d4917
    resource: repo://Source/TimeIntegration/ERF_MRI.H
  - id: openwiki-source-8846982de32f0a943674ae09
    resource: repo://Source/TimeIntegration/ERF_TI_no_substep_fun.H
  - id: openwiki-source-daa1d1da69cc48c0b46b6443
    resource: repo://Source/TimeIntegration/ERF_TI_substep_fun.H
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# MRI integrator, slow RHS and acoustic substepping

`ERF::advance_dycore` (`Source/TimeIntegration/ERF_AdvanceDycore.cpp`) advances one level's conserved state and momenta over `dt_lev`. It's called from `ERF::Advance` (see [Time stepping](time-stepping.md)). The numerics follow the split-explicit, vertically implicit approach of Klemp, Skamarock and Dudhia (2007), as in WRF. The theory is in `Docs/sphinx_doc/TimeAdvance.rst`.

## Structure

`advance_dycore` builds four lambdas by textually `#include`-ing headers inside the function body, so they capture its locals:

| Lambda | Header | Role |
|---|---|---|
| `slow_rhs_fun_pre` | `ERF_TI_slow_rhs_pre.H` | Builds sources (`make_sources`, `make_buoyancy`, `make_mom_sources`, pressure gradient), then calls `erf_slow_rhs_pre` (`ERF_SlowRhsPre.cpp`) for the slow RHS of ρ, ρθ, and the momenta: advection, diffusion, implicit-diffusion setup |
| `acoustic_substepping_fun` | `ERF_TI_substep_fun.H` | One acoustic substep: makes the fast coefficients and calls `erf_substep_{NS,T,MT}` |
| `no_substep_fun` | `ERF_TI_no_substep_fun.H` | The whole-stage update when there are no substeps, including the projection on anelastic and pseudo-incompressible levels |
| `slow_rhs_fun_post` | `ERF_TI_slow_rhs_post.H` | Calls `erf_slow_rhs_post` (`ERF_SlowRhsPost.cpp`) to update the "slow" scalars (TKE, passive scalars, moisture) with the stage's mass fluxes, then applies implicit vertical diffusion and scalar limiting (`ERF_ImplicitPost.H`, `ERF_ScalarLimitPost.H`) |

The lambdas are installed into the level's persistent `MRISplitIntegrator<Vector<MultiFab>>` (`mri_integrator_mem[level]`, `ERF_MRI.H`), which is then advanced with `mri_integrator.advance(state_old, state_new, old_time, dt)`.

The integrator is configured per level in `ERF::initialize_integrator` (`Source/ERF_MakeNewArrays.cpp`):

- `setNoSubstepping(timestepping_type != RK3_ImplicitSubstep)`
- `setAnelastic(compressibility_type != FullyCompressible)`
- `setTimesteppingType(...)`
- `setForceFirstStageSingleSubstep(solverChoice.force_stage1_single_substep)`, which defaults to 1.

`advance()` asserts that all of these were set before it runs.

## Stage loops (`MRISplitIntegrator::advance`)

### Compressible levels: RK3

The stages are S\* = Sⁿ + Δt/3·F(Sⁿ), S\*\* = Sⁿ + Δt/2·F(S\*), and Sⁿ⁺¹ = Sⁿ + Δt·F(S\*\*). Every stage restarts from Sⁿ, and `S_new` holds the stage value as scratch. For each stage `nrk = 0, 1, 2`:

1. `slow_rhs_pre(F_slow, S_old, S_new, ...)` evaluates the slow tendency from the current stage state.
2. Then one of:
   - **With substepping** (`RK3_ImplicitSubstep`): `nsubsteps` acoustic substeps of size `dtau`. Stage 1 takes a single substep when `force_stage1_single_substep` is set, and `ratio/3` substeps otherwise. Stage 2 takes `ratio/2` substeps and stage 3 takes `ratio`. Each calls `acoustic_substepping(ks, nsubsteps, nrk, F_slow, S_old, S_new, S_sum, dtau, ...)`.
   - **Without substepping** (`RK3_NoSubstepping`): one `no_substep` call covers the stage.
3. `slow_rhs_post(...)` advances the slow scalars. They're advected with the momenta of the stage state plus the substep-averaged perturbation momenta (`avg_xmom/ymom/zmom`). Those are the same mass fluxes that advanced ρ, so a uniform mixing ratio stays uniform.

With substepping, the ratio must be even and greater than 1, and that's asserted.

### Anelastic and pseudo-incompressible levels: two stages

These levels have no acoustic substeps, because pressure comes from a projection, not from the equation of state.

- **`RK2`** (SSP-RK2, Heun): both stages advance a full Δt from Sⁿ. The second stage averages its slow source with the first: `erf_slow_rhs_{pre,post}` do that when `timestepping_type == RK2 && nrk == 1`.
- **`MidPoint`**: S\* = Sⁿ + Δt/2·F(Sⁿ), then Sⁿ⁺¹ = Sⁿ + Δt·F(S\*). The tridiagonal implicit vertical-diffusion solve runs only in the first stage.

Each stage is `slow_rhs_pre` → `no_substep` → `slow_rhs_post`. At the end of `no_substep_fun`, `project_momenta(level, ...)` (or `project_velocity_tb` for thin bodies) projects the stage momenta (see [Projection](projection-and-linear-solvers.md)). Defaults when `timestepping_type` isn't given are `RK3_ImplicitSubstep` for compressible levels and `MidPoint` for the others.

## The acoustic substep

`acoustic_substepping_fun` handles one substep:

1. **Off-centering.** It chooses the off-centering `beta_s`: `erf.beta_s`, default 0.1, for implicit substeps, and −1 (fully explicit) otherwise. With `erf.use_variable_beta_s`, β_s varies on w-faces with terrain slope and the vertical acoustic Courant number. `make_fast_coeffs` stores it in component 5 of `fast_coeffs`.
2. **Coefficients.** On the first substep, or every substep on a moving mesh, it calls `make_fast_coeffs` (`ERF_MakeFastCoeffs.cpp`). That builds the coefficients of the tridiagonal system for the implicit vertical (w, ρθ″) coupling.
3. **Dispatch by mesh:**
   - `erf_substep_NS` (`ERF_Substep_NS.cpp`): no terrain, `ConstantDz` or `StretchedDz`.
   - `erf_substep_T` (`ERF_Substep_T.cpp`): static terrain-fitted mesh (`mesh_type == VariableDz`), using Ω and metric terms.
   - `erf_substep_MT` (`ERF_Substep_MT.cpp`): `MovingFittedMesh`. It uses the old, new, and source metrics so the vertical solve uses the face volumes of the new mesh.

   Each updates the perturbation momenta and ρθ″ explicitly in the horizontal, then does a column tridiagonal solve in the vertical. `ERF_SolveTridiag.H` provides the solver, and it requires grids that aren't split in z: `amr.no_box_split_dir = 2`. The variant then accumulates `avg_*mom` for `slow_rhs_post` and records coarse-fine fluxes for refluxing (`fr_as_crse`, `fr_as_fine`) and for the fine level's flux matching (`ERF_CFFluxHistory.cpp`).
4. **Other options.** `beta_d` is divergence damping. `use_lagged_delta_rt` uses a lagged Δ(ρθ). Implicit Rayleigh damping of w (`FastImplicit`) is applied inside the solve. Lateral walls are passed in so wall-normal momenta stay zero.
5. **Boundaries.** It calls `apply_bcs(..., fast_only=true)` to refill boundary conditions on the fast variables only.

## Choosing the substep ratio

In `ERF::ComputeDt` and `ComputeSubstepRatio` (`ERF_ComputeTimestep.cpp`):

- **Adaptive Δt.** The ratio is `max(ceil((cfl/3)/substepping_cfl), 4)`.
- **Fixed Δt** (`erf.fixed_dt`). The ratio is `max(ceil(fixed_dt / dt_acoustic_max), 4)`. An optional `erf.fixed_fast_dt` sets the acoustic step directly. A zero or NaN acoustic estimate aborts with a diagnostic.
- **Rounding.** The ratio is rounded up to an even number when `force_stage1_single_substep` is set, and to a multiple of 6 otherwise, so stage 1 gets N/3 substeps.
- **Override.** `erf.fixed_mri_dt_ratio > 0` overrides the computed ratio (`dt_mri_ratio[level]`).

## Implicit vertical diffusion

When `erf.vert_implicit_fac[nrk] > 0`, `ERF_ImplicitPre.H` and `ERF_ImplicitPost.H` run a semi-implicit column solve for θ diffusion (`implicit_thermal_diffusion`) and u/v diffusion (`implicit_momentum_diffusion`). That relaxes the diffusive time step limit for fine vertical spacing. The explicit stress is corrected with `Tau_corr` so the surface-layer flux stays consistent. Variants exist per mesh (`Source/Diffusion/ERF_ImplicitDiff_{N,S,T}.cpp`). See [Turbulence and diffusion](../physics/turbulence-diffusion-and-pbl.md).

## Invariants and gotchas

- The scalars advected in `slow_rhs_post` must use the momenta that advanced ρ over the same stage, and the anelastic schemes must pair the scalar update with momenta from the same state. Breaking either makes scalars first-order in time or breaks uniform-scalar preservation (erf-model/ERF#4870, #4876).
- Implicit substepping needs whole vertical columns in a box. `ReadParameters` rejects `amr.no_box_split_dir = -1` with `RK3_ImplicitSubstep`.
- On anelastic levels the density is fixed (`fixed_density = 1`). Pseudo-incompressible levels evolve ρ and project β·ρu instead.
