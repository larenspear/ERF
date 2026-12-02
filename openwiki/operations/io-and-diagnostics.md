---
type: operations
title: Output, checkpoints and diagnostics
description: What ERF writes and when. Covers output scheduling (writeNow with step intervals or time periods), 3D and 2D plotfile streams in AMReX or NetCDF format, subvolumes, derived plot variables, checkpoint writing and restart (including legacy-format migrations), run provenance UUIDs and job_info, integrated and 1D profile diagnostics, line, plane and station samplers, boundary-plane output, hurricane tracker output, and near-surface and sea-level-pressure diagnostics.
tags: [io, plotfiles, netcdf, checkpoint, restart, provenance, diagnostics, samplers, derived-variables]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-53829b076d758c1e630efed1
    resource: repo://Docs/sphinx_doc/Provenance.rst
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-06b706499b4628620d1f7ade
    resource: repo://Source/IO/ERF_Checkpoint.cpp
  - id: openwiki-source-adfb62e4c28b11bda368e53c
    resource: repo://Source/IO/ERF_StationSampler.cpp
  - id: openwiki-source-d2267e67a07a53512bc889c4
    resource: repo://Source/IO/ERF_WriteScalarProfiles.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Output, checkpoints and diagnostics

Output is written from two places in the driver (`Source/ERF.cpp`):

- `WriteAtIntermediateTime(step, time)` after every coarse step.
- `WriteAtFinalTime()` after the loop. It writes a final plotfile and checkpoint if the last step didn't already.

`InitData_post` writes the initial outputs. The other periodic diagnostics run from `post_timestep` (see [Time stepping](../dycore/time-stepping.md)).

## Scheduling

Every output stream has an integer step interval (`*_int`) and a time period (`*_per`). `ERF::writeNow(cur_time, nstep, int, per, dt, next_time)` decides when to write:

- With an interval (`*_int > 0`), it writes when `nstep % int == 0`, and the period is ignored.
- Otherwise, with a period, it writes once `cur_time` passes the next scheduled time (within 0.1·dt). The caller then advances the scheduled time by exactly one period, so outputs don't drift.

`is_it_time_for_action` plays the same role for diagnostics.

## Plotfiles (`Source/IO/ERF_Plotfile*.cpp`, `Docs/sphinx_doc/Plotfiles.rst`)

| Stream | Inputs | Writer |
|---|---|---|
| 3D, two independent streams | `erf.plot_file_{1,2}`, `plot_int_{1,2}`/`plot_per_{1,2}`, `plot_vars_{1,2}`, format `erf.plotfile_type_{1,2}` | `Write3DPlotFile(which, type, vars)` |
| 2D slabs, two streams | `erf.plot2d_file_*`, `plot2d_int_*`/`_per_*`, `plot2d_vars_*`, `plot2d_level_sets_*` | `Write2DPlotFile` with the `ERF_Plotfile2D*` catalog (fixed surface and column diagnostics, sampled levels, precipitation, water path, cloud optics) |
| 3D subvolumes | `erf.subvol_file`, `subvol_int`/`per`, `subvol_sampling_vars`, `erf.subvol.*` | `WriteSubvolume` |

How plotfiles are built and written:

- **Format.** Each 3D and 2D stream picks `Amrex` (default) or `Netcdf` (`PlotFileType`). NetCDF needs a NetCDF build (`ERF_NCPlotFile.*`, `ERF_NCInterface.*`).
- **Terrain.** AMReX plotfiles on terrain are written with the node heights (`WriteMultiLevelPlotfileWithTerrain`), so visualization tools can place cells.
- **Variable lists.** Lists are canonicalized and validated (`setPlotVariables`, `canonicalizePlot3DVariables`). `BuildPlot3DScratch` and `FillPlot3DVars` assemble the fields.
- **Contributions from models.** Microphysics adds its own variables (`GetPlotVarNames`/`GetPlotVar`), the land surface model writes alongside each 3D plotfile (`lsm.Plot`), and the fire and flood engines write their own plotfiles on their own schedules.
- **Interval means.** Mean and fluctuation fields over an interval (`interval_means`) are reset after each 3D batch that used them.
- **Time-averaged velocities.** Velocities averaged over time (`vel_t_avg`) are also available.

**Derived variables.** `Source/ERF_Derive.*` defines AMReX derive functions used in plotfiles and refinement tags. They include temperature (dry and moist), θ, scalars, sound speed, vorticity components, enstrophy, |u|, radar reflectivity (and its maximum), helicity, vortex stretching, precipitable water, and MUCAPE.

**Converting to NetCDF.** `erf_plt_to_nc` (`Source/Tools/ERF_PlotfileToNetCDF.cpp`, built with tools and NetCDF) converts AMReX plotfiles.

## Checkpoint and restart (`Source/IO/ERF_Checkpoint.cpp`, `Docs/sphinx_doc/Checkpoint.rst`)

- **Writing.** `ERF::WriteCheckpointFile` writes native AMReX checkpoints on `erf.check_int` or `erf.check_per` (`amr.*` spellings are also accepted and take precedence). Each checkpoint holds:
  - Per-level state, momenta, base state, terrain and metrics, and map factors.
  - Microphysics, land surface, and surface-layer arrays such as SST, TSK, and land masks.
  - Time-averaged and interval-mean accumulators.
  - The momentum-reflux impulse.
  - Coupler and engine checkpoints.
  - The run's `job_info`.
- **Restarting.** `erf.restart = <chk dir>` (or `amr.restart`) makes `InitData_post` call `ERF::restart()`, which calls `ReadCheckpointFile`. `erf.regrid_level_0_on_restart` optionally regrids level 0. `ReadVelsOnlyFromCheckpointFile` initializes only velocities from a checkpoint. `ReadCheckpointFileSurfaceLayer` restores surface-layer state.
- **Format evolution.** The code carries explicit migrations for older checkpoints:
  - `convert_legacy_surface_temperature`: SST and TSK stored as θ in older files. A `surface_temperature_contract` marker (value 2) now records that they're stored as absolute temperature, and older files are converted using the `init_type` of the run that *wrote* them.
  - `convert_legacy_precip_accumulations`.
  - `read_checkpoint_mf_if_present` for optional arrays.
- **What isn't checkpointed.** Eddy diffusivities aren't saved, so the first step after a restart doesn't let Δt grow past the checkpointed value. Spectral-bin microphysics (SBM) and time-accumulated diagnostics have their own checkpoint sections in the docs.

## Provenance and run records

`ERF_Provenance.*` (`Docs/sphinx_doc/Provenance.rst`) gives every native checkpoint and primary native plotfile a provenance block in `job_info`:

| Field | Meaning |
|---|---|
| Simulation UUID | One rooted restart family |
| Execution UUID | One ERF process |
| Artifact UUID | One output directory |
| Parent execution, source checkpoint UUID | The immediate restart edge |
| Execution lineage, restart generation | The full known ancestry, so branching restarts stay traceable without the parent directories |

Provenance is metadata only. It never changes model state. `ERF_WriteJobInfo.cpp` writes `job_info`, which records build information (`ERF_BuildDescription.cpp`, the same data as `--describe`), inputs, grids, and provenance. `ERF_NoahMPGitHash.*` records the Noah-MP version.

## Diagnostics

| Diagnostic | Inputs | Code |
|---|---|---|
| Integrated sums (mass, energy, scalars, moisture), derived sums, energy and acoustic energy | `erf.sum_interval`, `erf.sum_period` | `sum_integrated_quantities`, `sum_derived_quantities`, `sum_energy_quantities`, `sum_acoustic_energy` (`IO/ERF_WriteScalarProfiles.cpp`) |
| Horizontally averaged 1D profiles (means, fluxes, stresses, SFS terms) | `erf.profile_int`, `erf.destag_profiles` | `write_1D_profiles`, `write_1D_profiles_stag`, `derive_diag_profiles*` (`IO/ERF_Write1DProfiles*.cpp`) |
| Line and plane samplers | `erf.line_sampling_*`, `erf.plane_sampling_*` | `LineSampler`, `PlaneSampler` (`IO/ERF_SampleData.H`) |
| Station time series at geographic points | `erf.station_names` plus per-station inputs | `StationSampler` (`IO/ERF_StationSampler.*`), buffered (`station_buffer_steps`) and flushed at the end of `Evolve` |
| Boundary planes for later inflow | `erf.output_bndry_planes` | `WriteBndryPlanes` (see [Boundary conditions](../boundaries/boundary-conditions-and-surface-layer.md)) |
| Hurricane eye, maximum wind, minimum pressure, surface fluxes | hurricane eye-tracker inputs (`solverChoice.io_hurricane_eye_tracker`) | `IO/ERF_TrackerOutput.cpp`, `Utils/ERF_HurricaneDiagnostics.cpp` |
| Near-surface (2 m and 10 m) fields, sea-level pressure, surface fluxes | 2D plot variables | `Source/Diagnostics/ERF_NearSurfaceDiagnostics.*`, `ERF_SeaLevelPressure.*`, `ERF_SurfaceFluxDiagnostics.H` |
| Max pressure gradient and buoyancy-gradp balance checks | debug and diagnostic flags | `Source/ERF_Diagnostics.cpp` |
| Radiation data log | `rad_datalog_int` | Radiation models |
| Microphysics and SBM budget checks | model inputs | `micro->Diagnostics`, `sbm_check_budget` |

Console messages and usage text come from `IO/ERF_ConsoleIO.cpp`.

## Testing hooks

Regression tests compare the final plotfile against gold files with AMReX `fcompare`. Several checker tests read plotfiles with `Exec/Tools/erf_plotfile.py` or parse `sum_*` and profile logs (see [Testing](../testing/regression-and-unit-tests.md)).
