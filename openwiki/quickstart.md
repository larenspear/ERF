---
type: guide
title: ERF quickstart and task map
description: Orientation for working in the ERF repository. Covers what ERF is, how a run flows from main() through InitData and Evolve, where the code lives, the shortest build, run and test commands, and a task-routing table that points to the wiki page for each kind of change.
tags: [quickstart, overview, onboarding, task-map]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-f317ee207e1653d2033c81a4
    resource: repo://CONTRIBUTING.md
  - id: openwiki-source-c4aa3c2f0991f1259a295bcf
    resource: repo://Exec/CMakeLists.txt
  - id: openwiki-source-676e4f178b8cfba516a01bdb
    resource: repo://Exec/ERF_Prob.cpp
  - id: openwiki-source-cf1bbc968c4f2c591c00e1ab
    resource: repo://Source/main.cpp
  - id: openwiki-source-3260329d28ecf8e7dc3cb13d
    resource: repo://Tests/CMakeLists.txt
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# ERF quickstart and task map

**ERF (Energy Research and Forecasting)** is a GPU-capable atmospheric model built on AMReX. It solves the compressible (or anelastic or pseudo-incompressible) Euler and Navier–Stokes equations on block-structured adaptive meshes. It supports terrain, moist physics, radiation, land surface models, wind farms, and real-data (WRF/WPS) initialization. Science documentation is on [Read the Docs](https://erf.readthedocs.io), with sources in `Docs/sphinx_doc/`. This wiki explains how the code is organized and how its pieces connect.

## One run in five lines

```
main()                           Source/main.cpp: MPI, --help/--describe/--validate-input, amrex::Initialize(add_par)
 └─ ERF erf;                     Source/ERF_Constructors.cpp: ReadParameters, SolverChoice, physics objects, Problem
    erf.InitData();              Source/ERF.cpp: build grids and levels, init_only per level (or restart)
    erf.Evolve();                Source/ERF.cpp: loop { ComputeDt; timeStep(0); post_timestep; write output }
     └─ timeStep(lev)            Source/TimeIntegration/ERF_TimeStep.cpp: regrid, Advance(lev), recurse to finer levels
        └─ Advance(lev)          Source/TimeIntegration/ERF_Advance.cpp: radiation → dycore (MRI/RK) → microphysics → land
```

Read [Architecture overview](architecture/overview.md) first, then [Time stepping](dycore/time-stepping.md).

## Build, run and test

```bash
git submodule update --init --recursive        # AMReX (+ RRTMGP, kokkos, Noah-MP, googletest as needed)

# CMake: the CI and test path
mkdir build && cd build
cmake .. -DERF_ENABLE_MPI=ON -DERF_ENABLE_TESTS=ON -DERF_ENABLE_FCOMPARE=ON -DCMAKE_BUILD_TYPE=Release
cmake --build . -j 4
ctest -L unit                                   # GoogleTest
ctest -L regression                             # gold-file and checker tests

# Or GNU Make, in a problem directory
make -C Exec -j 4                               # see Exec/GNUmakefile for USE_* options

# Run any example: one executable, problem chosen by erf.prob_name in the deck
mpiexec -n 4 ./Exec/erf_exec ../Exec/RegTests/Bubble/inputs_BF02_dry_bubble
./Exec/erf_exec --validate-input my_inputs      # preflight a deck without running
./Exec/erf_exec --describe                      # what this binary was built with
```

`Build/cmake*.sh` contains ready-made configure lines for MPI, CUDA, HIP, SYCL, NetCDF, RRTMGP, Noah-MP, and particles. Optional physics is behind build flags, such as `ERF_ENABLE_NETCDF`, `_PARTICLES`, `_RRTMGP`, `_NOAHMP`, `_WINDFARM`, and `_FIRE`. RRTMGP also has a Kokkos-free AMReX backend in any NetCDF build. See [Building ERF](operations/building.md).

## Where things live

| Path | What |
|---|---|
| `Source/ERF.H`, `ERF.cpp`, `ERF_Constructors.cpp`, `ERF_MakeNewLevel.cpp`, `ERF_MakeNewArrays.cpp` | The `ERF` class (an `amrex::AmrCore`): driver, level lifecycle, data allocation |
| `Source/TimeIntegration/` | Time stepping, the MRI integrator, the slow right-hand side (RHS), and acoustic substeps |
| `Source/Advection/`, `Diffusion/`, `SourceTerms/`, `PBL/` | RHS operators and turbulence closures |
| `Source/LinearSolvers/` | Anelastic and pseudo-incompressible projection |
| `Source/BoundaryConditions/`, `Initialization/`, `Refinement/`, `EB/` | BCs and FillPatch, initial data, tagging, embedded boundaries |
| `Source/Microphysics/`, `Particles/`, `Radiation/`, `LandSurfaceModel/`, `WindFarmParametrization/` | Physics packages |
| `Source/*Coupling/`, `MovingBodies/`, `Coupling/` | Plugin couplings and driver interfaces |
| `Source/IO/`, `Diagnostics/` | Plotfiles, checkpoints, samplers, provenance |
| `Source/DataStructs/` | `SolverChoice` and input structs |
| `Source/Prob/`, `Exec/ERF_Prob.cpp` | Problem definitions selected by `erf.prob_name` |
| `Exec/RegTests/`, `Exec/CanonicalTests/` | Example input decks |
| `Exec/Tools/` | Python input checker, input creator, schema builder, domain advisor |
| `Tests/` | CTest regression list, gold files, checkers, unit tests (`Tests/Unit`), nightly configs |
| `CMake/`, `Build/`, `Build/spack/` | Build system, helper scripts, Spack repo |
| `.github/workflows/`, `.gitlab/LC/` | CI |

## Task routing

| If you need to… | Start with |
|---|---|
| Understand the class layout, lifecycle, and feature flags | [Architecture overview](architecture/overview.md) |
| Find a state component, staggering, base state, or metric array | [State and data layout](architecture/state-and-data-layout.md) |
| Add or change an input, or understand `SolverChoice` and validation | [Inputs and SolverChoice](configuration/inputs-and-solver-choice.md) |
| Follow what happens in one time step, or reorder physics | [Time stepping](dycore/time-stepping.md) |
| Change the RK stages, acoustic substepping, or implicit diffusion | [MRI integrator and substepping](dycore/mri-integrator-and-acoustic-substepping.md) |
| Add an advection scheme or a source term (Coriolis, sponge, forcing) | [Advection and source terms](dycore/advection-and-source-terms.md) |
| Work on anelastic or pseudo-incompressible projection, or Poisson solvers | [Projection and linear solvers](dycore/projection-and-linear-solvers.md) |
| Work with terrain, stretched grids, EB, or immersed forcing and buildings | [Mesh, terrain, EB and immersed forcing](mesh/terrain-eb-and-immersed-boundaries.md) |
| Change AMR tagging, nesting, FillPatch, average-down, or reflux | [AMR and FillPatch](mesh/amr-refinement-and-fillpatch.md) |
| Change domain BCs, inflow, boundary planes, the real-data relaxation zone, or MOST | [Boundary conditions and surface layer](boundaries/boundary-conditions-and-surface-layer.md) |
| Work on LES, RANS, PBL, SHOC, or molecular diffusion | [Turbulence, diffusion and PBL](physics/turbulence-diffusion-and-pbl.md) |
| Add or debug a microphysics scheme, SBM, super droplets, or tracers | [Microphysics and particles](physics/microphysics-and-particles.md) |
| Work on RRTMGP, two-stream, or simple radiation | [Radiation](physics/radiation.md) |
| Work on SLM, Noah-MP, force-restore SEB, or building SEB | [Land surface and SEB](physics/land-surface-and-surface-energy-balance.md) |
| Work on wind turbines or actuators | [Wind farm parametrizations](physics/wind-farm-parametrizations.md) |
| Initialize from WRF, WPS, or soundings; nested init files; obs nudging | [Initialization and real data](integrations/real-data-initialization.md) |
| Plug in a fire, flood, dust, or structure model; couple to ocean or waves; use ERF as a library | [Couplings and plugins](integrations/coupling-plugins.md) |
| Add a new idealized case or find an example deck | [Problem setups and Exec cases](problems/problem-setups-and-exec-cases.md) |
| Change plotfiles, checkpoints, provenance, or diagnostics | [Output, checkpoints and diagnostics](operations/io-and-diagnostics.md) |
| Build on a new machine, change CMake or GNU Make, use Spack or containers | [Building ERF](operations/building.md) |
| Add a regression or unit test, or update gold files | [Regression and unit testing](testing/regression-and-unit-tests.md) |
| Understand or change CI workflows and caching | [CI workflows](operations/ci-workflows.md) |

## Conventions worth knowing

- **One executable, run-time problems.** `erf.prob_name` chooses the problem, `prob.*` keys belong to that problem, and nearly everything else is `erf.*` (`SolverChoice`).
- **Fail loudly.** Deprecated or invalid inputs abort with a message that names the replacement. Optional features that weren't compiled in abort when selected.
- **Grids are never split vertically by default** (`amr.no_box_split_dir = 2`), because implicit column solves need whole columns.
- **Answer changes need gold-file updates.** Regression tests compare plotfiles to `Tests/ERFGoldFiles` at 2e-10 tolerance.
- **Contributions** go to `development` through PRs from forks, squash-merged. Releases are tagged monthly (`CONTRIBUTING.md`).
