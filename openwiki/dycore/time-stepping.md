---
type: workflow
title: Time stepping across levels
description: The control flow of one ERF time step. Covers Evolve's coarse-step loop, ComputeDt's CFL, change_max, stop_time and fixed-dt logic, recursive timeStep with regridding, boundary-file streaming and fine-level subcycling, the physics ordering inside ERF::Advance, and post_timestep's reflux, average-down, momentum reflux and periodic diagnostics.
tags: [time-stepping, evolve, timestep, advance, subcycling, amr, reflux, cfl]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-aec6d44fb9abe18e22d31454
    resource: repo://Source/TimeIntegration/ERF_Advance.cpp
  - id: openwiki-source-39011c4dbdda5c877f5b94ab
    resource: repo://Source/TimeIntegration/ERF_ComputeTimestep.cpp
  - id: openwiki-source-3159a07b049b035cc096da20
    resource: repo://Source/TimeIntegration/ERF_MomentumReflux.cpp
  - id: openwiki-source-c2bea7cf1b7e304584e05e43
    resource: repo://Source/TimeIntegration/ERF_TimeStep.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Time stepping across levels

ERF advances the AMR hierarchy with **recursive subcycling in time**. Each finer level takes `nsubsteps[lev]` steps per coarser step. The call chain is:

```
ERF::Evolve                         (Source/ERF.cpp)
 └─ per coarse step:
    ComputeDt(step, time)           (TimeIntegration/ERF_ComputeTimestep.cpp)
    timeStep(0, time, 1)            (TimeIntegration/ERF_TimeStep.cpp)
     ├─ stream real-data bdy/low slices (level 0)
     ├─ FillPatch, maybe regrid
     ├─ Advance(lev, time, dt[lev], ...)   (TimeIntegration/ERF_Advance.cpp)
     └─ for i in 1..nsubsteps[lev+1]: timeStep(lev+1, ...)
    post_timestep(step, time, dt0)  (Source/ERF.cpp)
    WriteAtIntermediateTime(...)
```

## `Evolve`

`ERF::Evolve` loops from `istep[0]` while `step < max_step` and `start_time + cur_time < stop_time`. Time is tracked in `double` even in single-precision builds, to avoid drift. On each coarse step it:

1. Prints the date and time when `use_datetime` is set.
2. Calls `ComputeDt`.
3. With `erf.input_bndry_planes`, reads the boundary planes that cover this step.
4. With particles, initializes tracers if their start time has passed.
5. With `init_type = HindCast`, interpolates lateral and surface forcing (`WeatherDataInterpolation`, `SurfaceDataInterpolation`).
6. Calls `timeStep(0, cur_time, 1)`.
7. With dust, advances the dust model.
8. Updates `t_new[0]` and optionally checks for NaNs (`erf.check_for_nans`).
9. Calls `post_timestep` and `WriteAtIntermediateTime`.

After the loop it calls `WriteAtFinalTime`, finalizes any structure model, and flushes station output. Fire and flood couplers write their initial output before the loop.

## `ComputeDt`

- **Per-level estimate.** `estTimeStep(lev, dt_mri_ratio[lev], ...)` estimates the per-level Δt from `erf.cfl` (default 0.8), using the advective and acoustic speeds that apply to the level's compressibility. It also returns the acoustic substep ratio (see [MRI integrator](mri-integrator-and-acoustic-substepping.md)).
- **Diffusive limit.** With `erf.diffusive_dt_limit`, the explicit diffusive limit `diffusive_cfl / rate` also bounds Δt. On the first step after a restart, Δt doesn't grow past the checkpointed value, because eddy diffusivities aren't checkpointed.
- **Fixed Δt.** With `erf.fixed_dt`, `CheckFixedDtCFLLimit` lowers a fixed Δt that exceeds the CFL limit on grids it hasn't checked before, unless `erf.fixed_dt_cfl_limit = false`. `CheckFixedDtHardLimits` enforces limits that apply regardless of the CFL setting.
- **Combining levels.** Level 0's Δt is the minimum over levels of `n_factor·dt_tmp[lev]`, where `n_factor` is the product of `nsubsteps`. Each level is also limited to growing by at most `erf.change_max` (default 1.1) per step. Step 0 is multiplied by `erf.init_shrink`.
- **Stop time.** The step is clamped so the run lands exactly on `stop_time`, except for round-off-sized partial steps.
- **Finer levels.** `dt[lev] = dt[lev-1] / nsubsteps[lev]`. By default `nsubsteps[lev]` is the refinement ratio, and `erf.dt_ref_ratio` (one value or one per level) overrides it. `fixed_dt` and `fixed_fast_dt` are divided down the same way.
- **Diagnostics.** With `erf.diffusive_dt_check`, the diffusive Fourier number is reported, and a warning repeats only when the number grows by half.

## `timeStep(lev, time, iteration)`

1. **Level 0 with NetCDF.** Streams the wrfbdy/erfbdy slices this step needs and frees old ones. It also streams wrflowinp SST and TSK slices (`nc_low_file`), passes them down to finer levels (from their own low file or by interpolation), and updates the surface layer's pointers. See [Boundary conditions](../boundaries/boundary-conditions-and-surface-layer.md).
2. **FillPatch.** Fills the level's new state before deciding whether to regrid: `FillPatchCrseLevel` on level 0, and `FillPatchFineLevel` on intermediate levels.
3. **Regrid.** This happens if `regrid_int > 0` and `istep[lev] % regrid_int == 0`, or, on level 0, when a delayed nest from an init file reaches its start time (`any_nest_start_due`).
   - `regrid(lev, time)` regenerates every level above `lev`. A nest that's due regrids from level 0 so it isn't clipped by its parent.
   - After a regrid, Lagrangian particles are redistributed, split at refinement, and merged at derefinement.
   - `dt` is set for new levels, and the fixed-Δt CFL and variable-β_s checks rerun.
   - Observation nudging is re-prepared on new levels.
4. **Advance.** Sets `t_old`/`t_new` and calls `Advance(lev, time, dt[lev], istep[lev], nsubsteps[lev])`. Spectral-bin microphysics (SBM) brackets this with its AMR flux-register interval checks.
5. **Recursion.** If `lev < finest_level`, calls `timeStep(lev+1, time + (i-1)·dt[lev+1], i)` `nsubsteps[lev+1]` times, then sets `t_new[lev+1] = t_new[lev]` and synchronizes the fire and flood coupler times.

See [AMR, refinement and FillPatch](../mesh/amr-refinement-and-fillpatch.md) for regrid details.

## `Advance(lev, time, dt_lev, iteration, ncycle)`: physics ordering

`ERF::Advance` runs these steps for one level over one of its steps:

1. **Swap old and new.** `std::swap(vars_old[lev], vars_new[lev])`. SBM lifecycle checks run here too.
2. **Building-face SEB.** Immersed-boundary building surface energy balance, when it doesn't need this step's radiation. The force-restore hydrology also records the precipitation accumulation at the start of the step.
3. **FillPatch the old state** on fine levels. Level 0 was filled in `timeStep`.
4. **Turbulent inflow perturbation.** Update it; `direct` and CPM types change ρθ or w directly and then refill ghost cells.
5. **Velocities to momenta.** Convert to `rU_old`, `rV_old`, and `rW_old`.
6. **Surface layer.** `m_SurfaceLayer[...]->update_fluxes(...)` with the old state.
7. **Wind farm.** `advance_windfarm` computes turbine sources from the old state.
8. **Structure model.** `advance_structure_model`, when moving bodies are built in. Its coarse-level restriction is held over the step.
9. **Radiation.** `advance_radiation(lev, S_old, dt)` computes heating rates from the old state. Building SEB runs after it when it uses the two-stream sweep.
10. **SHOC.** If enabled, updates the old state before the dycore and refills ghost cells.
11. **Dycore.** Optional NaN and low-temperature checks, then `advance_dycore(lev, state_old, state_new, ...)` (see [MRI integrator](mri-integrator-and-acoustic-substepping.md)), then the same checks after.
12. **Microphysics.** `advance_microphysics(lev, S_new, dt, ...)`, after refreshing `S_new`'s ghost cells.
13. **Land surface.** `advance_lsm(lev, S_new, U_new, V_new, ...)`, then `advance_urban(...)`, then the land and urban weighted averages.
14. **Particles.** Advance particles and tracers.
15. **Domain BCs and coarse registers.** Impose domain BCs on the new state. If `lev < finest_level`, register coarse old and new data for the fine level's time interpolation (`FPr_*` fill patchers, `RegisterCoarse*`).
16. **Time averages.** Update time-averaged velocities if requested, and make periodic duplicate faces agree.
17. **Couplers.** Advance the fire coupler on its anchor level, using the wind before or after the dycore depending on the coupling mode, and k=0 temperature and humidity. Advance the flood coupler with the post-dycore wind and precipitation.
18. **Force-restore SEB.** Finish the hydrology step, then run the post-dycore two-stream or force-restore surface update.

The ordering is meaningful: radiation and SHOC see the start-of-step state, microphysics sees the post-dycore state, and the land surface sees post-microphysics precipitation. Changes to this order alter coupling semantics and regression answers.

## `post_timestep(nstep, time, dt0)`

`ERF::post_timestep` runs once per coarse step, after every level has finished its subcycles:

- **Microphysics.** Updates the diagnostic state for non-moist q-state species, then runs microphysics diagnostics.
- **Two-way coupling** (`erf.coupling_type = TwoWay`). From the finest level down:
  - **Reflux** cell-centered quantities from `advflux_reg`. The reflux starts at ρθ on compressible and anelastic levels, and at ρ on pseudo-incompressible levels. The correction is applied to ρS·detJ/m², and only where it's nonzero.
  - **Average down** the fine solution (`AverageDownTo`).
  - **Momentum reflux** for the pressure impulse on coarse-fine faces normal to the momentum (`momentum_reflux`, `ERF_MomentumReflux.cpp`). `erf.momentum_reflux` defaults to true, but it only acts for two-way coupling with fully compressible levels on flat (`ConstantDz`/`StretchedDz`) meshes without EB. Elsewhere it's off, and forcing it on where it isn't implemented stops the run.
  - **Average down** surface precipitation accumulators and the two-stream or force-restore surface state, only off levels whose balance actually ran.
- **One-way coupling** leaves coarse levels uncorrected.
- **Periodic diagnostics.** These include:
  - Integrated, derived, energy, and acoustic-energy sums (`sum_interval`/`sum_per`).
  - Perturbation diagnostics.
  - 1D profiles (`profile_int`).
  - The radiation data log.
  - Boundary-plane output.
  - Moving-terrain height update.
  - Line, plane, and station samplers.
  - The hurricane eye tracker.
  - SBM budget checks.

Output scheduling is covered in [Output, checkpoints and diagnostics](../operations/io-and-diagnostics.md).
