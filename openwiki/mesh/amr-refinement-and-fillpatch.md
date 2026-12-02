---
type: subsystem
title: AMR, refinement criteria, nesting and FillPatch
description: How ERF creates, tags and regrids AMR levels and keeps them consistent. Covers AmrCore hooks (MakeNewLevelFromScratch/FromCoarse, RemakeLevel, ClearLevel), static, moving and dynamic refinement indicators, the hurricane tracker, delayed nests, FillPatch for coarse, fine and intermediate stages, the ERFFillPatcher coarse-fine relaxation zone, coarse-fine flux history, average-down, refluxing and momentum reflux.
tags: [amr, refinement, tagging, regrid, fillpatch, average-down, reflux, nesting, subcycling]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-437501ae3e4391ae98dfb78c
    resource: repo://Docs/sphinx_doc/MeshRefinement.rst
  - id: openwiki-source-135088964234269e8429aa91
    resource: repo://Source/ERF_MakeNewLevel.cpp
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-b5cd5dcab5c6573223ae2384
    resource: repo://Source/Refinement/ERF_RefineBox.cpp
  - id: openwiki-source-ebf5bf9958eb60d8e3428b62
    resource: repo://Source/Refinement/ERF_RefineHurricane.cpp
  - id: openwiki-source-8887e402107b7b5fddf6ec96
    resource: repo://Source/Refinement/ERF_Tagging.cpp
  - id: openwiki-source-ae997cd8c181ae8e62ef0325
    resource: repo://Source/Utils/ERF_AverageDown.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# AMR, refinement criteria, nesting and FillPatch

ERF uses AMReX block-structured AMR with **two-way coupling** and **subcycling in time**. The coarse level supplies boundary data to the fine level, and the fine solution is averaged down and refluxed. `Docs/sphinx_doc/MeshRefinement.rst` is the user guide. This page maps it onto the code.

## Level lifecycle

AMReX's `AmrCore` drives level creation, and `ERF` overrides the hooks in `Source/ERF_MakeNewLevel.cpp`:

| Hook | Called from | What ERF does |
|---|---|---|
| `MakeNewLevelFromScratch(lev, time, ba, dm)` | `InitFromScratch` → `MakeNewGrids` (fresh start), restart | Allocates every per-level array (`init_stuff`, see [State and data layout](../architecture/state-and-data-layout.md)), builds the terrain (`init_zphys`), makes BC functors and the land surface model, then calls `init_only` to fill data |
| `MakeNewLevelFromCoarse(lev, time, ba, dm)` | `regrid`, adding a level | Allocates, then fills by interpolation from the coarse level (`FillCoarsePatch`), and rebuilds the base state so it's discretely hydrostatic |
| `RemakeLevel(lev, time, ba, dm)` | `regrid`, existing level | Copies old data where the grids overlap and interpolates elsewhere, carrying time-average running sums |
| `ClearLevel(lev)` | `regrid` / dtor | Frees the level |
| `ErrorEst(lev, tags, time, ngrow)` | `regrid` | Tags cells (`Source/Refinement/ERF_Tagging.cpp`) |

After a regrid, `timeStep` redistributes particles, sets Δt for new levels, and rechecks fixed-Δt and variable-β_s limits (see [Time stepping](../dycore/time-stepping.md)). Grids are never split vertically by default (`amr.no_box_split_dir = 2`), and `amr.n_proper = 2`.

## Refinement indicators (`erf.refinement_indicators`)

Each named indicator becomes a `RefinementCriterion` (`Source/Refinement/ERF_RefinementCriterion.H`) and is evaluated in `ErrorEst`:

- **Static boxes.** `erf.<name>.in_box_lo/hi` in physical coordinates, or `in_box_lo_indices`/`in_box_hi_indices` in the fine level's index space, with `max_level`. `read_box_for_refinement` (`ERF_RefineBox.cpp`) validates and snaps the boxes, with messages for invalid boxes.
- **Moving boxes.** Per-interval velocities move a box in time, like WRF's moving nests (`update_box_for_refinement`, `refinement_box_offset`).
- **Field-based tags.** `erf.<name>.field_name` plus `value_greater`, `value_less`, or `adjacent_difference_greater` (one threshold or one per level), with optional `start_time`/`end_time` and an `in_box` restriction. `erf.<name>.box_z_coordinate` decides whether the box height is measured above ground or as absolute z. `compute_tag_field` builds the field. State-like fields have filled ghost cells, so neighbors across boundaries count, while derived fields compare only same-level neighbors.
- **Multiple conditions.** `erf.<name>.conditions` with a `combine` rule sets several conditions per indicator (`TagCondition`).
- **Hurricane tracking.** `ERF_RefineHurricane.cpp`: `FindInitialEye` and `HurricaneTracker` follow the storm eye and tag around it. Tracker output is written as VTK and text files (`IO/ERF_TrackerOutput.cpp`).

Static refinement is done either with box indicators or with `erf.regrid_int` larger than the run length. Delayed wrfinput nests still regrid when they start. Anisotropic refinement (`amr.ref_ratio_vect`, for example `2 2 1`) is supported.

## Delayed nests from init files

When `erf.nc_init_file_<lev>` names a wrfinput or met_em file whose start time is after level 0's:

1. `set_nest_start_times` records the start time.
2. `ErrorEst` tags the nest box once `t_new` reaches it.
3. `timeStep` regrids from level 0 at the start of that coarse step, without needing `regrid_int`.
4. `mark_started_nests_tagged` and `nest_started` track which nests have begun.

See [Initialization](../integrations/real-data-initialization.md).

## FillPatch: filling ghost cells

All ghost filling goes through `ERF::FillPatch*` (`Source/BoundaryConditions/`):

| Function | Use |
|---|---|
| `FillPatchCrseLevel` | Level 0: same-level fill plus physical BCs |
| `FillPatchFineLevel` | Fine levels at a stage time: spatial and temporal interpolation from the coarse level (`FillPatchTwoLevels`), then physical BCs. It can also rebuild momenta. |
| `FillIntermediatePatch` | Ghost cells of intermediate RK-stage data. Valid data is kept, and only ghosts are filled. It also fills boundary-plane (`fill_from_bndryregs`) and real-data ghosts. |
| `FillCoarsePatch` | Fill a whole new fine level from the coarse level |
| `FillCoarseFineGhostsForImplicit` | Coarse-fine ghost values needed by implicit vertical solves |
| `InterpFromCoarseLevelCons`, `FillPatchTwoLevelsCons` | Conserved-variable variants, optionally volume-weighted |

Interpolation uses conservative cell interpolation for cell data and face-conservative linear interpolation for face data. The normal momentum on the coarse-fine interface is interpolated from the coarse level, so the fine level sees the coarse mass flux, and its source term is interpolated too.

### `ERFFillPatcher`: coarse-fine relaxation zone

Each fine level gets `ERFFillPatcher`s for cons, u, v, and w (`FPr_c`, `FPr_u`, `FPr_v`, `FPr_w`, built in `Construct_ERFFillPatchers` when `erf.cf_width >= 0`). They store coarse data at the old and new coarse times, registered by `ERF::Advance` after the coarse level steps, and fill fine coarse-fine ghost and boundary data by time interpolation. `FillSet*CF` and `set_cf_fill_options` apply them to momenta.

The set and relax widths are tightly constrained (`ParameterSanityChecks`):

- `erf.cf_set_width` must currently be 0.
- `erf.cf_width` (default 0) must be at least `cf_set_width`.
- `cf_width > 0`, a WRF-style relaxation band inside the fine boundary, is only allowed with `erf.coupling_type = OneWay`.

Relaxation tendencies for real-BC fine levels come from `fine_compute_interior_ghost_rhs`.

### Flux-consistent coarse-fine faces

- **Acoustic substepping.** With `erf.cf_flux_history = true` (default), the coarse level records the fluxes through the fine level's coarse-fine faces over each acoustic substep of its last stage (`ERF_CFFluxHistory.cpp`). The fine level uses their averages on its own substeps, so total mass is conserved to round-off.
- **Log-law fill.** `erf.cf_loglaw_fill` distributes the first wall-adjacent coarse face flux among fine sub-faces by a log law, rather than linearly.
- **Anelastic levels.** These use stage-flux registration and `average_down_mass_flux` (see [Projection](../dycore/projection-and-linear-solvers.md)).

## Average down and reflux

At the end of each coarse step with two-way coupling (`ERF::post_timestep`):

- **Reflux.** `advflux_reg[lev+1]` (`YAFluxRegister`) corrects coarse cells next to the fine level so advective fluxes match. The correction is applied to ρS·detJ/m².
- **Average down.** `AverageDownTo(crse_lev, ...)` (`Source/Utils/ERF_AverageDown.cpp`) replaces covered coarse cells with the volume-weighted fine average.
  - Over terrain, the momenta are averaged as mass fluxes: face-area-weighted horizontal fluxes and Ω vertically, from which the coarse ρw is rebuilt.
  - `AverageDownConsPerturbational` averages perturbations from the base state.
  - `average_down_detJ` keeps the metrics consistent.
  - With immersed forcing, `erf.if_average_down = fluid_mass` weights by fine fluid mass.
- **Momentum reflux.** `momentum_reflux` applies the pressure impulse on coarse-fine faces (compressible, flat meshes only).

`erf.coupling_type = OneWay` disables reflux and average-down, so fine levels never correct coarse ones.

## Related

- Microphysics and land surface models implement their own `AverageDownMicroVars` and land-field averaging.
- Particle containers handle refinement through `SplitParticlesForRefinement` and `MergeParticlesAtDerefinement`.
