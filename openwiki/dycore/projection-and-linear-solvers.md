---
type: algorithm
title: Anelastic projection and linear solvers
description: How ERF solves the pressure Poisson equation for anelastic and pseudo-incompressible levels and for the initial velocity projection. Covers project_momenta's flow, region-by-region solves, solver selection by mesh type (FFT, flat MLMG, hybrid FFT for stretched meshes, FFT-preconditioned GMRES or MLTerrainPoisson on terrain, EB MLMG, immersed-forcing GMRES/MLMG), Neumann-face handling, tolerances, and the Poisson wall-distance solve.
tags: [projection, poisson, linear-solvers, fft, mlmg, gmres, anelastic, pseudo-incompressible]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-35c93105bb5e0925301dbdcc
    resource: repo://Docs/sphinx_doc/LinearSolvers.rst
  - id: openwiki-source-f25df579c52640ae5b1eb3f5
    resource: repo://Source/LinearSolvers/ERF_PoissonSolve.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Anelastic projection and linear solvers

Anelastic and pseudo-incompressible levels don't get pressure from an equation of state. Instead, at the end of every RK stage the momenta are **projected**: a Poisson equation is solved for a pressure update φ, and the momenta are corrected by −Δt∇φ so that ∇·(ρ₀u) = 0 (anelastic) or the pseudo-incompressible constraint holds. The same machinery projects the **initial velocity** (`erf.project_initial_velocity`) on any level, and solves for the **wall distance** that RANS models use. Code lives in `Source/LinearSolvers/`, and the user documentation is in `Docs/sphinx_doc/LinearSolvers.rst`.

## Entry points

| Function | File | When |
|---|---|---|
| `ERF::project_momenta(lev, time, dt, mom, apply_if_drag)` | `ERF_PoissonSolve.cpp` | End of every stage on non-compressible levels (`no_substep_fun`, see [MRI integrator](mri-integrator-and-acoustic-substepping.md)) |
| `ERF::project_initial_velocity(lev, time, dt)` | `ERF_PoissonSolve.cpp` | Initialization, when requested |
| `ERF::project_velocity_tb` | `ERF_PoissonSolve_tb.cpp` | Projection with thin immersed bodies |
| `ERF::poisson_wall_dist`, `make_wall_dist` | `ERF_PoissonWallDist.cpp` | Wall distance for RANS (`walldist[lev]`) |

## `project_momenta` flow

1. **Inflow faces.** Impose inflow velocities and rebuild the momenta from them with `VelocityToMomentum`. This happens *before* the coarse-fine fill, because rebuilding rewrites every valid face (#5267).
2. **Coarse-fine faces.** On `lev > 0`, fill the momenta on coarse-fine faces from the coarser level (`FillSetHorizontalMomentaCF`, `FillSetZMomentumCF`, in `ERF_CoarseFineFaces.cpp`). Those faces become Neumann faces of the solve, so the fine level keeps the coarse normal flux.
3. **Right-hand side.** Compute the RHS with `compute_divergence` (`ERF_ComputeDivergence.cpp`). It uses the face areas, the Jacobian, and the map factors: on map-projected grids the RHS is divided by m_x·m_y. Pseudo-incompressible levels form the divergence of β·ρu with β = ρ₀θ₀/ρ and add the non-advective ρθ tendency (`pi_adv_rt`, `pi_src`).
4. **Regions.** Split the level into **regions** (`make_subdomains`): sets of connected patches, grouped across periodic boundaries. Each region is solved on its own.
5. **Solve.** Choose a solver per region (below), then impose BCs on φ (`ImposeBCsOnPhi.cpp`).
6. **Correct.** Correct the momenta with the returned face fluxes (Δt∇φ). Accumulate `pp_inc[lev] += φ/Δt` (the pressure increment) and update `gradp`. With implicit immersed drag (`apply_if_drag`), the correction is σΔt∇φ (`make_if_projection_sigma`, `ERF_ImmersedProjection.cpp`).
7. **Diagnostics.** With `mg_verbose`, recompute the divergence after the solve to check it.

## Solver selection

The dispatch is inside `ERF::project_momenta` (`ERF_PoissonSolve.cpp`). It first asks `projection_uses_terrain_solver(lev)`, which is true on terrain-fitted (`VariableDz`) meshes, with non-unit map factors, and **always on pseudo-incompressible levels**. Their operator div(β∇φ) has a variable coefficient, which the terrain solver takes through its face-area factors, so they never use the constant-coefficient FFT or flat multigrid paths. EB levels never use the terrain solver.

| Mesh / situation | Solver |
|---|---|
| `ConstantDz`, no terrain | `solve_with_fft` when `erf.use_fft` and built with FFT; otherwise `solve_with_mlmg` (AMReX MLMG). MLMG is also used for non-rectangular unions of boxes and for regions that wrap a periodic boundary. On anisotropic cells MLMG coarsens directions separately. |
| `ConstantDz` with immersed forcing and implicit drag | `solve_with_if_gmres` (`ImmersedPoisson` operator) or `solve_with_if_mlmg` |
| `StretchedDz`, flat bottom | Hybrid FFT: 2D lateral FFTs plus a tridiagonal vertical solve (`solve_with_fft`). It needs a rectangular region and a non-periodic z, and falls back to `solve_with_flat_mlmg` for non-rectangular regions. |
| Terrain solver needed (terrain-fitted, non-unit map factors, or pseudo-incompressible) | Chosen by `erf.terrain_poisson_solver`. `gmres_fft`, the default, is GMRES with ERF's 19-point terrain operator (`ERF_TerrainPoisson.*`, `ERF_TerrainPoisson_3D_K.H`), preconditioned by the hybrid FFT. It needs `ERF_USE_FFT` and a rectangular region (`solve_with_gmres`). `mlmg` uses `amrex::MLTerrainPoisson` with horizontal-only coarsening and exact column solves (`solve_with_terrain_mlmg`). `gmres_mlmg` is GMRES preconditioned by that multigrid. |
| Flat terrain marked as terrain-fitted | Treated as stretched (`solve_with_flat_mlmg` or FFT) |
| `EB` | `solve_with_EB_mlmg` (`ERF_SolveWithEBMLMG.cpp`) |

Other constraints and behaviors:

- A refined terrain-fitted level whose patches meet across a periodic boundary stops the run.
- With `gmres_fft`, a refined region that touches only one end of a periodic direction also stops, because the FFT preconditioner can't mix BC types there.
- Per level, `build_fft_solvers` caches the FFT solvers.

## Neumann faces on terrain

On terrain-fitted meshes, faces that let no correction through are treated as Neumann faces with **zero total flux**: walls, inflow, symmetry, coarse-fine faces, and every lateral face with real-data BCs. Only periodic and Dirichlet (`Outflow`/`Open`) faces are excluded. An even mirror alone isn't enough when coordinate surfaces slope, because the cross-metric term still carries flux. The singular problem is made solvable by removing the J-weighted mean of the RHS, or J/(m_x m_y) with map factors. This changed in erf-model/ERF#4279. Before that, refined levels over sloping terrain drifted.

## Tolerances

`erf.poisson_reltol` and `erf.poisson_abstol` mean different things per solver. `mlmg` stops on max(J × residual). The GMRES variants stop on the 2-norm of the residual, J-scaled for `gmres_mlmg` and unscaled for `gmres_fft`. At equal settings, `mlmg` leaves roughly 10× more divergence on the documented hill cases, so tighten its tolerances when that matters.

## Coarse-fine coupling for projected levels

`ERF_CoarseFineFaces.cpp` also implements the coarse-fine momentum and mass-flux matching that keeps anelastic AMR conservative:

- `RegisterCoarseMomentumCF` and `RegisterCoarseZMomentumCF`.
- `average_down_mass_flux`.
- `cf_anelastic_record` and `cf_anelastic_stage_registration`, which register stage fluxes on the coarse level so the fine level's boundary fluxes sum to them.
- Cached `CFZFaceLayout` z-face layouts.

See [AMR and FillPatch](../mesh/amr-refinement-and-fillpatch.md).

## Extending

To add a solver, add a `solve_with_*` member, declared in `ERF.H` next to the existing ones. Select it in the dispatch block of `ERF::project_momenta`, and make sure it returns face fluxes in the same form (Δt∇φ weighted by face area and map factor) so the shared momentum correction and `gradp` update work unchanged.
