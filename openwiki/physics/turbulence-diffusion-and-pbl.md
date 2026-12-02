---
type: subsystem
title: Turbulence, diffusion and PBL schemes
description: How ERF computes molecular and turbulent diffusion. Covers molec_diff_type, per-level LES closures (Smagorinsky, Smagorinsky2D, Deardorff TKE), the k-equation RANS closure with wall distance, PBL schemes (MYJ, MYNN2.5, MYNN-EDMF, YSU, MRF) and native SHOC, how eddy diffusivities and stresses are built per mesh type, explicit versus semi-implicit vertical diffusion, the coupling to the surface layer, and canopy turbulence.
tags: [turbulence, diffusion, les, smagorinsky, deardorff, rans, pbl, mynn, ysu, mrf, myj, shoc, implicit-diffusion]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-8684983dec2b80f23a04a771
    resource: repo://Source/DataStructs/ERF_DiffStruct.H
  - id: openwiki-source-fa3205fb8d2c8117c216e6e2
    resource: repo://Source/DataStructs/ERF_TurbStruct.H
  - id: openwiki-source-cbba75557d797226203e6466
    resource: repo://Source/Diffusion/ERF_ComputeTurbulentViscosity.cpp
  - id: openwiki-source-97ad413fea158fb119deffd0
    resource: repo://Source/ERF_IndexDefines.H
  - id: openwiki-source-46a133f6b37937cf8367c22b
    resource: repo://Source/PBL/Shoc/README.md
  - id: openwiki-source-7a0604e8df0e6108e3ad6e9c
    resource: repo://Source/TimeIntegration/ERF_AdvanceDycore.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Turbulence, diffusion and PBL schemes

Diffusive fluxes in ERF combine **molecular diffusion** (`DiffChoice`) with an optional **turbulence closure per level** (`TurbChoice`, `solverChoice.turbChoice[lev]`). The closure provides eddy viscosities and diffusivities. The diffusion operators then turn them into stress and flux divergences in the slow RHS. Code lives in `Source/Diffusion/` and `Source/PBL/`, with inputs in `Source/DataStructs/ERF_DiffStruct.H` and `ERF_TurbStruct.H`. The formulas are in `Docs/sphinx_doc/Discretizations.rst` (DNS and LES diffusion, terrain stresses, the subgrid KE equation).

## Choosing a model

| Input (per level unless noted) | Values | Notes |
|---|---|---|
| `erf.molec_diff_type` (global) | `None`, `Constant`, `ConstantAlpha` | Molecular viscosity (`dynamic_viscosity`) and diffusivities (`alpha_T`, `alpha_C`). `Constant` uses constant *dynamic* coefficients (μ and ρ₀·α with `rho0_trans`). `ConstantAlpha` uses constant *kinematic* coefficients (μ/ρ₀, α). |
| `erf.les_type` | `None`, `Smagorinsky`, `Smagorinsky2D`, `Deardorff` | `Smagorinsky2D` is mapped to Smagorinsky with `smag2d = true`, horizontal only, with `smag2d_slope_limiter` and `smag2d_kh_cap` for steep terrain. Coefficients are `Cs`, `Pr_t`, `Sc_t`, and `Ck`/`Ce` for Deardorff. |
| `erf.rans_type` | `None`, `kEqn` | k-equation RANS (Axell and Liungman stability functions, optional realizability cap). Needs the wall distance `walldist[lev]` from a Poisson solve (see [Projection and linear solvers](../dycore/projection-and-linear-solvers.md)). |
| `erf.pbl_type` | `None`, `MYJ`, `MYNN25`, `MYNNEDMF`, `YSU`, `MRF`, `NATIVE_SHOC` | `YSUNew` maps to `YSU`. `SHOC` now maps to `NATIVE_SHOC` with a warning. `EAMXX_SHOC` aborts because it was removed. |

`ComputeGhostCells`, Δt limits (`diffusive_dt_check`, `diffusive_dt_limit`, `diffusive_cfl`), and the implicit options all depend on these choices.

## Where it runs in the step

1. **Eddy diffusivities.** In `advance_dycore`, `ComputeTurbulentViscosity(dt, u, v, cons, Tau, eddyDiffs, ...)` (`ERF_ComputeTurbulentViscosity.cpp`) fills `eddyDiffs_lev[lev]` once per step from the old state:
   - **LES:** `ComputeTurbulentViscosityLES`, plus an EB variant for Smagorinsky. Smagorinsky uses the strain invariant, and Deardorff uses ρKE (`RhoKE_comp`) with a length scale from the cell size and stability.
   - **RANS:** `ComputeTurbulentViscosityRANS` for kEqn.
   - **PBL:** one of `ComputeDiffusivityMYJ`, `MYNN25`, `MYNNEDMF`, `MRF`, or `YSU` (`Source/PBL/`). These use the surface layer's u\*, θ\*, and PBL height (`ERF_PBLHeight.H`, `ERF_PBLRibCrossing.H`). Scale-aware blending is in `ERF_PBLScaleAwareBlending.H`, and the MYNN constants are in `ERF_MYNNStruct.H`.

   `EddyDiff::` components hold horizontal and vertical diffusivities for momentum, θ, KE, scalars, and moisture. They also hold the turbulent length scale, the nonlocal countergradient terms `HGAMT/HGAMQ/HGAMU/HGAMV` (MRF and YSU, stored normalized by PBL height), and the RANS diagnostics (see [State and data layout](../architecture/state-and-data-layout.md)).
2. **Strain and stress.** In `erf_slow_rhs_pre`, strain and stress are computed with per-mesh kernels: `ComputeStrain_{N,S,T,EB}` and `ComputeStress_{N,S,T,EB}`, where N means `ConstantDz`, S means `StretchedDz`, and T means terrain-fitted. Then:
   - `DiffusionSrcForMom` (or `_EB`) adds the stress divergence to the momentum RHS.
   - `DiffusionSrcForState_{N,S,T,EB}` adds scalar diffusion for ρθ, KE, and passive scalars. Moisture scalars are diffused in `erf_slow_rhs_post`.
   - The surface layer's wall fluxes replace the bottom-face stresses and fluxes (see [Surface layer](../boundaries/boundary-conditions-and-surface-layer.md)).
   - Cloud-chamber walls have their own flux and stress models (`ERF_CloudChamberWallFlux.H`, `ERF_CloudChamberWallStress.H`).
3. **TKE sources.** Deardorff, kEqn, and MYNN add shear and buoyancy production and dissipation to ρKE (`ERF_TurbKESources.H`).

## Implicit vertical diffusion

Fine vertical spacing near the ground makes explicit vertical diffusion stiff. With `erf.vert_implicit_fac` (per RK stage) greater than 0, `ERF_ImplicitPre.H` and `ERF_ImplicitPost.H` solve a column tridiagonal system (`ERF_ImplicitDiff_{N,S,T}.cpp`) for:

- θ (`implicit_thermal_diffusion`),
- u and v (`implicit_momentum_diffusion`),
- and, where enabled, TKE and moisture.

The explicit stresses get a correction `Tau_corr`, so the surface flux stays consistent with the surface layer's higher-order extrapolation. `erf.implicit_terrain_metric` also treats terrain metric cross-terms implicitly (`ERF_TerrainImplicitMetric.H`). Implicit solves need whole columns per box, which is why `no_box_split_dir = 2` is the default. Coarse-fine ghost cells for the implicit solve come from `FillCoarseFineGhostsForImplicit`. With `MidPoint`, the solve runs only in the first stage, and `RK2` disables it.

## SHOC (`Source/PBL/Shoc/`)

`pbl_type = NATIVE_SHOC` selects ERF's native implementation of the Simplified Higher-Order Closure (Bogenschutz and Krueger 2013). It's based on E3SM/EAMxx SHOC but isn't a bit-for-bit port. It covers prognostic TKE, diagnostic higher-order moments, and an assumed-PDF cloud macrophysics:

- `ShocDriver` is held per level (`native_shoc_driver[lev]`).
- `ERF::Advance` calls it **before the dycore**. It takes surface fluxes from the surface layer, updates the old state in place, and the ghost cells are refilled.
- The modules include `ERF_ShocPDF`, `ERF_ShocTKE`, `ERF_ShocMoments`, `ERF_ShocImplicit`, `ERF_ShocEnergyFixer`, and `ERF_ShocDiagnostics`.
- Transport options are in `ShocTransportStruct`.
- The old `USE_SHOC`/`USE_EAMXX_SHOC` build options are rejected, because native SHOC needs no build flag.

## Canopy turbulence

`CanopyTurbStruct` (`erf.forest_canopy_tke`, `forest_canopy_beta_p`, `forest_canopy_beta_d`, `forest_canopy_length_alpha`) and `Source/SourceTerms/ERF_CanopyTurbulence.H` and `ERF_CanopyBiophysics.H` add canopy wake production and short-circuit dissipation to ρKE. Forest drag on momentum comes from `ForestDrag` (`ERF_ForestDrag.*`, `solverChoice.do_forest_drag`, see [Source terms](../dycore/advection-and-source-terms.md)).

## Immersed walls

With immersed forcing, PBL schemes can take an immersed-surface roughness (`pbl_ib_z0`). The fraction-stress wall law masks the wall faces (`ib_wall_face13/23/33`) and supplies wall heat, moisture, and TKE values that the diffusion operators read (see [Mesh and terrain](../mesh/terrain-eb-and-immersed-boundaries.md)).

## Tests

Unit tests live in `Tests/Unit/Diffusion` and `Tests/Unit/Shoc`. They run in CI under the `unit` and `shoc` ctest labels. Regression cases such as `ABL_MOST_IMP_DIFF*` cover implicit diffusion.
