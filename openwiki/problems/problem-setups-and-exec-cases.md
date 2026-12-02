---
type: workflow
title: Problem setups and Exec cases
description: How ERF defines a problem and where example cases live. Covers the single Problem class in Exec/ERF_Prob.cpp built on ProblemBase, runtime dispatch on erf.prob_name to the header fragments in Source/Prob (initial perturbations and velocities, hydrostatic density, Rayleigh profiles, time-dependent sources, subsidence and geostrophic profiles), custom terrain hooks, prob.* inputs, the Exec/RegTests and Exec/CanonicalTests input decks, and how to add a new problem.
tags: [problems, prob_name, initial-conditions, exec, regtests, canonical-tests, examples]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-dff51dda0927cdfb739063e5
    resource: repo://Docs/sphinx_doc/ProblemInputs.rst
  - id: openwiki-source-676e4f178b8cfba516a01bdb
    resource: repo://Exec/ERF_Prob.cpp
  - id: openwiki-source-3690b3466ba12b75774003c7
    resource: repo://Exec/ERF_Prob.H
  - id: openwiki-source-d939aef1a01c8e171f8cdf70
    resource: repo://Source/ERF_ProbCommon.H
  - id: openwiki-source-ff872edd707c700f6353dfed
    resource: repo://Source/Prob/ERF_ProblemDispatch.H
  - id: openwiki-source-bf0f64b6dc11fbeb8f317772
    resource: repo://Tests/ERFTestHelpers.cmake
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Problem setups and Exec cases

ERF builds **one executable** (`erf_exec`) for every problem. Problem-specific behavior is selected at run time with **`erf.prob_name`**. Each problem is a set of header fragments in `Source/Prob/`, compiled into the single `Problem` class in `Exec/ERF_Prob.cpp`. Example and validation decks live in `Exec/RegTests/` and `Exec/CanonicalTests/`.

## `ProblemBase` and `Problem`

`ProblemBase` (`Source/ERF_ProbCommon.H`) declares the hooks ERF calls during initialization and time stepping. Most hooks have a default:

| Hook | When ERF calls it | Purpose |
|---|---|---|
| `erf_init_dens_hse*`, `erf_init_const_dens*_hse` | Base-state construction (`initHSE`) | Problem-defined hydrostatic density, pressure, and θ profiles |
| `init_custom_pert(bx, state, state_pert, r_hse, p_hse, z_nd, z_cc, z_sfc_nd, geom, mf, sc, lev)` | `init_only` → `init_custom`, for every `init_type` except NCFile | Add perturbations to the background cell state (θ bubbles, moisture, scalars) |
| `init_custom_pert_vels(...)` | Same | Set face velocities |
| `erf_init_rayleigh(...)` | `ERF_InitRayleigh.cpp` | Rayleigh damping reference profiles |
| `update_rhotheta_sources`, `update_rhoqt_sources` | Each stage, `make_sources` | Time-dependent large-scale heating and moistening |
| `update_w_subsidence` | Each stage, `make_mom_sources` and `make_sources` | Subsidence profile |
| `update_geostrophic_profile` | Each stage, `make_mom_sources` | Height- and time-dependent geostrophic wind |
| `init_terrain_surface`, `init_my_custom_terrain`, `init_custom_terrain`, `terrain_is_specified`, `compute_terrain_velocity` | Terrain setup and moving terrain | Terrain from files or analytic shapes (see [Mesh and terrain](../mesh/terrain-eb-and-immersed-boundaries.md)) |

`class Problem : public ProblemBase` (`Exec/ERF_Prob.H`) is declared by `#include`-ing `Prob/ERF_InitDensityHSE.H`, `ERF_InitCustomPert.H`, `ERF_InitRayleighDamping.H`, and `ERF_UpdateSources.H` inside the class body. `ERF_Constructors.cpp` creates it through `amrex_probinit(problo, probhi)`. On non-`ConstantDz` meshes, the vertical extent passed in comes from the stretched or terrain z-levels.

The constructor reads `prob.rho_0`, `prob.p_inf`, and `prob.T_0`. `rho_0` is derived from `p_inf` and `T_0` when only `p_inf` is given. The cloud-chamber problem also parses its own configuration.

## Dispatch on `erf.prob_name`

Inside each `Problem::` method, `erf.prob_name` is lower-cased and compared against a list of names. The matching fragment is textually `#include`d:

```cpp
if (my_prob_name_ci == "abl") {
#include "Prob/ERF_InitCustomPert_ABL.H"
} else if (my_prob_name_ci == "density current") {
#include "Prob/ERF_InitCustomPert_DensityCurrent.H"
} ...
```

Because the fragments are pasted into member functions, they can't carry their own includes. `ERF_Prob.cpp` includes the constants and helpers they need (`ERF_Constants.H`, `ERF_MicrophysicsConstants.H`, `ERF_TerrainMetrics.H`, `ERF_EOS.H`, `ERF_HashRNG.H`, and others).

Recognized names include:

- **Boundary layers and canonical flows:** `abl`, `constant_rhotheta_src`, `ekman spiral`, `couette flow`, `poiseuille flow`, `stokes second problem`, `taylor-green vortex`, `flow in a box`, `turbulent inflow`, `scalar advection/diffusion`.
- **Convection and bubbles:** `density current`, `bubble`, `multispecies bubble`, `squallline`, `supercell`, `acoustic energy`.
- **Vortices:** `advecting isentropic vortex`, `stationary isentropic vortex`.
- **Cloud and large-scale forcing cases:** `bomex`, `rico`, `gate`, `dycoms2rf01`, `dycoms2rf02`, `sinusoidalmassflux`, `sdm_congestus3d`, `sdm_congestus3d_cold`, `cloud chamber`.
- **Terrain and obstacles:** `flow over witch of agnesi hill`, `flow over schar mountain`, `terrain - 2d cylinder`, `terrain - 3d hemisphere`, `moving terrain`, `bellforest`, `eb poiseuille`, `eb square cylinder`, `perlin07`.
- **Particles:** `particles over flat ground`, `particles over witch of agnesi hill`.
- **Other:** `anelastic wall diffusion`, `data_assimilation_isv`, `slm`, `wps`, `metgrid`, and `userdefined`. `userdefined` is the template to copy (`ERF_InitCustomPert_UserDefined.H`, `ERF_InitCustomPertVels_UserDefined.H`).

`Source/Prob/ERF_ProblemDispatch.H` maps names to special velocity initializers (cloud chamber, user-defined). `ERF_ProbHeights.H` and `ERF_MoistPerturbation.H` are shared helpers. Source updates follow the naming pattern `ERF_UpdateRhoThetaSources_<Case>.H`, `ERF_UpdateRhoQtSources_<Case>.H`, `ERF_UpdateWSubsidence_<Case>.H`, and `ERF_UpdateGeostrophicProfile_<Case>.H`.

### `prob.*` inputs

Inputs with the `prob.` prefix belong to the selected problem, and the same name can mean different things in different problems. A `prob.` key the problem doesn't read is silently ignored. `Docs/sphinx_doc/ProblemInputs.rst` indexes which keys each `Source/Prob` setup reads. The authoritative defaults are on the `pp.query` lines in the headers.

## Example decks

| Directory | Contents |
|---|---|
| `Exec/RegTests/` | Small verification cases, such as `Bubble`, `DensityCurrent`, `IsentropicVortex`, `ScalarAdvDiff`, `TaylorGreenVortex`, `Couette_Poiseuille`, `WitchOfAgnesi`, `MovingTerrain`, `EB_*`, `ImmersedForcingTest`, `ParticleTests`, `SDM_Congestus3D*`, `Radiation`, `NoahMP_Ideal`, `MetGrid`, `WPS_Test`, `InitFromNCFile`, `TurbulentInflow`, and `BellForest`. Each directory holds `inputs_*` decks and supporting files such as input soundings and terrain. |
| `Exec/CanonicalTests/` | Larger science cases: `ABL` (MOST, Deardorff, MYNN, GABLS1, canopy, samplers), `Bomex`, `RICO`, `DYCOMS2RF01`, `GATE`, `SquallLine_2D`, `SuperCell_3D`, `Hurricanes`, `Idealized_Terrain`, `Real_Terrain`, `Radiation`, `SEB`, `EkmanSpiral`, `Channel_DNS`, `Canonical_LES`, and `Canonical_RANS` |

Run a deck with `erf_exec inputs_xxx [key=value ...]`. The CTest regression suite doesn't read these directories directly. Each test has its own copy of the deck under `Tests/test_files/<TestName>/` (see [Testing](../testing/regression-and-unit-tests.md)).

GNU Make users can build in a problem directory with its own `GNUmakefile` and `Make.package` (`ERF_PROBLEM_DIR`). `Exec/GNUmakefile` builds the shared `Exec/ERF_Prob.cpp`. A parent CMake project can supply its own problem file through `erf_setup_executable` (see [Building](../operations/building.md)).

## Adding a problem

1. Pick a lower-case `erf.prob_name` string.
2. Add `Source/Prob/ERF_InitCustomPert_<Case>.H`, and `ERF_InitCustomPertVels_<Case>.H` if needed. Start from the `UserDefined` fragments. Read `prob.*` inputs with defaults on the same line.
3. Add `else if (my_prob_name_ci == "<name>") { #include ... }` branches to the matching `Problem::` methods in `Exec/ERF_Prob.cpp`, including the source-update methods if the case has forcing.
4. If the case needs custom terrain, implement it through the terrain hooks.
5. Add an inputs deck under `Exec/RegTests/<Case>/` and, for CI coverage, a `Tests/test_files/<Case>/` copy, a gold file in `Tests/ERFGoldFiles/<Case>/`, and an `add_test_r` line in `Tests/CTestList.cmake`.
6. Document new `prob.*` keys in `Docs/sphinx_doc/ProblemInputs.rst`.
