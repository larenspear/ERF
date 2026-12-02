---
type: subsystem
title: Wind farm parametrizations
description: How ERF represents wind turbines. Covers the WindFarm container and its models (Fitch and EWP mesoscale schemes, simple and general actuator disks), the location, specification, blade and airfoil tables, turbine marker fields (Nturb, SMark) rebuilt on every level, the operator-split update of velocities and TKE before the dycore, power output, and the MovingBodies actuator core used by structure models.
tags: [wind-farm, turbines, fitch, ewp, actuator-disk, actuator-line, moving-bodies]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-483090982f4373139633f8e6
    resource: repo://Source/ERF_Constructors.cpp
  - id: openwiki-source-427ce3a1377be316052c4af1
    resource: repo://Source/Initialization/ERF_InitWindFarm.cpp
  - id: openwiki-source-3f1911502190925b21d6bdba
    resource: repo://Source/MovingBodies/Core/ERF_ActuatorSpreading.H
  - id: openwiki-source-aec6d44fb9abe18e22d31454
    resource: repo://Source/TimeIntegration/ERF_Advance.cpp
  - id: openwiki-source-2e335db4fe83bd7c8c70be37
    resource: repo://Source/WindFarmParametrization/ERF_WindFarm.H
  - id: openwiki-source-6386847dcfbbc2df2ce481e5
    resource: repo://Source/WindFarmParametrization/Fitch/ERF_AdvanceFitch.cpp
  - id: openwiki-source-de23c1d4cc773c41db2547a7
    resource: repo://Source/WindFarmParametrization/SimpleActuatorDisk/ERF_AdvanceSimpleAD.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Wind farm parametrizations

Wind farms are compiled in with `ERF_ENABLE_WINDFARM` (CMake) or `USE_WINDFARM=TRUE` (GNU Make), which defines `ERF_USE_WINDFARM`. They're selected at run time with `erf.windfarm_type = Fitch | EWP | SimpleAD | GeneralAD | None` (`WindFarmType`). A wind-farm build can still run cases without turbines. The code is in `Source/WindFarmParametrization/` and `Source/Initialization/ERF_InitWindFarm.cpp`.

## Structure

`class WindFarm : public NullWindFarm` (`ERF_WindFarm.H`) holds the concrete model chosen by `windfarm_type` (`SetModel<Fitch|EWP|SimpleAD|GeneralAD>()`) plus the turbine tables. `NullWindFarm` (`Null/`) defines the interface with no-op defaults. `ERF::windfarm` is created in `ERF_shared` only when `windfarm_type != None` (`initializeWindFarm`).

| Model | Type | Directory | What it does |
|---|---|---|---|
| `Fitch` | Mesoscale | `Fitch/` | Fitch et al. (2012): rotor-area-weighted momentum sink and TKE source in the cells a rotor spans (`compute_A`, `compute_Aijk`) |
| `EWP` | Mesoscale | `EWP/` | Explicit Wake Parametrization: momentum sink plus subgrid wake TKE |
| `SimpleAD` | Actuator disk | `SimpleActuatorDisk/` | Uniform-loading disk. Samples the freestream upstream at `sampling_distance_by_D`, with the disk oriented by `turb_disk_angle_from_x`. |
| `GeneralAD` | Actuator disk | `GeneralActuatorDisk/` | Blade-element disk using blade geometry and airfoil polars |

## Inputs

| Key | Meaning |
|---|---|
| `erf.windfarm_loc_type` | `lat_lon` or `x_y` |
| `erf.windfarm_loc_table` | Turbine locations. With `lat_lon`, they're converted to model x,y, with optional `windfarm_x_shift`/`windfarm_y_shift`. |
| `erf.windfarm_spec_table` | Turbine specification (hub height, rotor diameter, thrust and power curves) |
| `erf.windfarm_spec_table_extra`, `windfarm_blade_table`, `windfarm_airfoil_tables` | `GeneralAD` only |
| `erf.sampling_distance_by_D`, `erf.turb_disk_angle_from_x` | Actuator-disk sampling and orientation |
| `erf.terrain_file_name_USGS` | Optional USGS terrain read by the wind farm to place turbines on the ground |

`ERF::init_windfarm(lev)` reads the tables and then calls `fill_windfarm_markers(lev)`. Markers are refilled whenever a level is built or regridded:

- **`Nturb[lev]`**: the number of turbines in each cell column. The ground elevation under each turbine is set from level 0.
- **`SMark[lev]`**: source and sampling markers. Mesoscale models mark rotor-swept cells using the terrain height (`fill_SMark_multifab_mesoscale_models`). Disk models mark disk and sampling cells (`fill_SMark_multifab`).
- **`vars_windfarm[lev]`**: model work and diagnostic fields, zeroed on each refill.

## Time integration

`ERF::Advance` calls `advance_windfarm(geom, dt, S_old, U_old, V_old, W_old, vars_windfarm, Nturb, SMark, time)` near the start of each level step, before radiation and the dycore. Each model's `advance` does the following:

1. Computes its tendencies into `vars_windfarm` from the **old** state. For `SimpleAD`, it first computes the freestream velocity at the sampling markers.
2. Applies them **operator-split** by adding `tendency × dt` directly to the old face velocities `U_old` and `V_old`. Fitch also adds its TKE source to `RhoKE_comp` of the old state.

The dycore then starts from the modified old state, so there's no separate wind-farm momentum source in `make_mom_sources`. Fitch, for example, also computes the farm's total power each step and appends it to `power_output_Fitch.txt` (`compute_power_output`).

## Moving bodies and actuators (`Source/MovingBodies/Core/`)

With `ERF_ENABLE_MOVING_BODIES`, a reusable actuator core supports structure models such as actuator lines for blades, towers, and conductors:

- `ERF_ActuatorSampling.*`: samples velocities at actuator points (`ERF::advance_structure_model` gives the model the old state).
- `ERF_ActuatorSpreading.*`: spreads point forces onto face momentum sources with a normalized 3D Gaussian kernel. The kernel is cut off at 3ε, normalized discretely with face volumes including detJ on terrain, and handles periodic images.
- `ERF_WakeLines.*`, `ERF_DiagnosticsLog.H`, `ERF_RunningStats.H`, `ERF_ActuatorGeometry.H`, `ERF_ActuatorDeviceBuffers.H`: wake diagnostics, logs, and GPU buffers.

The structure models themselves are plugins (`ERF_REGISTER_STRUCTURE_MODEL`, `erf.structures.model`), and coarser levels feel their force through `ERF_StructureCoarseSource` (see [Couplings and plugins](../integrations/coupling-plugins.md)).

## Tests

Wind-farm regression tests are registered in `Tests/CTestList.cmake`. They include a check that `erf.windfarm_type = Fitch` without `erf.windfarm_loc_type` stops with a clear message. The input creator (`Exec/Tools/erf_input_creator/recipes/models.py`) can generate wind-farm decks. The actuator and structure paths are exercised by `Tests/StructureModelExample` and `Tests/Unit/MovingBodies`.
