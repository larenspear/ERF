---
type: subsystem
title: Radiation
description: How ERF computes radiative heating and surface radiation. Covers erf.radiation_model (RRTMGP, Simple, TwoStream), the IRadiation interface, RRTMGP's AMReX and Kokkos backends, the per-step call in ERF::Advance with rad_freq_in_steps, interpolation for nested levels and freshly built levels, how heating rates enter the slow RHS, surface flux hand-off to land and SEB models, orbital and solar geometry, and topographic shading.
tags: [radiation, rrtmgp, two-stream, kokkos, heating-rates, solar-zenith, topographic-shading]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-a29d982dcf2854bdb65d1237
    resource: repo://Source/DataStructs/ERF_DataStruct.H
  - id: openwiki-source-b232472e3507ac4e4096159e
    resource: repo://Source/DataStructs/ERF_RadStruct.H
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-4bf5661447cae7bc0b17c96f
    resource: repo://Source/Radiation/ERF_RadiationInterface.H
  - id: openwiki-source-3df6ea75dce1cca27f94a56f
    resource: repo://Source/Radiation/ERF_TopographicShading.H
  - id: openwiki-source-b22395694e501982a2f81834
    resource: repo://Source/Radiation/RRTMGP/ERF_RRTMGP_Backend.H
  - id: openwiki-source-ea7171ede5c3d10cfb626401
    resource: repo://Source/Radiation/TwoStream/ERF_TwoStreamRadiation.H
  - id: openwiki-source-c94e0dd15ff8d251f182e501
    resource: repo://Source/SourceTerms/ERF_MakeSources.cpp
  - id: openwiki-source-cb98597b6c1c65b18c1c3834
    resource: repo://Source/TimeIntegration/ERF_AdvanceRadiation.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Radiation

Radiation is selected with `erf.radiation_model = None | RRTMGP | Simple | TwoStream` (`RadiationType`, read into `solverChoice.rad_type`). The options are in `RadChoice` (`Source/DataStructs/ERF_RadStruct.H`). It runs once per level step, from the **old** state, before the dycore (`ERF::Advance` → `advance_radiation(lev, S_old, dt)`, `Source/TimeIntegration/ERF_AdvanceRadiation.cpp`). Its outputs are:

- **`qheating_rates[lev]`**: shortwave and longwave heating rates. `make_sources` adds them to ρθ on slow steps only, from rates computed with the old state (see [Source terms](../dycore/advection-and-source-terms.md)).
- **`rad_fluxes[lev]`**: radiative fluxes for diagnostics.
- **Surface radiation for land and SEB models**: downwelling SW and LW, and the cosine of the solar zenith angle. These go to the land surface model through `lsm_input_ptrs`/`lsm_output_ptrs` and `m_SurfaceModel->distribute_radiation_outputs`, or to the force-restore balance (see [Land surface and SEB](land-surface-and-surface-energy-balance.md)).

## Models

| Model | Code | Notes |
|---|---|---|
| `RRTMGP` | `Source/Radiation/RRTMGP/` (`Radiation`, an `IRadiation`) | RTE-RRTMGP correlated-k radiation with gas and cloud optics. Needs NetCDF for its lookup tables. Runs on complete columns only. |
| `Simple` | `Source/Radiation/Simple/` (`RadiationSimple`, an `IRadiation`) | A lightweight scheme. It reads moist species through the scheme's `MoistureComponentIndices`. |
| `TwoStream` | `Source/Radiation/TwoStream/` (`TwoStreamRadiation`, `ERF::two_stream_rad`) | Column two-stream SW and LW (`ERF_TwoStreamSW.H`, `ERF_TwoStreamLW.H`, `ERF_TwoStreamColumn.H`) with aerosol optical depth, prognostic cloud fraction, and canopy forcing. It owns fallback surface properties and attaches the force-restore ground. It has a pre-dycore sweep and a post-dycore call that reports cached diagnostics and advances the SEB. |

`RRTMGP` and `Simple` go through the polymorphic interface (`solverChoice.rad_uses_interface()`). `ERF::rad[lev]` is a `std::unique_ptr<IRadiation>` (`ERF_RadiationInterface.H`) with `Init`, `Run(...)`, `WriteDataLog`, LSM variable-name hooks, and `radiation_updated()`. `TwoStream` isn't an `IRadiation`. ERF calls it directly, after checking `rad_type == TwoStream`.

### RRTMGP backends

`erf.rrtmgp_backend` (`ERF_RRTMGP_Backend.H`) chooses the implementation:

- **`amrex`**: an AMReX port (`ERF_RRTMGP_AMReX*`) that uses neither Kokkos nor the RRTMGP library. It's available in every NetCDF build.
- **`kokkos`**: the RRTMGP library's Kokkos classes (`Submodules/RRTMGP`). It's built only with `ERF_ENABLE_RRTMGP`/`USE_RRTMGP` (`ERF_USE_RRTMGP`), and Kokkos is initialized only when this backend is chosen.
- **`both`**: runs both on the same columns, keeps the Kokkos answer, and reports the largest relative difference of every output. The two are designed to agree bit for bit.

See [Building ERF](../operations/building.md) for the Kokkos and RRTMGP build details. `main()` finalizes Kokkos only if it was initialized.

## When radiation runs

- **Frequency.** `erf.rad_freq_in_steps` sets how often the RRTMGP or Simple column solver runs. Between updates, the heating rates and surface forcing are held. The two-stream model ignores it, runs every step, and warns if it's set. An older code path forced updates whenever an LSM had updated, which silently ignored the frequency on multilevel LSM runs. It was removed, so set `rad_freq_in_steps = 1` to update every step.
- **Constant position.** `erf.rad_cons_lat` and `rad_cons_lon` give a fixed position when there's no lat/lon map. Without a surface model, `erf.rad_t_sfc` gives the surface temperature, and otherwise the surface layer supplies it.
- **Orbit.** `rad_orbital_year`, `_eccentricity`, `_obliquity`, and `_mvelp` set the orbit. `ERF_OrbCosZenith.H` computes the declination and the cosine of the zenith angle. RRTMGP averages μ₀ over the upcoming interval.

### Levels that can't run their own columns

`ERF::rad_level_needs_interpolation(lev)` decides when a level copies its parent's radiation fields instead of computing them:

- **Nested patches** that don't span full columns, which RRTMGP can't handle.
- **The first step of a level built by `MakeNewLevelFromCoarse`.** Its interpolated ρ, θ, and q_v are thermodynamically inconsistent, and running RRTMGP on them produces NaNs. The flag is cleared after one step.

In these cases `qheating_rates`, `rad_fluxes`, and the TOA and surface fields are interpolated from the parent with `InterpFromCoarseLevel`. That's why those MultiFabs carry and fill a (1,1,1) ghost halo (`ERF_MakeNewArrays.cpp`). With immersed buildings and `two_stream_buildings`, interpolated heating in solid cells is zeroed afterward. `check_rad_level_grids` validates level layouts for radiation.

## Topographic shading

With terrain radiation enabled, `TopographicShading` (`ERF_TopographicShading.*`, `ERF_TopographicShadingKernels.H`) applies a **surface-only** correction to the radiation that land models receive, for slope, aspect, and cast shadows. Atmospheric fluxes and heating aren't changed. The geometry is built lazily per level, after terrain and map factors are final, and is invalidated on regrid. The raw forcing is kept separately, so refined levels never interpolate an already corrected parent flux.

## Building faces

The immersed-boundary building SEB can take its radiation from the two-stream sweep (`erf.ibseb.radiation = two_stream`). In that case it runs right after `advance_radiation` in `ERF::Advance` (see [Land surface and SEB](land-surface-and-surface-energy-balance.md)).

## Diagnostics

- `WriteDataLog` at `rad_datalog_int` (called from `post_timestep`).
- Two-stream domain-mean flux diagnostics (`ERF_RadiationDiagnostics.*`).
- 2D plotfile cloud-optics fields (`IO/ERF_Plotfile2DCloudOptics.*`).

Example cases: `Exec/RegTests/Radiation`, `Exec/CanonicalTests/Radiation`.
