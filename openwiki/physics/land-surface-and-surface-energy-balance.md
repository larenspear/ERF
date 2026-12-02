---
type: subsystem
title: Land surface models and surface energy balance
description: How ERF represents the ground and building surfaces. Covers the LandSurface per-level wrapper and its models (SLM, Noah-MP, Null), advance_lsm and precipitation hand-off from microphysics, the force-restore surface energy balance with hydrology and snow driven by radiation, the immersed-boundary building surface energy balance (IBSEB), the urban model hook, and how all of these feed the surface layer's skin temperature, moisture and fluxes.
tags: [land-surface, lsm, slm, noahmp, surface-energy-balance, force-restore, ibseb, urban, precipitation]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-d0a21a9a0c64d08bb3736c70
    resource: repo://Docs/sphinx_doc/CouplingToNoahMP.rst
  - id: openwiki-source-10a2d147a16dc9c322bf646f
    resource: repo://Source/ERF.H
  - id: openwiki-source-0558e4d8034b841adf8da7ac
    resource: repo://Source/ImmersedBoundarySEB/ERF_IBFaceSet.H
  - id: openwiki-source-8575eaaab6997cc3cf93417a
    resource: repo://Source/LandSurfaceModel/ERF_LandSurface.H
  - id: openwiki-source-225f8ed16e723852dce6ded6
    resource: repo://Source/LandSurfaceModel/ForceRestore/ERF_ForceRestoreLand.H
  - id: openwiki-source-4bf36473a1725a76a6995d87
    resource: repo://Source/LandSurfaceModel/Null/ERF_NullSurf.H
  - id: openwiki-source-aec6d44fb9abe18e22d31454
    resource: repo://Source/TimeIntegration/ERF_Advance.cpp
  - id: openwiki-source-ae09c6ac8a26540d88786253
    resource: repo://Source/TimeIntegration/ERF_AdvanceLSM.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Land surface models and surface energy balance

ERF has three ways to evolve a lower surface. All three meet at the [surface layer](../boundaries/boundary-conditions-and-surface-layer.md), which turns surface temperature, moisture, and roughness into fluxes for the atmosphere:

1. A **land surface model** (`erf.land_surface_model`): SLM, Noah-MP, or none.
2. The **force-restore surface energy balance (SEB)**, driven by radiation (`erf.radiation.seb_*`), with optional hydrology and snow.
3. The **immersed-boundary building SEB** (`erf.ibseb.*`) for the faces of resolved buildings.

`Docs/sphinx_doc/SLM.rst`, `CouplingToNoahMP.rst`, and the force-restore comparison section `sec:ForceRestoreVsSLMNoahMP` document the physics.

## `LandSurface` wrapper (`Source/LandSurfaceModel/ERF_LandSurface.H`)

`ERF::lsm` is a `LandSurface` holding one model object per level (`m_lsm_model[lev]`). `SetModel<NewSurfModel>()` installs the model type chosen by `lsm_type`. The wrapper forwards a fixed interface:

- `Define`, `Init`, `Advance`/`Advance_With_State`.
- `Update_Lsm_Vars_Lev` (copy the atmospheric state into the model).
- `set_LSM_precip_input`, `set_LSM_terrain_inputs` (TSK, land mask).
- Getters for surface fluxes and variables (`Get_Data_Ptr`, `Get_Flux_Ptr`, and so on), used by the surface layer and by plotfiles.
- Checkpoint and restart, and `Plot`.

`Null/ERF_NullSurf.H` is the base class. Every hook is a virtual no-op, so a model overrides only what it needs. `ERF_LSM_Types.H` and `ERF_TypedInterp.H` hold shared types and interpolation of land fields between levels. `ERF::make_lsm_at_level` (`Source/ERF_MakeNewLevel.cpp`) builds the per-level model when a level is created or regridded.

### `advance_lsm(lev, S_new, U_new, V_new, time, dt)` (`Source/TimeIntegration/ERF_AdvanceLSM.cpp`)

`ERF::Advance` calls this after microphysics:

1. Copies the post-microphysics state into the model (`Update_Lsm_Vars_Lev`).
2. **SLM precipitation.** Differences the microphysics' cumulative surface precipitation accumulators into an interval rate (`update_slm_precipitation`). It uses the scheme's total accumulator if there is one and liquid rain otherwise, never frozen species.
3. **Noah-MP precipitation.** Hands Noah-MP the typed accumulators with their native-to-kg/m² factors, so it can form rain, snow, and graupel inputs itself.
4. Passes TSK and land-mask slices.
5. Advances the model.

The model's fluxes and skin values are then read by the surface layer on the next step.

## Models

| `erf.land_surface_model` | Directory | Notes |
|---|---|---|
| `None` | `Null/` | No land model. The surface layer uses SST/TSK, a prescribed temperature, or flux. |
| `SLM` | `SLM/` | Simplified Land Model (Lee and Khairoutdinov 2015), with ERF updates adapted from Noah-MP and gSAM-SLM. Uses the `slm.*` inputs. Soil layers come from `slm.nsoil`/`slm.soil_dz`, or from WRFInput (`DZS`) or metgrid (the Noah layers), and must match if both are given. Can initialize from input, WRFInput, or metgrid (`ERF_InitLandFromMetgrid.cpp`). `ERF_SLM_DefaultParams.H` holds the vegetation and soil tables. |
| `NOAHMP` | `Noah-MP/` (C++ driver) plus `Submodules/Noah-MP` (Fortran) | Needs a NetCDF build with parallel I/O, and `ERF_ENABLE_NOAHMP`/`USE_NOAHMP`. Reads `namelist.erf`, `NoahmpTable.TBL`, and a wrfinput-format land setup file per level (up to three levels) from the run directory, whatever the atmospheric `init_type`. `ERF_NOAHMP_LevelDriver.H`, `_Advance.cpp`, `_Init.cpp`, `_IO.cpp`, and `_Precip.cpp` implement the coupling. A Fortran `STOP` inside Noah-MP is reported as a failure by `main()`'s exit trap. |

## Force-restore SEB (`Source/LandSurfaceModel/ForceRestore/`)

`ERF::force_restore_land` (`ForceRestoreLand`) is a ground model integrated with the radiation:

- **When it's active.** It's on when `erf.radiation.seb_enable` is set, usually with `radiation_model = TwoStream`. When it's off, every method is a no-op.
- **Forcing.** The radiation model writes the net shortwave and longwave absorbed at the ground (`sw_net_field()`, `lw_net_field()`). It reads back albedo, emissivity, and skin temperature as its lower boundary.
- **Lifecycle per step.** `fill_forcing` runs before the dycore, and `residual` and `step(dt)` run after it, in the post-dycore section of `Advance`. With hydrology, `hydrology_begin_step` and `hydrology_end_step` bracket each step to get that step's rain from the microphysics accumulators (`erf.radiation.seb_precipitation_source = microphysics`).
- **Components.** Hydrology state (`ERF_ForceRestoreHydrology*`), snow (`ERF_ForceRestoreSnow*`), turbulent fluxes (`ERF_SEBTurbulentFlux.*`), and initialization of skin temperature, deep soil temperature, and soil moisture from files (`ERF_SEBSkinInit`, `ERF_SEBSoilInit`; `ERF::init_seb_*_from_file`).
- **Surface maps.** Albedo, emissivity, roughness, type, and land-mask maps (`ERF_SEBSurfaceMaps`, `ERF_SEBTypeMaps`, `ERF_SEBLandMask`). It reuses the Noah-MP soil and vegetation tables (`ERF_NoahMPSoilTable.H`, `ERF_NoahMPVegetationTable.H`).
- **AMR.** `ERF_SEBLandAverageDown.H`, `ERF_SEBLandFill.H`, and `ERF_SEBNestForcing.H` keep levels consistent. With two-way coupling, `post_timestep` averages the fine surface state down, but only from levels whose balance actually ran (`seb_balance_runs`). The coarse value is the mean of the fine temperatures.
- **Surface layer.** With `erf.radiation.seb_surface_layer_uses_skin`, the surface layer takes its land surface temperature from this skin. `ERF::check_seb_surface_layer` validates the combination at startup.

## Immersed-boundary building SEB (`Source/ImmersedBoundarySEB/`)

For buildings represented by immersed forcing (see [Mesh and terrain](../mesh/terrain-eb-and-immersed-boundaries.md)):

- **Faces.** `IBFaceSet` (`ERF_IBFaceSet.*`) lists every wall and roof face per level: the face between a fluid cell (`terrain_blanking < 0.5`) and a solid cell. Each face is identified by its fluid cell, direction, and side. Atmospheric inputs are read in the fluid cell, and the wall heat flux is deposited there.
- **Balance.** `ERF_IBSEB.cpp` and `ERF_IBSEBBalance.H` solve a surface energy balance per face, with a slab conduction model (`ERF_IBSEBSlab.H`), materials (`ERF_IBSEBMaterials.*`), a wall function (`ERF_IBSEBWallFunction.H`), and solar geometry (`ERF_IBSEBSolar.H`).
- **Radiation.** Sky view and shadowing, or the two-stream sweep (`erf.ibseb.radiation = two_stream`, `two_stream_buildings`).
- **Scheduling.** `ERF::Advance` runs the balance at the start of the step. When it uses the two-stream radiation, it runs right after `advance_radiation` instead (`ibseb_after_radiation()`). Parameters are in `IBSEBParams` (`erf.ibseb.*`).

The Python checks `Tests/check_ibseb_*.py` cover sky view, shadows, refined levels, and two-stream buildings, roofs, and sun.

## Urban model hook (`Source/UrbanModel/`)

`Urban` is a per-level wrapper like `LandSurface`. Only `Null` exists today (`UrbanType::None`). `advance_urban` is called unconditionally after `advance_lsm` and returns early when there's no model. After both have run, ERF updates the weighted average of land and urban surface fields.

## Interactions

- **Microphysics → land.** Surface precipitation accumulators (`Get_Surface_Precip_Accumulation_Ptrs`, `ERF_SurfacePrecipitation.H`).
- **Radiation ↔ land.** Net fluxes in, and albedo, emissivity, and skin out (see [Radiation](radiation.md)).
- **Land → surface layer.** Skin temperature and moisture, fluxes, and roughness (`compute_sfc_params_from_lsm_fluxes`, `get_lsm_tsurf`).
- **Real data.** Land masks, land and soil types, and soil fields from WRFInput or metgrid (`ERF_WRFSurfaceFields.*`). Refined levels without a file interpolate them from the parent (`interp_land_masks_from_coarse`).
