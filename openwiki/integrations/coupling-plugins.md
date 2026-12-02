---
type: integration
title: External couplings and engine plugins
description: How ERF couples to external models. Covers the registry-based plugin pattern for fire and flood engines, dust models and structure models (registration macros, out-of-tree build hooks, anchor levels, coupling modes), the shared SurfaceCoupling layer, the REMORA ocean and WW3 wave driver interfaces where ERF runs as a library, and the parent-project build and test harness.
tags: [coupling, plugins, registry, fire, flood, dust, structure-model, remora, ww3, library]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-3f0189963c23a7cbd5db5bed
    resource: repo://CMake/BuildERFExe.cmake
  - id: openwiki-source-5fc7101f2b4b45363326e768
    resource: repo://Docs/sphinx_doc/CouplingToWW3.rst
  - id: openwiki-source-e99101f08e929cafae6bb19d
    resource: repo://Exec/Make.ERF
  - id: openwiki-source-e61fa5ae6e973b26f288918c
    resource: repo://Source/Coupling/ERF_to_REMORA.cpp
  - id: openwiki-source-585b3b4dc1e9782caa95facc
    resource: repo://Source/FireCoupling/ERF_FireCouplingParams.H
  - id: openwiki-source-f1898950ae550f005f83e4cb
    resource: repo://Source/FireCoupling/ERF_FireEngine.H
  - id: openwiki-source-8a4233eb8b991e149794644b
    resource: repo://Source/FireCoupling/ERF_FireEngineRegistry.H
  - id: openwiki-source-b33a610b1f9f7d4deedd8baf
    resource: repo://Source/SurfaceCoupling/ERF_SurfaceEngineRegistry.H
  - id: openwiki-source-fd47a2f2822f55115442e8a3
    resource: repo://Tests/ParentProject/README.md
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# External couplings and engine plugins

ERF owns the **atmosphere side** of every coupling. Physics that belongs to another model (a fire spread model, a flood model, a dust emission model, a structural solver) plugs in through a **registry** and is compiled from a directory *outside* the ERF tree. Ocean and wave models instead drive ERF as a library through public `ERF` member functions.

## The plugin registry pattern

Four couplings follow the same design:

| Coupling | Build switch | Plugin interface | Register macro | Selected by | External dir (CMake / GNU Make) |
|---|---|---|---|---|---|
| Fire | `ERF_ENABLE_FIRE` (`ERF_USE_FIRE`) | `FireEngine` (`Source/FireCoupling/ERF_FireEngine.H`) | `ERF_REGISTER_FIRE_ENGINE(Class, "name")` | `erf.fire.engine` | `ERF_FIRE_ENGINE_DIRS` / `FIRE_HOME` |
| Flood | `ERF_ENABLE_FLOOD` (`ERF_USE_FLOOD`) | `FloodEngine` (`Source/FloodCoupling/ERF_FloodEngine.H`) | `ERF_REGISTER_FLOOD_ENGINE` | `erf.flood.engine` | `ERF_FLOOD_ENGINE_DIRS` / `FLOOD_HOME` |
| Dust | `ERF_ENABLE_DUST` (`ERF_USE_DUST`) | `DustModel` (`Source/DustCoupling/ERF_DustModel.H`) | `ERF_REGISTER_DUST_MODEL` | `erf.dust.model` | `ERF_DUST_MODEL_DIRS` / `DUST_HOME` |
| Structures | `ERF_ENABLE_MOVING_BODIES` (`ERF_USE_MOVING_BODIES`) | `StructureModel` (`Source/MovingBodies/Coupling/ERF_StructureModel.H`) | `ERF_REGISTER_STRUCTURE_MODEL` | `erf.structures.model` | `ERF_STRUCTURE_MODEL_DIRS` |

How it works:

- **Static registration.** A plugin's `.cpp` registers itself at namespace scope during static initialization. ERF lists no engine itself, so adding one changes no ERF file.
- **Linking.** The registering object file must be linked as an object, not left unreferenced inside a static archive, or the linker drops it. ERF's CMake build compiles plugins into its OBJECT library, and GNU Make links every object.
- **Shared registry.** `SurfaceEngineRegistry<Engine, Params>` (`Source/SurfaceCoupling/ERF_SurfaceEngineRegistry.H`) is the registry template behind fire and flood. It aborts on empty or duplicate names. `fire_engine_names()` and `make_fire_engine(name, params)`, and the flood equivalents, query it.
- **CMake hook.** Each directory in `ERF_FIRE_ENGINE_DIRS` (likewise flood, dust, and structure) must contain `ERFFireEngine.cmake`, `ERFFloodEngine.cmake`, `ERFDustModel.cmake`, or `ERFStructureModel.cmake`. That file defines `erf_fire_engine_add(target)` or its equivalent. Configure fails if the file or the function is missing, or if dirs are given without the coupling enabled (`CMake/BuildERFExe.cmake`).
- **GNU Make hook.** `FIRE_HOME` and its siblings name directories that each contain a `Make.package` (`Exec/Make.ERF`).
- **Template.** `ERF_FireEngineTemplate.H` and `ERF_FloodEngineTemplate.H` declare every interface method for new engines.

### Shared surface-coupling layer (`Source/SurfaceCoupling/`)

Fire and flood share:

- `read_surface_coupling_common`, which reads `erf.<coupling>.enable`, `engine`, `grid_ratio`, and `anchor_level`. It picks the only compiled-in engine automatically, or aborts if the deck's choice is ambiguous or missing.
- `SurfaceGrid`: a refined 2D grid laid over the anchor level.
- `SurfacePrerequisites`: checks that the run provides what an engine needs, such as a surface layer or terrain.

### Fire coupling

`FireCoupler` (`ERF_FireCoupler.*`) owns everything that touches the atmosphere:

- **Fire grid placement** (`FireGrid`): `erf.fire.anchor_level`, where -1 means the finest level, and `grid_ratio`.
- **Forcing.** `FireForcing` carries face winds (`ERF_FireWindExtract`), k=0 temperature and RH, terrain height, and optional surface precipitation.
- **Flux handling.** It area-averages the engine's `FireFluxes` onto atmospheric columns and injects the heat and vapor into the slow RHS after `make_sources`. It also emits the **smoke** passive scalar (`RhoSmoke_comp`, `ERF_FireSmokeEmission`).
- **Coupling modes** (`erf.fire.coupling_type`):
  - `passive`: the engine sees the wind, but no heat goes back.
  - `lagged` (default): the wind comes from before the dycore, and the fluxes are applied over the next step.
  - `synchronous`: the wind comes from after the dycore.

`ERF::Advance` advances the coupler on its anchor level. Checkpoint, restart, and plotfile output go through engine hooks (`write_checkpoint`, `read_checkpoint`, `write_plotfile`).

**Memory contract.** All MultiFabs exchanged with an engine are ordinary device-arena MultiFabs. A host-side engine copies its inputs with `fire_host_copy()` and owns the MultiFabs it returns.

### Flood coupling

`FloodCoupler` (`Source/FloodCoupling/`) has the same structure. It sends the post-dycore wind and, on request, this step's surface precipitation and post-microphysics surface pressure to the engine. Nothing returns to the atmosphere. `Tests/FloodEngineExample/` is a complete out-of-tree example engine: source, `ERFFloodEngine.cmake`, `Make.package`, a GoogleTest, an input deck, and Python checks.

### Dust and structure models

- **Dust.** `ERF_NUM_DUST_SCALARS` passive scalars are added to the state (see [State layout](../architecture/state-and-data-layout.md)). `ERF::Evolve` calls `advance_dust_model` after each level-0 step.
- **Structures.** A `StructureModel` is advanced in `ERF::Advance` before radiation and the dycore. It supplies a momentum source, restricted to coarser levels by `ERF_StructureCoarseSource`, and it's finalized at the end of `Evolve`. The actuator core in `Source/MovingBodies/Core/` handles sampling, spreading, and wake lines (see [Wind farms](../physics/wind-farm-parametrizations.md)).

## ERF as a library: ocean and wave drivers

An external driver can construct `ERF`, call `InitData()`, and then step with `ERF::EvolveOneStep(time, dt)` (`Source/Coupling/ERF_to_REMORA.cpp`). That function runs `ComputeDt`, `timeStep(0, ...)`, `post_timestep`, and `WriteAtIntermediateTime` for one coarse step.

- **Ocean (REMORA).** `ConfigureDriverAtmosToOceanCoupling`, `SetDriverAtmosToOceanStateContract`, `PackAtmosphericStates`, `GetOceanToAtmosSurfaceLayout`, `GetOceanToAtmosCellCenterLonLat`, `GetLandMask`, and `ApplyOceanSurfaceState` (declared in `Source/ERF.H`) exchange data with the ocean model. ERF exports either a **state contract** (wind, pressure, RH, air temperature, cloud, rain, SW and LW radiation) or a **flux contract** (stresses, sensible and latent heat, radiation, rain, evaporation) on the level-0 surface layout. It accepts coupled SST and surface currents back. `ERF_REMORA_FORCE_PROBINIT_LINK` keeps `amrex_probinit` linked when ERF is a static library inside a parent executable.
- **Waves (WW3 through [COASTER](https://github.com/erf-model/COASTER)).** `EnableDriverWaveCoupling()` before `InitData`, then `GetWaveForcingWind(speed, dir)` and `SetWaveFields(Hs, L)` (`Source/Coupling/ERF_WaveCoupling.cpp`). The surface layer's `roughness_type_sea = wave_coupled` uses H_s and L. The old in-tree `USE_WW3_COUPLING` and `Submodules/WW3` are gone. See `Docs/sphinx_doc/CouplingToWW3.rst`.
- **AMR-Wind and Noah-MP.** See `Docs/sphinx_doc/CouplingToAMRWind.rst` and [Land surface](../physics/land-surface-and-surface-energy-balance.md).

## Building ERF inside a parent project

`Tests/ParentProject/` is a stand-alone CMake project that does the following:

- Adds ERF with `add_subdirectory`, as a repository that vendors ERF as a submodule would.
- Compiles an example structure model from a directory outside the ERF tree through `ERF_STRUCTURE_MODEL_DIRS`.
- Registers its own tests with `Tests/ERFTestHelpers.cmake` (`add_test_r` and the abort helpers).

`Tests/ParentExecutable/` covers a parent that uses ERF as a library (`ERF::erf`) and builds its own executable with `erf_setup_executable` from its own problem file, adding ERF with `EXCLUDE_FROM_ALL`. The `ParentProject` GitHub workflow (`.github/workflows/parent-project.yml`) runs both. The example structure model lives in `Tests/StructureModelExample/`. See [Building ERF](../operations/building.md) and [Testing](../testing/regression-and-unit-tests.md).

## Adding a new engine

1. In your own directory, implement the interface (start from `ERF_FireEngineTemplate.H` or `ERF_FloodEngineTemplate.H`).
2. Register it with the macro in a `.cpp`.
3. Provide `ERFFireEngine.cmake` (defining `erf_fire_engine_add(target)`) and/or a `Make.package`.
4. Build with `-DERF_ENABLE_FIRE=ON -DERF_FIRE_ENGINE_DIRS=/path/to/engine`, or `USE_FIRE=TRUE FIRE_HOME=/path`.
5. Select it with `erf.fire.enable = 1` and `erf.fire.engine = name`.
