---
type: subsystem
title: Advection schemes and source terms
description: How ERF builds the advective and forcing parts of the slow right-hand side. Covers the advection type choices per variable class, interpolation functors (centered, upwind, WENO), mesh-specific momentum advection kernels, and the assembly of cell-centered and momentum source terms (buoyancy, pressure gradient, Coriolis, geostrophic and ABL drivers, subsidence, Rayleigh damping, sponges, numerical diffusion, canopy drag, nudging, immersed forcing, mass flux).
tags: [advection, weno, interpolation, source-terms, buoyancy, coriolis, sponge, rayleigh, numerical-diffusion]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-90ef268418dea8a7d924fee7
    resource: repo://Source/Advection/ERF_AdvectionSrcForMom_T.H
  - id: openwiki-source-a47cd020047282fce5b2bd83
    resource: repo://Source/Advection/ERF_AdvectionSrcForMom.cpp
  - id: openwiki-source-3e695dbe08940a576bbcd0a2
    resource: repo://Source/Advection/ERF_AdvectionSrcForState.cpp
  - id: openwiki-source-b592e9dbe5244cdde15aa4ac
    resource: repo://Source/DataStructs/ERF_AdvStruct.H
  - id: openwiki-source-855e14db2c9a25539d37d3f2
    resource: repo://Source/DataStructs/ERF_DampingStruct.H
  - id: openwiki-source-a29d982dcf2854bdb65d1237
    resource: repo://Source/DataStructs/ERF_DataStruct.H
  - id: openwiki-source-e4ad6eab90bc907071a2f888
    resource: repo://Source/DataStructs/ERF_SpongeStruct.H
  - id: openwiki-source-aa9526a47eebfff90e1ddafb
    resource: repo://Source/SourceTerms/ERF_MakeMomSources.cpp
  - id: openwiki-source-c94e0dd15ff8d251f182e501
    resource: repo://Source/SourceTerms/ERF_MakeSources.cpp
  - id: openwiki-source-eddd45f2b4f902b6ab65ce0d
    resource: repo://Source/TimeIntegration/ERF_TI_slow_rhs_pre.H
  - id: openwiki-source-7683a1195daab15d433c28ba
    resource: repo://Source/Utils/ERF_Interpolation_UPW.H
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Advection schemes and source terms

The slow right-hand side (RHS) of each Runge-Kutta stage is assembled in `erf_slow_rhs_pre` and `erf_slow_rhs_post` (see [MRI integrator](mri-integrator-and-acoustic-substepping.md)). This page covers the two biggest ingredients, **advection** and **source terms**. The stress divergence and turbulent fluxes are in [Turbulence, diffusion and PBL](../physics/turbulence-diffusion-and-pbl.md).

## Advection

### Choosing schemes

`AdvChoice` (`Source/DataStructs/ERF_AdvStruct.H`) reads six independent choices, horizontal and vertical for each of three variable classes:

| Key | Applies to |
|---|---|
| `erf.dycore_horiz_adv_type`, `erf.dycore_vert_adv_type` | Momenta, ρ, and ρθ |
| `erf.dryscal_horiz_adv_type`, `erf.dryscal_vert_adv_type` | TKE and passive scalars |
| `erf.moistscal_horiz_adv_type`, `erf.moistscal_vert_adv_type` | Moisture variables |

Accepted values map onto `enum struct AdvType` (`Source/ERF_IndexDefines.H`): `Centered_2nd`, `Upwind_3rd` (alias `Blended_3rd4th`), `Upwind_3rd_SL`, `Centered_4th`, `Upwind_5th` (alias `Blended_5th6th`), `Centered_6th`, `WENO3`, `WENOZ3`, `WENO5`, `WENOZ5`, `WENOMZQ3`, `WENO7`, and `WENOZ7`. The upwind schemes take a blending fraction, `*_upw_frac`, that controls how much upwinding is added, following Sauer and Muñoz-Esparza (2020). The formulas are in `Docs/sphinx_doc/Discretizations.rst`. The widest scheme chosen sets the ghost-cell count (`ComputeGhostCells`, see [State and data layout](../architecture/state-and-data-layout.md)).

### Interpolation functors

Face values come from small GPU functor structs:

- `Source/Utils/ERF_Interpolation_UPW.H`: `CENTERED2`, `UPWIND3`, `UPWIND3SL`, `CENTERED4`, `UPWIND5`, `CENTERED6`, and `UPWINDALL`.
- `ERF_Interpolation_WENO.H` and `ERF_Interpolation_WENO_Z.H`: the WENO and WENO-Z variants.

Each provides `InterpolateInX/Y/Z`. The advection kernels are templates over a horizontal and a vertical interpolator (`template<typename InterpType_H, typename InterpType_V>` in `Source/Advection/ERF_AdvectionSrcForMom_T.H` and `ERF_AdvectionSrcForScalars.H`). The `AdvType` choice is dispatched once per call into a concrete template instantiation, so the inner loop has no runtime branching on scheme.

### Kernels

| Function | File | Role |
|---|---|---|
| `AdvectionSrcForRho` | `ERF_AdvectionSrcForState.cpp` | Continuity RHS. It also stores the face mass fluxes that later advect every scalar consistently. |
| `AdvectionSrcForScalars` | `ERF_AdvectionSrcForState.cpp`, `ERF_AdvectionSrcForScalars.H` | ρθ, TKE, scalars, and moisture, advected with the stored mass fluxes |
| `AdvectionSrcForMom` | `ERF_AdvectionSrcForMom.cpp` | Dispatches on mesh: `_ConstantDz`, `_StretchedDz`, `_TF` (terrain-fitted, using Ω, the contravariant vertical momentum), or `_EB` |
| `AdvectionSrcForOpenBC_*` | `ERF_AdvectionSrcForOpenBC.cpp` | Special normal and tangential treatment at `open` lateral boundaries |
| `EBAdvectionSrcFor*` | `Source/EB/` | Cut-cell versions, followed by state redistribution |

Momentum advection is called from `erf_slow_rhs_pre`. ρ and ρθ are advected there too. The remaining "slow" scalars (TKE, passive scalars, moisture) are advected in `erf_slow_rhs_post`, using momenta that depend on the integrator:

- With acoustic substepping, the stage momenta plus the substep-averaged perturbation momenta.
- For anelastic and pseudo-incompressible levels, the momenta of the same stage state.

`Docs/sphinx_doc/TimeAdvance.rst` ("Momenta that Advect the Scalars") explains why: pairing a scalar with momenta from a different time makes it first-order in time. Near walls, high-order vertical stencils fall back to lower order (`WallInterpType`, `Centered_2nd`/`Centered_4th` at the first faces).

## Source terms

Source terms are assembled each RK stage inside the `slow_rhs_pre` lambda (`Source/TimeIntegration/ERF_TI_slow_rhs_pre.H`) by four calls:

1. **`make_sources`** (`Source/SourceTerms/ERF_MakeSources.cpp`) fills `cc_src` for cell-centered variables. In order:
   1. User or problem-defined ρθ and ρq_t sources (`Prob/ERF_UpdateRhoThetaSources_*.H`, `ERF_UpdateRhoQtSources_*.H`).
   2. Radiative heating from `qheating_rates`. This is added only on slow steps, from rates computed with the old state.
   3. Rayleigh damping of θ.
   4. Large-scale forcing of ρθ and ρQ1 (`LargeScaleForcingData`).
   5. Subsidence of ρθ and ρQ1.
   6. Numerical diffusion (currently inactive, see below).
   7. Sponge zones.
   8. Turbulent inflow perturbation (`perturbation_type = source`).
   9. Nudging toward the input sounding, then canopy wake production and dissipation for ρKE.
   10. Immersed forcing for terrain and buildings, then the four-stream radiation source.

   After `make_sources`, the stage adds the localized mass source (`erf.mass_source`, `ERF_MassSource.H`), the fire heat flux, and similar coupling terms. `make_sources` resets `cc_src` every stage.
2. **`make_buoyancy`** (`ERF_MakeBuoyancy.cpp`) computes the z-momentum buoyancy as its own field. Per-level `erf.buoyancy_type` 1–4 chooses among expressions in ρ′, θ′, and moisture. Type 1, the default, is −(ρ−ρ₀)g. Anelastic levels force `fixed_density = 1`. Pseudo-incompressible levels force `fixed_density = 0` and buoyancy type 1.
3. **`make_mom_sources`** (`ERF_MakeMomSources.cpp`) fills `xmom_src`, `ymom_src`, and `zmom_src`. In order:
   1. Coriolis, assuming east is +x and north is +y, with latitude-dependent factors on real-data grids.
   2. Rayleigh damping.
   3. Geostrophic forcing, constant or height-dependent (`Prob/ERF_UpdateGeostrophicProfile_*.H`), or the `abl_driver_type` options `PressureGradient` and `GeostrophicWind`.
   4. Subsidence (`Prob/ERF_UpdateWSubsidence_*.H`).
   5. Nudging toward the input sounding.
   6. Numerical diffusion (currently inactive).
   7. Sponge.
   8. Forest canopy drag (`ERF_ForestDrag.*`, `ERF_CanopyTurbulence.H`).
   9. Immersed forcing for terrain and buildings (`ERF_ImmersedForcing.*`).
   10. Constant mass flux enforcement.

   Wind-farm and structure-model momentum sources are added separately (see [Wind farms](../physics/wind-farm-parametrizations.md)).
4. **Pressure gradient.** `make_gradp_pert` and `compute_gradp` (`ERF_MakeGradP.cpp`) compute the face pressure gradient (stored in `gradp`). On terrain, `erf.gradp_type` selects `ChainRule` or `HydrostaticHybrid`. `use_pert_pres_gradient` chooses between the perturbation pressure and the full pressure for the horizontal gradient.

### Damping and sponges

- **Rayleigh damping** (`DampingChoice`): `erf.rayleigh_damp_U/V/W/T`, a depth, and a strength. `erf.rayleigh_damping_type` selects `SlowExplicit`, `SlowImplicit`, `FastExplicit`, or `FastImplicit`. The fast variants act inside the acoustic substep. Reference profiles and the sin² taper are set up in `Source/Initialization/ERF_InitRayleigh.cpp` and `Prob/ERF_InitRayleighDamping.H`.
- **Sponges** (`SpongeChoice`): `erf.sponge_type = Standard | Input_Sponge` with `sponge_strength` and per-face extents. Each variable (density, ρθ, moisture, velocities) is relaxed toward constant targets (`ApplySpongeZoneBCs.cpp`) or toward profiles from a sponge file (`ApplySpongeZoneBCs_ReadFromFile.cpp`, `InputSpongeData`).
- **Real-data relaxation zone**: see [Boundary conditions](../boundaries/boundary-conditions-and-surface-layer.md).

### Other sources

- `ERF_NumericalDiffusion.*`: 6th-order numerical diffusion. **It's currently deactivated.** `erf.num_diff_coeff` must be 0, a nonzero value aborts, and `use_num_diff` is forced to false (erf-model/ERF#5246). The code paths in `make_sources` and `make_mom_sources` remain in place for when it's re-enabled.
- `ERF_AddMoistNudgingTerms.cpp`: moisture nudging. Observation nudging lives in `Source/ObsNudging/` (see [Initialization](../integrations/real-data-initialization.md)).
- `ERF_AddThinBodySources.cpp`: thin immersed bodies (zero-flux faces).
- `ERF_ApplyBndryForcing_Forecast.cpp`: relaxation of momenta toward the initial state near lateral boundaries. `make_mom_sources` calls it within its sponge step.

## Extending

- **New advection scheme.** Add an `AdvType` value, a string mapping in `ERF_AdvStruct.H`, and an interpolation functor. Extend the template dispatch in the advection kernels, and update `ComputeGhostCells` if the stencil is wider.
- **New source.** Add it to `make_sources` or `make_mom_sources`, keeping the numbered ordering comments. A problem-specific forcing usually belongs in a `Prob/ERF_Update*` fragment selected by `erf.prob_name` (see [Problem setups](../problems/problem-setups-and-exec-cases.md)).
