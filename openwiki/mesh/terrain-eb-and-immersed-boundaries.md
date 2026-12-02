---
type: subsystem
title: Mesh types, terrain, embedded boundaries and immersed forcing
description: How ERF represents the lower boundary and the vertical grid. Covers ConstantDz, StretchedDz and VariableDz meshes, z-level and stretching inputs, terrain-following coordinates (BTF, STF, Sullivan) built from a terrain surface, moving terrain, embedded-boundary (EB) cut cells with redistribution, STL buildings, and immersed forcing for terrain and buildings, plus how each choice changes advection, diffusion, substepping and Poisson solver paths.
tags: [mesh, terrain, terrain-following, eb, embedded-boundary, immersed-forcing, buildings, stretched-grid, metrics]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-b592e9dbe5244cdde15aa4ac
    resource: repo://Source/DataStructs/ERF_AdvStruct.H
  - id: openwiki-source-a29d982dcf2854bdb65d1237
    resource: repo://Source/DataStructs/ERF_DataStruct.H
  - id: openwiki-source-7866ec5ae4f55c6ceff7b292
    resource: repo://Source/EB/ERF_EBInit.cpp
  - id: openwiki-source-aecad9b145d96da2aeb54c7f
    resource: repo://Source/ERF_MakeNewArrays.cpp
  - id: openwiki-source-d939aef1a01c8e171f8cdf70
    resource: repo://Source/ERF_ProbCommon.H
  - id: openwiki-source-f148223c220e0ddf12b57c29
    resource: repo://Source/Utils/ERF_TerrainMetrics.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Mesh types, terrain, embedded boundaries and immersed forcing

ERF uses an Arakawa C-grid (`Docs/sphinx_doc/Meshing.rst`). How the bottom boundary and vertical spacing are represented is set by **`erf.terrain_type`**, and optionally **`erf.buildings_type`**. Together they fix the derived **`SolverChoice::mesh_type`**. Almost every dycore kernel branches on these two values.

## The three mesh types

| `mesh_type` | When | Geometry arrays |
|---|---|---|
| `ConstantDz` | No terrain, no stretching | `z_phys_nd` is flat. Kernels use `dx` directly. |
| `StretchedDz` | Flat bottom with variable dz, from `erf.grid_stretching_ratio` with `erf.initial_dz`, or from explicit `erf.terrain_z_levels` | `zlevels_stag[lev]`, `stretched_dz_h/d[lev]` |
| `VariableDz` | Terrain-fitted (`StaticFittedMesh` or `MovingFittedMesh`) | Full 3D `z_phys_nd`, `z_phys_cc`, `detJ_cc`, `ax/ay/az` |

`SolverChoice::init_params` derives `mesh_type`:

- `StaticFittedMesh` and `MovingFittedMesh` give `VariableDz`.
- Stretching or z-levels on a flat mesh give `StretchedDz`. Giving `terrain_z_levels` with `terrain_type = None` also sets `StaticFittedMesh`.
- The stretched levels start at `geometry.prob_lo[2]`. `erf.zsurface` is rejected.
- `ERF_InitZLevels.cpp` builds the staggered levels.

## Terrain-following coordinates

With `terrain_type = StaticFittedMesh` or `MovingFittedMesh`, the vertical coordinate follows the ground and flattens toward the top.

1. **Terrain surface.** `ERF::fill_terrain_surface(lev, z_phys, time)` (`Source/ERF_MakeNewArrays.cpp`) fills the k=0 node heights by calling `prob->init_terrain_surface(...)` (`Source/ERF_ProbCommon.H`). Sources, in priority order:
   1. A NetCDF terrain file (`erf.terrain_file_name_nc`).
   2. A text file (`erf.terrain_file_name`) or a USGS file (`erf.terrain_file_name_USGS`).
   3. The problem's analytic `init_my_custom_terrain`, for example Witch of Agnesi or a hemisphere (`Source/Initialization/ERF_InitCustomTerrain.cpp`, `Prob/`).
   4. WRF input files, which provide terrain directly.

   `ERF_TerrainFileChecks.*` validates terrain files. `ERF::WarnSteepTerrainAtOpenFaces` warns about steep slopes next to open lateral faces.
2. **Coordinate surfaces.** `make_terrain_fitted_coords` (`Source/Utils/ERF_TerrainMetrics.cpp`) builds the 3D node heights from the surface and the nominal levels. `erf.terrain_smoothing` picks:
   - 0, BTF (default): basic terrain-following, with terrain influence decaying linearly.
   - 1, STF: smoothed terrain-following, with small scales removed with height.
   - 2, Sullivan: influence decaying with the cube of height.

   With smoothing 1 or 2, fine levels need `erf.amr_terrain_refinement = interpolate | transform` (`init_fine_terrain_grid`). `transform` is required for multilevel WRFInput runs.
3. **Metrics.** `make_J`, `make_areas`, and `make_zcc` compute `detJ_cc`, the face areas, and `z_phys_cc`. `update_terrain_arrays` and `make_metrics_from_finest` keep levels consistent, and `average_down_detJ` makes covered coarse cells match.

On a terrain-fitted mesh:

- The momentum advection, diffusion, and acoustic-substep kernels switch to their `_T` variants, which use Ω, the contravariant vertical momentum.
- The pressure gradient uses `erf.gradp_type` (`ChainRule` or `HydrostaticHybrid`).
- The projection uses the terrain Poisson solver (see [Projection](../dycore/projection-and-linear-solvers.md)).
- `erf.implicit_terrain_metric` can treat the metric cross-terms implicitly in diffusion.

Real-data runs (`WRFInput`/`Metgrid`) require `StaticFittedMesh`.

### Moving terrain

`MovingFittedMesh` re-evaluates the terrain each stage from the problem's time-dependent terrain function. It keeps `z_phys_nd_src`/`_new`, `detJ_cc_src`/`_new`, and `ax/ay/az_src`, plus the mesh velocity `z_t_rk`. It uses `erf_substep_MT` for the acoustic substeps and `physbcs_base_new` for the base state on the new mesh. `MovingFittedMesh` isn't allowed with `max_level > 0`. Example: `Exec/RegTests/MovingTerrain`.

## Embedded boundaries (`terrain_type = EB`)

The ground or obstacles are represented as AMReX EB cut cells on a flat or stretched mesh:

- **Building the geometry.** `ERF::initializeEB` (`Source/EB/ERF_EBInit.cpp`) builds it from `eb2.geometry`. `terrain` (the default) builds an implicit function from the problem's terrain surface (`ERF_EBIFTerrain.H`). STL buildings (`erf.buildings_stl_file`, scale, center, reverse-normal; `ERF_EBIFBuildings.H`) can combine with terrain or stand alone (`erf.buildings_only`). AMReX built-in shapes like `plane` and `box` also work.
- **Per-level data.** `eb_` (`ERF_EB.H`) holds the factory and the cut-cell data (`ERF_EBCutCell.*`, `ERF_EBAux.*`). State and momenta are defined with `EBFactory(lev)`, and the ghost-cell count is always 4.
- **Operators.** Advection and diffusion use EB versions: `EBAdvectionSrcFor*`, `ERF_EBSlopes.H`, `DiffusionSrcFor*_EB`, and `ComputeStrain/Stress_EB`. State redistribution (`ERF_EBRedistribute.*`) stabilizes small cut cells and enters as a change to each stage's RHS.
- **Surface layer.** The surface layer has an EB variant (`ERF_EBMOSTStress.H`, `impose_SurfaceLayer_bcs_EB`).
- **Projection.** EB MLMG (`solve_with_EB_mlmg`).
- **Output.** `WriteMyEBSurface` writes the surface for visualization (`EBToPVD`).

Examples: `Exec/RegTests/EB_Poiseuille`, `EB_SquareCylinder`.

## Immersed forcing (`terrain_type = ImmersedForcing`, `buildings_type = ImmersedForcing`)

Immersed forcing keeps a simple Cartesian or stretched mesh and represents terrain or buildings with **volume-fraction-weighted forcing** rather than cut-cell operators:

- **Blanking.** `make_terrain_blanking` (`Source/ERF_MakeNewArrays.cpp`) builds `terrain_blanking` and its face versions from the EB volume fractions of the same geometry. Small fractions are clipped at `eb2.small_volfrac`. `if_snap_partial_cells` snaps partial cells.
- **Forcing.** `ERF_ImmersedForcing.*` (`Source/SourceTerms/`) adds drag that drives blanked cells toward a target. It's included in `make_sources` and `make_mom_sources`, and optionally in the fast substep (`immersed_forcing_fast`).
  - Momentum drag (`erf.if_Cd_momentum`) and scalar relaxation (`erf.if_Cd_scalar`). Defaults are 50 and 5 when any level is anelastic or pseudo-incompressible, where Δt is larger and the forcing isn't substepped. Otherwise they're 500 and 50, and the forcing runs in the acoustic substep.
  - `erf.if_implicit_drag` folds the drag into the projection with σ (`make_if_projection_sigma`, `solve_with_if_gmres/mlmg`).
  - A MOST-based wall model for the first fluid cell (`if_use_most`, `if_z0`, `if_Olen`, `if_stability_correction`, surface heat and moisture flux or temperature). `erf.if_wall_form = legacy | fraction_stress` selects the wall law. The fraction-stress form uses `ib_wall_face13/23/33`, `ib_wall_hfx/qfx`, and `ib_wall_ktarget`.
- **Buildings.** `ERF_ImmersedBuildingMasks.H`. Building surface energy balance is in `Source/ImmersedBoundarySEB/` (see [Land surface and SEB](../physics/land-surface-and-surface-energy-balance.md)).
- **Wall distance.** For RANS, it comes from a Poisson solve (`poisson_wall_dist`).
- **AMR.** `erf.if_average_down = fluid_mass` weights average-down by fluid mass.
- **Restrictions.** EB terrain can't be combined with immersed-forcing buildings, and immersed-forcing terrain and buildings have their own rules (`SolverChoice::init_params`).

Examples: `Exec/RegTests/ImmersedForcingTest`, `Terrain2d_Cylinder`, `Terrain3d_Hemisphere`, `BellForest`.

## Thin immersed bodies

`erf.zero_xflux_faces`, `zero_yflux_faces`, and `zero_zflux_faces` (read by `AdvChoice`, which sets `have_zero_flux_faces`) mark faces with zero flux (thin walls or plates):

- Sources come from `ERF_AddThinBodySources.cpp`.
- The projection uses `project_velocity_tb` (`ERF_PoissonSolve_tb.cpp`).
- Wall distance comes from `ERF_ThinBodyWallDist.cpp`.

Refinement isn't supported with thin bodies, and that's asserted in `InitData_post`.

## Choosing a representation

| Need | Use |
|---|---|
| Smooth real terrain, real-data BCs | `StaticFittedMesh` |
| Steep terrain or obstacles where fitted coordinates distort | `EB` or `ImmersedForcing` |
| Urban buildings on a simple mesh | `buildings_type = ImmersedForcing` (or EB with an STL) |
| Prescribed moving ground | `MovingFittedMesh` (single level) |
