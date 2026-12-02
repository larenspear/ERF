---
type: workflow
title: Initialization and real-data workflows
description: How ERF builds its initial state and base state. Covers the init_type branches of init_only (input sounding, WRFInput, Metgrid, NCFile, uniform/isentropic/moist hydrostatic states, HindCast), problem perturbations, nested wrfinput files and delayed nests, wrfbdy/erfbdy/wrflowinp boundary streaming, hindcast forcing, ensemble perturbations, and observation nudging.
tags: [initialization, wrfinput, metgrid, wps, input-sounding, base-state, hindcast, obs-nudging, real-data]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-a29d982dcf2854bdb65d1237
    resource: repo://Source/DataStructs/ERF_DataStruct.H
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-48e0e1870363b67471e0eb12
    resource: repo://Source/Initialization/ERF_InitFromWRFInput.cpp
  - id: openwiki-source-9b42627ecd0acdb5883e336e
    resource: repo://Source/ObsNudging/ERF_ObsNudging.H
  - id: openwiki-source-c2bea7cf1b7e304584e05e43
    resource: repo://Source/TimeIntegration/ERF_TimeStep.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Initialization and real-data workflows

Initial data is built per level in `ERF::init_only(lev, time)` (`Source/ERF.cpp`). `MakeNewLevelFromScratch` calls it during `InitFromScratch`. Restarts skip it and read the checkpoint instead (see [Output and checkpoints](../operations/io-and-diagnostics.md)). Initialization has two parts:

1. A **background and base state**, chosen by `erf.init_type`.
2. **Problem perturbations**, applied by `init_custom(lev)` through the problem's `init_custom_pert` (see [Problem setups](../problems/problem-setups-and-exec-cases.md)). They're skipped for `NCFile`.

User documentation is in `Docs/sphinx_doc/Initialization.rst`. Code lives in `Source/Initialization/` and the NetCDF readers in `Source/IO/`.

## `init_type` branches

| `erf.init_type` | Branch in `init_only` | What it does |
|---|---|---|
| `Input_Sounding` | `init_from_input_sounding` (`ERF_InitFromInputSounding.cpp`) | Reads `erf.input_sounding_file` (z, θ, q_v, u, v). With `erf.sounding_type = Ideal` (default) it integrates a hydrostatic base state like WRF's `ideal.exe`. `Isentropic`/`DryIsentropic` build constant-θ states, and `ConstantDensity` uses `initHSE`. |
| `WRFInput`, level with a file | `init_from_wrfinput` (`ERF_InitFromWRFInput.cpp`, `IO/ERF_ReadFromWRFInput.cpp`) | Reads the base state, the full state, terrain, map factors, PSFC, and land and soil fields from a `wrfinput_d0*` file. Each rank reads only its own boxes, with at most `erf.wrfinput_max_readers` (default 256) readers at once. |
| `WRFInput`, refined level without a file | Built from the coarser level | Terrain is already built. The base state is rebuilt with the same analytic-profile-plus-hydrostatic-rebalance construction as level 0, rather than interpolated, so each level is discretely hydrostatic. The state and 2D fields are interpolated. |
| `Metgrid` | `init_from_metgrid` (`ERF_InitFromMetgrid.cpp`, `IO/ERF_ReadFromMetgrid.cpp`) | Interpolates WPS `met_em` files vertically onto ERF's terrain-following grid, then rebalances. Needs at least two files in time, which supply lateral boundaries. Metgrid runs must use an erfbdy file, so `erf.write_erfbdy` defaults to true for them. With SLM, `ERF_InitLandFromMetgrid.cpp` builds the land state from each level's first file. |
| `NCFile` | `init_from_ncfile` | Reads the full state from a NetCDF file, with a zero base state |
| `Uniform`, `ConstantDensity`, `ConstantDensityLinearTheta`, `Isentropic`, `MoistBaseState`, `HindCast` | `initHSE` then `init_from_hse` | A hydrostatic background from `prob.rho_0` and `prob.T_0` (or `prob.p_inf`): constant density, constant or linear θ, dry or moist isentropic |

`WRFInput` and `Metgrid` require `terrain_type = StaticFittedMesh` and set `use_real_bcs`.

After the branch, `init_only`:

- Applies problem perturbations.
- Makes periodic duplicate faces agree (`OverrideSync`).
- Reads sponge profiles for `Input_Sponge`.
- Initializes turbulent inflow perturbations.
- Sets up immersed forcing for non-real-data cases.

Other initialization files cover related setup:

- Terrain: `ERF_InitCustomTerrain.cpp`, `init_zphys` (see [Mesh and terrain](../mesh/terrain-eb-and-immersed-boundaries.md)).
- Rayleigh damping profiles: `ERF_InitRayleigh.cpp`.
- Sponge data: `ERF_InitSponge.cpp`.
- Geostrophic wind tables: `ERF_InitGeowind.cpp`.
- Wind-farm placement: `ERF_InitWindFarm.cpp`.
- Base-state rebuild after regrid or for nests: `ERF_RebuildBaseState.cpp`, `ERF_NestedBaseState.cpp`.
- Surface fields from WRF: `ERF_WRFSurfaceFields.*`.

## Nested and delayed initial files

- **Per-level files.** `erf.nc_init_file_<lev>` may give a wrfinput file per level, and only level 0 needs one. A level with its own file can also have its own wrflowinp (`erf.nc_low_file_<lev>`).
- **Delayed nests.** A finer file with a later start time creates a **delayed nest**. `set_nest_start_times` reads the start times, measured from level 0. `timeStep` regrids from level 0 at the first coarse step that reaches a nest's start time (`any_nest_start_due`), without needing `regrid_int`.
- **Late files for existing levels.** A later file for a level that already exists adds its box, but the region is interpolated from the coarser level rather than read.
- **2D fields on refined levels.** `Interp2DArrays`, `interp_mapfac_from_coarse`, `interp_psfc_from_coarse`, and `interp_land_masks_from_coarse` fill map factors, PSFC, and land masks for refined levels without a file.

The documentation also covers vertical refinement, where the refined region goes, and per-level SST, TSK, and base state ("Nested Initialization From WRF Input Files").

## Time-dependent real-data forcing

| Data | Input | Reader | Consumer |
|---|---|---|---|
| Lateral boundaries | `erf.nc_bdy_file` (wrfbdy) or erfbdy (`erf.use_erfbdy`) | `read_and_convert_from_wrfbdy`, `read_from_erfbdy` | Relaxation zone `realbdy_compute_interior_ghost_rhs` (see [Boundary conditions](../boundaries/boundary-conditions-and-surface-layer.md)) |
| SST and skin temperature | `erf.nc_low_file` (wrflowinp), per level optional | `read_from_wrflow`, `update_sst_tsk` | Surface layer `sst_lev`, `tsk_lev` |
| Metgrid boundaries | Metgrid file sequence, converted to erfbdy at init | `IO/ERF_WriteERFBdy.cpp` | Same as wrfbdy |
| Hindcast forcing | `erf.hindcast_boundary_data_dir`, `erf.hindcast_data_interval_in_hrs` | `WeatherDataInterpolation`, `SurfaceDataInterpolation` (`Source/Utils/`) | Lateral and top sponge relaxation toward forecast data (`hindcast_lateral_sponge_*`, `hindcast_zhi_sponge_*`), and surface BCs |

`ERF::timeStep` streams the wrfbdy and wrflowinp slices lazily at level 0 and frees ones no longer needed. `Evolve` calls the hindcast interpolation each coarse step when `hindcast_lateral_forcing` or `hindcast_surface_bcs` is set.

## Ensembles

`ERF_InitForEnsemble.cpp` provides `create_random_perturbations` and `apply_gaussian_smoothing_to_perturbations` to make RMS-normalized, smoothed random perturbations per variable (ρ, θ, u, v, w, q_v, q_c, with default amplitudes in the file). It can also read binary background data for custom ensembles (`ERF_ReadCustomBinaryIC.H`).

## Observation nudging

`ObsNudging` (`Source/ObsNudging/`) relaxes u, v, and θ toward time series of measured profiles at stations (masts, lidars, profilers).

- Each station file holds a position and profile series (`ERF_ObsNudgingSeries.*`).
- The weight falls off horizontally with distance from the station and vertically outside the measured height range.
- Only the part of the local value outside `mean ± α·σ` of the measurements is relaxed (`ERF_ObsNudgingKernel.H`).
- Heights are measured above local terrain, and cells inside immersed terrain or buildings aren't nudged.

It's enabled by `solverChoice.nudging_from_observations`, created in `ERF::init_obs_nudging`, and prepared again on each new level after a regrid (`prepare_level`). Nudging toward the input sounding and toward moisture (`ERF_AddMoistNudgingTerms.cpp`) are separate source terms (see [Advection and source terms](../dycore/advection-and-source-terms.md)).

## Real-data workflows

| Path | Preprocessing | ERF `init_type` |
|---|---|---|
| WRF → ERF | WPS + `real.exe` (or `ndown.exe`) | `WRFInput` + `nc_bdy_file` (+ `nc_low_file`) |
| WPS → ERF | WPS `metgrid.exe` | `Metgrid` |
| Standalone ERF | Python tools ([erftools](https://github.com/erf-model/erftools)) | `Input_Sounding` and others |

`Exec/Tools/erfdomainadvisor.py` helps plan HRRR/WPS domains (see [Inputs and validation](../configuration/inputs-and-solver-choice.md)). Example cases: `Exec/RegTests/WPS_Test`, `Exec/RegTests/MetGrid`, `Exec/RegTests/InitFromNCFile`, and `Exec/CanonicalTests/Real_Terrain`.
