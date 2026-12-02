---
type: architecture
title: Architecture overview
description: How the ERF atmospheric model is organized as a single AMReX AmrCore application. Covers the main() driver, the ERF class's construction, initialization and evolution lifecycle, the physics objects it owns, compile-time feature flags, and how Source/ subdirectories map onto subsystems.
tags: [architecture, amrex, driver, lifecycle, erf-class]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-483090982f4373139633f8e6
    resource: repo://Source/ERF_Constructors.cpp
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-10a2d147a16dc9c322bf646f
    resource: repo://Source/ERF.H
  - id: openwiki-source-cf1bbc968c4f2c591c00e1ab
    resource: repo://Source/main.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Architecture overview

ERF (Energy Research and Forecasting) is a compressible, anelastic or pseudo-incompressible atmospheric flow solver. It is built on the [AMReX](https://amrex-codes.github.io/) block-structured AMR framework. One executable, `erf_exec`, runs every problem. The inputs file chooses the case at run time, so there's no separate binary per case (see [Problem setups](../problems/problem-setups-and-exec-cases.md)).

## The `ERF` class

`class ERF : public amrex::AmrCore` (`Source/ERF.H`) is the whole model. It derives from AMReX's `AmrCore`, which owns the level hierarchy (`geom`, `grids`, `dmap`, `finest_level`, `ref_ratio`). `ERF` overrides the AmrCore hooks that create and tag levels:

| AmrCore hook | ERF implementation | File |
|---|---|---|
| `MakeNewLevelFromScratch` | Allocates a level and initializes it from inputs (or restart) | `Source/ERF_MakeNewLevel.cpp` |
| `MakeNewLevelFromCoarse` | Creates a new fine level by interpolating from the coarse level during regrid | `Source/ERF_MakeNewLevel.cpp` |
| `RemakeLevel` | Rebuilds an existing level on new grids | `Source/ERF_MakeNewLevel.cpp` |
| `ClearLevel` | Frees a level's data | `Source/ERF_MakeNewLevel.cpp` |
| `ErrorEst` | Tags cells for refinement | `Source/Refinement/ERF_Tagging.cpp` |

Because almost every subsystem is an `ERF` member function, implementations are spread over many translation units. For example, `ERF::advance_dycore` is in `Source/TimeIntegration/`, `ERF::FillPatch*` is in `Source/BoundaryConditions/`, and `ERF::WriteCheckpointFile` is in `Source/IO/`. `ERF.H` (about 3,000 lines) is the index of those functions and of all per-level data.

Global run configuration lives in the static `SolverChoice ERF::solverChoice`, together with many static controls such as `cfl`, `stop_time`, plot and checkpoint intervals, and boundary file names. Statics are initialized at the top of `Source/ERF.cpp`. See [Inputs and SolverChoice](../configuration/inputs-and-solver-choice.md).

## Driver: `main()`

`Source/main.cpp` runs these steps in order:

1. Initializes MPI itself (with `MPI_THREAD_MULTIPLE` when AMReX was built for it).
2. Handles early-exit flags *before* AMReX starts:
   - `--validate-input` runs the input preflight (`erf_preflight::run`) and exits.
   - `-h`/`--help`/`--usage` prints the banner and usage.
   - `--describe`, `--describe-json`, and `--describe-yaml` print build information from rank 0.
   - A missing inputs file prints usage and exits with status 1.
3. Calls `amrex::Initialize(argc, argv, true, MPI_COMM_WORLD, add_par)`. `add_par()` injects ERF-specific AMReX defaults before the inputs are parsed:
   - `amr.refine_grid_layout_z = 0`.
   - `amr.no_box_split_dir = 2`, so grids are never split vertically. Implicit vertical solves need whole columns, and `ReadParameters` rejects `-1` with `RK3_ImplicitSubstep`.
   - `amr.n_proper = 2`, `max_grid_size = 2048`, `blocking_factor = 1`, `n_error_buf = 0`.
   - Translates the `erf.n_cell`, `erf.prob_lo`/`prob_hi`/`prob_extent`, and `erf.is_periodic` aliases into the `amr.*`/`geometry.*` keys AMReX expects. It aborts if both the legacy and `erf.`-prefixed forms are given.
4. Installs an `atexit` trap (`install_exit_trap`). A process that leaves through `exit()` while AMReX is still initialized is reported as a failure, for example after a Fortran `STOP` in Noah-MP. The trap flushes Fortran units and calls `MPI_Abort`.
5. Checks the inputs file for duplicate keys (`CheckForDuplicateInputs`).
6. Constructs `ERF erf;`, then calls `erf.InitData()` and `erf.Evolve()`. It prints total wall time, finalizes Kokkos only if something initialized it (the RRTMGP Kokkos backend), then runs `amrex::Finalize()` and `MPI_Finalize()`.

## Lifecycle

```mermaid
flowchart TD
  A[main] --> B["ERF() → ERF_shared()"]
  B --> B1[ReadParameters + SolverChoice::init_params]
  B --> B2[initializeMicrophysics / Fire / Flood / WindFarm]
  B --> B3["amrex_probinit → Problem (prob)"]
  A --> C[InitData]
  C --> C1["InitData_pre: InitFromScratch or init_bcs (restart)"]
  C1 --> C2[MakeNewGrids → MakeNewLevelFromScratch → init_only per level]
  C --> C3["InitData_post: restart(), projections, averages, initial plot/checkpoint"]
  A --> D[Evolve]
  D --> D1["loop: ComputeDt → timeStep(0) → post_timestep → WriteAtIntermediateTime"]
  D --> D2[WriteAtFinalTime]
```

- **Construction** (`ERF::ERF()` → `ERF_shared()`, `Source/ERF_Constructors.cpp`):
  - Seeds the RNG, sizes every per-level container to `max_level+1`, and calls `ReadParameters()`.
  - Records execution provenance.
  - Creates the physics model objects: microphysics, fire, flood, the wind farm when `windfarm_type != None`, SHOC, and radiation containers.
  - Calls `amrex_probinit(problo, probhi)`, which returns the `ProblemBase` that `Exec/ERF_Prob.cpp` defines. On non-`ConstantDz` meshes the vertical extent passed to the problem comes from `zlevels_stag`, not from `geometry.prob_hi[2]`.
- **Initialization** (`InitData` = `InitData_pre` + `InitData_post`, `Source/ERF.cpp`):
  - A fresh start calls AMReX's `InitFromScratch`. That builds the grids and calls `MakeNewLevelFromScratch`, which calls `init_only(lev, time)` for each level. `init_only` dispatches on `init_type` (input sounding, WRF or metgrid files, NetCDF, hydrostatic or uniform states) and then applies the problem's custom perturbations.
  - A restart only calls `init_bcs()` in `InitData_pre` and then `restart()` in `InitData_post`.
  - See [Initialization and real-data workflows](../integrations/real-data-initialization.md).
- **Evolution** (`Evolve`, `Source/ERF.cpp`):
  - Steps until `max_step` or `stop_time`.
  - Each coarse step computes `dt`, streams boundary-plane or hindcast data, recursively advances all levels through `timeStep(0, ...)`, advances the dust model when it's compiled in, checks for NaNs when requested, calls `post_timestep`, and writes plotfiles and checkpoints.
  - See [Time stepping across levels](../dycore/time-stepping.md).

There's a second constructor, `ERF(const RealBox&, int, ...)`, compiled only with `ERF_USE_MULTIBLOCK`. It sets a ParmParse prefix and lets a multiblock driver own several ERF instances.

## Owned physics and helper objects

`ERF` holds each optional component behind a pointer or per-level vector, so you can disable it at run time:

| Member | Purpose | Page |
|---|---|---|
| `std::unique_ptr<Microphysics> micro` | `EulerianMicrophysics` or `LagrangianMicrophysics`, chosen from `moisture_type` | [Microphysics](../physics/microphysics-and-particles.md) |
| `Vector<unique_ptr<IRadiation>> rad` and `two_stream_rad` | Radiation per level | [Radiation](../physics/radiation.md) |
| `LandSurface lsm`, `force_restore_land` | Land surface models and force-restore SEB | [Land surface](../physics/land-surface-and-surface-energy-balance.md) |
| `unique_ptr<WindFarm> windfarm` | Wind farm parametrization (`ERF_USE_WINDFARM`) | [Wind farms](../physics/wind-farm-parametrizations.md) |
| `Vector<unique_ptr<ShocDriver>> native_shoc_driver` | SHOC turbulence per level | [Turbulence](../physics/turbulence-diffusion-and-pbl.md) |
| `m_SurfaceLayer` (one per domain face) | Monin-Obukhov surface layer | [Boundary conditions](../boundaries/boundary-conditions-and-surface-layer.md) |
| `physbcs_cons/u/v/w/base` | Physical boundary functors per level | [Boundary conditions](../boundaries/boundary-conditions-and-surface-layer.md) |
| `mri_integrator_mem` | One `MRISplitIntegrator` per level | [MRI integrator](../dycore/mri-integrator-and-acoustic-substepping.md) |
| `unique_ptr<ProblemBase> prob` | Problem-specific initial-condition and forcing hooks | [Problem setups](../problems/problem-setups-and-exec-cases.md) |
| `m_fire_coupler`, `m_flood_coupler`, dust and structure models | Optional coupled engines | [Couplings](../integrations/coupling-plugins.md) |
| `obs_nudging`, `m_r2d`, `m_w2d` | Observation nudging and boundary-plane I/O | [Initialization](../integrations/real-data-initialization.md) |

The core state arrays (`vars_new`/`vars_old`, momenta, `base_state`, terrain metrics, map factors) are described in [State variables and data layout](state-and-data-layout.md).

## Compile-time feature flags

Optional subsystems are behind preprocessor macros that both build systems set (see [Building ERF](../operations/building.md)). These are the most widely used, ordered by roughly how often they appear in `Source/`:

- `ERF_USE_NETCDF`: WRF input, metgrid, wrfbdy, NetCDF plotfiles, and real-data paths.
- `ERF_USE_PARTICLES`: tracer particles and Lagrangian (super-droplet) microphysics.
- `ERF_USE_FIRE`, `ERF_USE_FLOOD`, `ERF_USE_DUST`, `ERF_USE_MOVING_BODIES`: coupling plugins. `ERF_USE_FIRE` also adds a smoke scalar to the state, and dust adds `ERF_NUM_DUST_SCALARS` scalars.
- `ERF_USE_WINDFARM`, `ERF_USE_RRTMGP` (with `ERF_USE_KOKKOS`), `ERF_USE_NOAHMP`, `ERF_USE_FFT`.
- `ERF_USE_MORR_FORT`, `ERF_USE_WSM6_FORT`, `ERF_USE_WDM6_FORT`: Fortran bridges for microphysics.
- `ERF_USE_MULTIBLOCK`: the multiblock constructor.

If you select a run-time option whose feature wasn't compiled in, ERF aborts with a message. For example, Lagrangian microphysics without `ERF_USE_PARTICLES` aborts in `initializeMicrophysics`.

## Source tree map

| Directory | Responsibility |
|---|---|
| `Source/` (top) | `ERF.H/.cpp`, constructors, level creation, derived variables, `main.cpp` |
| `TimeIntegration/` | `timeStep`, `Advance`, dycore, MRI integrator, acoustic substeps, `dt` |
| `Advection/`, `Diffusion/`, `SourceTerms/` | Right-hand-side operators |
| `LinearSolvers/` | Poisson and projection solvers (FFT, MLMG, GMRES) |
| `BoundaryConditions/` | Physical BCs, FillPatch, surface layer (MOST) |
| `Initialization/` | Initial and base states, real-data ingestion, sponge, Rayleigh, turbulent perturbations |
| `EB/`, `Utils/` (terrain metrics) | Embedded boundaries and terrain-fitted grids |
| `Refinement/` | Tagging criteria and refinement boxes |
| `Microphysics/`, `Particles/` | Moisture models and particle containers |
| `PBL/`, `Radiation/`, `LandSurfaceModel/`, `UrbanModel/`, `ImmersedBoundarySEB/` | Column and surface physics |
| `WindFarmParametrization/`, `MovingBodies/` | Turbine and actuator models |
| `FireCoupling/`, `FloodCoupling/`, `DustCoupling/`, `SurfaceCoupling/`, `Coupling/` | External-model couplings |
| `ObsNudging/` | Observation nudging |
| `IO/`, `Diagnostics/` | Plotfiles, checkpoints, NetCDF, samplers, provenance |
| `DataStructs/` | `SolverChoice` and parameter structs |
| `Prob/` | Problem-specific initial-condition fragments, included by `Exec/ERF_Prob.cpp` |
| `AuxiliaryState/` | Auxiliary transported state (inert tracer, projection) |
| `PhysicsInterfaces/` | Kokkos interop header |
| `Tools/` | `ERF_PlotfileToNetCDF` utility |

Each directory has a `Make.package` that `Exec/Make.ERF` includes for GNU Make. CMake lists the sources in `CMake/BuildERFExe.cmake`.
