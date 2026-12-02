---
type: subsystem
title: Microphysics, super droplets and particles
description: How moisture physics plugs into ERF. Covers the Microphysics interface and its Eulerian and Lagrangian implementations, model selection by erf.moisture_model (Kessler, SAM, Morrison, WSM6, WDM6, SatAdj, MoistNoCondensation, SBM, SuperDroplets), how moist species map onto the conserved state and qmoist, the advance_microphysics sequence with sedimentation flux handling across AMR levels, surface precipitation contracts, spectral-bin transport, and the ERFPC tracer and super-droplet particle containers.
tags: [microphysics, moisture, kessler, sam, morrison, wsm6, sbm, super-droplets, particles, precipitation]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-583e5c8847327cdfee654f37
    resource: repo://Docs/sphinx_doc/SpectralBinMicrophysics.rst
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-d4e806952eb1a021416a3d8a
    resource: repo://Source/Microphysics/ERF_EulerianMicrophysics.H
  - id: openwiki-source-2fb0d005318ebc314cd827e8
    resource: repo://Source/Microphysics/ERF_Microphysics.H
  - id: openwiki-source-f0a01e1ad4345f6d76e3091d
    resource: repo://Source/Microphysics/ERF_SurfacePrecipitation.H
  - id: openwiki-source-bc8451cca038d23170c677e4
    resource: repo://Source/Particles/ERF_SuperDropletPC.H
  - id: openwiki-source-1a6de2f51ddaf3bd4ff75f3c
    resource: repo://Source/Particles/ERFPC.H
  - id: openwiki-source-a7f2fbe9e8e75cd234d8549e
    resource: repo://Source/TimeIntegration/ERF_AdvanceMicrophysics.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Microphysics, super droplets and particles

Moisture physics is selected with **`erf.moisture_model`** (the older `erf.moisture_type` is rejected) and lives behind the abstract `Microphysics` interface (`Source/Microphysics/ERF_Microphysics.H`). The dycore advects the moist variables like any other scalar. Microphysics then applies phase changes, sedimentation, and precipitation once per level step, after the dycore (see [Time stepping](../dycore/time-stepping.md)).

## Interface and selection

```
Microphysics (abstract)
 ├─ EulerianMicrophysics   – holds one NullMoist-derived model per level
 └─ LagrangianMicrophysics – holds a particle-based model (needs ERF_USE_PARTICLES)
```

- **Choosing the class.** `Microphysics::modelType(moisture_type)` returns `Eulerian` for `SAM`, `SAM_NoIce`, `SAM_NoPrecip_NoIce`, `Morrison`, `Morrison_NoIce`, `WSM6`, `WDM6`, `Kessler`, `Kessler_NoRain`, `SatAdj`, `MoistNoCondensation`, `SBM`, and `None`, and `Lagrangian` for `SuperDroplets`. `ERF::initializeMicrophysics` creates the right object. Lagrangian without particles aborts.
- **Eulerian models.** `EulerianMicrophysics` installs the concrete model with `SetModel<...>()`. `Null/ERF_NullMoist.H` is the base class: every method is virtual with a null default, so models override what they need.
- **Interface methods.** The interface (`Define`, `Init`, `FinishInit`, `Advance`, `Update_Micro_Vars_Lev`, `Update_State_Vars_Lev`, `Update_Diagnostic_State_Lev`, `AverageDownMicroVars`, `Diagnostics`, plot-variable and restart hooks) lets ERF stay agnostic of the scheme.

| Model | Directory | Notes |
|---|---|---|
| Kessler, Kessler_NoRain | `Kessler/` | Warm-rain bulk |
| SAM variants | `SAM/` | SAM one-moment with ice, precipitation fall, and ice fall |
| Morrison, Morrison_NoIce | `Morrison/` | Two-moment. C++ with an optional Fortran reference (`ERF_module_mp_morr_two_moment.F90`, `ERF_USE_MORR_FORT`). |
| WSM6, WDM6 | `WSM6/`, `WDM6/` | WRF single- and double-moment 6-class. Optional Fortran bridges (`ERF_USE_WSM6_FORT`/`WDM6_FORT`, double precision only). |
| SatAdj | `SatAdj/` | Saturation adjustment only |
| MoistNoCondensation | `MoistNoCondensation/` | Carries vapor without phase change |
| SBM | `SBM/` | Eulerian spectral-bin liquid distribution (see below) |
| SuperDroplets | `SuperDropletsMoist/` + `Source/Particles/` | Lagrangian super droplets |

`erf.saturation_method` selects the saturation vapor pressure correlation used throughout ERF. Morrison, WSM6, and WDM6 keep their native correlations unless `erf.override_native_saturation` is set.

## State mapping

- **Slot counts.** The scheme reports how many conserved slots it needs: `Get_Qstate_Moist_Size()` for mixing ratios and number concentrations, and `Get_Qstate_NonMoist_Size()` for up to five extra species. Those occupy `RhoQ1_comp...` in `vars_new[lev][Vars::cons]` (see [State and data layout](../architecture/state-and-data-layout.md)).
- **Diagnostic slots.** `Qstate_Is_Diagnostic(q)` marks slots the scheme recomputes rather than transports.
- **Model-private fields.** Fields such as temperature and precipitation accumulations live in `qmoist[lev]` (`Get_Qmoist_Ptr`).
- **Component lookup.** `MoistureComponentIndices` (`ERF_DataStruct.H`) gives each scheme's mapping of qv, qc, qi, qr, qs, qg, and the number concentrations to state components, with `absent` and `computed_from_state` sentinels. Diagnostics and I/O use it to find components without knowing the scheme.

## `advance_microphysics(lev, S_new, dt, iteration, time)` (`Source/TimeIntegration/ERF_AdvanceMicrophysics.cpp`)

1. `micro->Update_Micro_Vars_Lev(lev, cons, base)` copies the post-dycore state into the scheme.
2. **Sedimentation inflow.** A fine patch that stops below the domain top takes its parent's recorded sedimentation flux through its top face (`Get_Sed_Flux(lev-1)` and `Set_Sed_Inflow`), time-interpolated over the parent's step.
3. `micro->Advance(lev, dt, iteration, time, ...)` runs phase changes, sedimentation, and precipitation.
4. **Flux registers.** With two-way coupling and AMR, sedimentation fluxes (`SedimentationFlux`, `ERF_SedimentationFlux.H`) go into the flux registers so the coarse level gets the outflow from the bottom of a fine patch.
5. `micro->Update_State_Vars_Lev(lev, cons, z_phys_nd)` writes back θ and the moist variables.
6. **SBM and budgets.** SBM compatibility lanes are refreshed from the authoritative bins, and cloud-chamber budgets are recorded.
7. **Sync covered cells.** The covered cells of `cons[lev-1]` are synchronized with the new fine moist state, so the next subcycle's FillPatch doesn't interpolate stale coarse values that lack the latent heat.

Microphysics diagnostics run in `post_timestep`. `AverageDownMicroVars` and `AverageDownMoistStateTo` keep levels consistent after regrids.

## Surface precipitation

`ERF_SurfacePrecipitation.H` defines `SurfacePrecipAccumulationSources`: typed pointers to each scheme's cumulative accumulators (total, rain, snow, graupel, ...), each with a native-to-kg/m² factor, so consumers never double count. Consumers include:

- SLM and Noah-MP (see [Land surface](land-surface-and-surface-energy-balance.md)).
- The force-restore hydrology.
- The fire and flood couplers.
- The ocean coupler.
- 2D plotfile precipitation fields.

With two-way coupling, `post_timestep` averages the accumulators down from ground-touching fine patches.

## Spectral-bin microphysics (SBM)

`moisture_model = SBM` installs `SBMNullMoist` and an `SBMStateManager`/`SBMTransport` held by `ERF` (`sbm_state_manager`, `sbm_transport`, `sbm_amr_flux_regs`):

- **Scope.** It predicts a bin-resolved **liquid** distribution. It's advected by resolved transport through the auxiliary-state machinery (`Source/AuxiliaryState/`) on one level or a two-level AMR hierarchy, with periodic, wall, outflow, and prescribed-inflow boundaries. Optional LES eddy-diffusivity mixing is available (`ERF_SBMParticleMixing`).
- **Not yet included.** Aerosol and cloud microphysical processes.
- **AMR.** AMR use is gated. `ERF_ENABLE_SBM_AMR_QUALIFICATION` builds a separate qualification mode, and SBM on AMR is qualified only in double precision. `ERF::timeStep` and `Advance` call lifecycle checks (`begin_interval`, `accept_physical_step`) and abort on contract violations.
- **Components.** `ERF_SBMLayout`, `ERF_SpectralGrid`, `ERF_SBMRemapping`, `ERF_SBMRestart`, `ERF_SBMBulkProjection`, and the AMR transfer and flux registers.
- **Docs.** `Docs/sphinx_doc/SpectralBinMicrophysics.rst`.

## Particles (`Source/Particles/`, `ERF_USE_PARTICLES`)

- **`ERFPC`** (`ERFPC.H`) is ERF's base `amrex::ParticleContainer`. It reads inputs (`readInputs`), initializes particles (`ERFPCInitializations.cpp`), advects them with the mesh velocity, including on terrain-fitted meshes using `z_phys_nd` (`ERFPCEvolve.cpp`), and deposits to the mesh (`ERFPCParticleToMesh.H`).
- **Tracers** (`ERFTracers.cpp`) are initialized in `Evolve` once their start time passes, and are optionally sedimenting with a settling velocity relaxing to 5 m/s. Particles that cross a non-periodic bottom are put back inside the k=0 cell.
- **`ParticleData`** (`ERF_ParticleData.H`) is `ERF::particleData`: a name-keyed collection of containers used for plotfiles, checkpoints, and `Redistribute` after regrid.
- **`SuperDropletPC`** (`ERF_SuperDropletPC*.{H,cpp}`) derives from `ERFPC`. Each super droplet has a multiplicity and per-species condensate and aerosol masses. Its routines cover mass change (condensation and evaporation), coalescence, riming, recycling, boundaries, and diagnostics. `SDInitialization` sets up the initial droplet population.
  - `LagrangianMicrophysics` wraps it and exposes it to `ERF` (`getParticleContainer`). After regrids, `ERF::timeStep` splits particles on refinement and merges them on derefinement.
  - The inputs use the `super_droplets_moisture.*` prefix. On anelastic or pseudo-incompressible levels, the pressure for super-droplet thermodynamics is the hydrostatic base-state pressure (`Docs/sphinx_doc/SuperDroplets.rst`).
  - With `ERF_ENABLE_ML_UPHYS_DIAGNOSTICS`, extra ML-oriented diagnostics are compiled in.

Example cases: `Exec/RegTests/ParticleTests`, `SDM_Congestus3D`, `SDM_Congestus3D_cold`, `Exec/CanonicalTests/SquallLine_2D`, `RICO`, `Bomex`.
