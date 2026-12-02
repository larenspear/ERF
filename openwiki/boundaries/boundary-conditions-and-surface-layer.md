---
type: subsystem
title: Boundary conditions, inflow and the surface layer
description: How ERF parses and imposes domain boundary conditions through the ERFPhysBCFunct functors. Covers inflow values, profiles and non-reflecting inflow, boundary-plane files from precursor runs, real-data lateral forcing from wrfbdy/erfbdy with the relaxation zone, turbulent inflow perturbations, and the Monin-Obukhov surface layer that supplies bottom fluxes.
tags: [boundary-conditions, physbcfunct, inflow, wrfbdy, erfbdy, most, surface-layer, bndry-planes]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-eb08358cdd076361619e4fef
    resource: repo://Source/BoundaryConditions/ERF_MOSTStress.H
  - id: openwiki-source-9028a5143f7cf5a6038c08d7
    resource: repo://Source/BoundaryConditions/ERF_PhysBCFunct.cpp
  - id: openwiki-source-f3f9cd96e56d60d028535ef2
    resource: repo://Source/BoundaryConditions/ERF_SurfaceLayer.H
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-62d60440b5e07ac9c65e2d36
    resource: repo://Source/Initialization/ERF_InitBCs.cpp
  - id: openwiki-source-aec6d44fb9abe18e22d31454
    resource: repo://Source/TimeIntegration/ERF_Advance.cpp
  - id: openwiki-source-c2bea7cf1b7e304584e05e43
    resource: repo://Source/TimeIntegration/ERF_TimeStep.cpp
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Boundary conditions, inflow and the surface layer

Domain boundaries in ERF have three parts:

1. A **boundary type** for each face, read from the inputs into `phys_bc_type` and translated to AMReX `BCRec`s.
2. **Physical boundary functors** (`ERFPhysBCFunct_*`) that fill ghost cells whenever a FillPatch runs.
3. **Flux-type boundaries.** The surface layer (MOST) and the real-data relaxation zone act through diffusive fluxes or right-hand-side (RHS) terms rather than through ghost values.

Code lives in `Source/BoundaryConditions/`, `Source/Initialization/ERF_InitBCs.cpp`, `Source/IO/ERF_ReadBndryPlanes.*`/`ERF_WriteBndryPlanes.*`, and `Source/Utils/ERF_InteriorGhostCells.cpp`. User documentation is in `Docs/sphinx_doc/BoundaryConditions.rst` and `InflowTurbulenceGeneration.rst`.

## Parsing face types (`ERF::init_bcs`)

`init_bcs()` reads `erf.<face>.type` for `xlo`, `xhi`, `ylo`, `yhi`, `zlo`, and `zhi`. If the prefixed form is absent, it falls back to the bare `<face>.type` (for example `xlo.type`). It maps each type onto the `ERF_BC` enum (`Source/ERF_IndexDefines.H`):

| Input `type` | `ERF_BC` | Notes |
|---|---|---|
| `symmetry` | `symmetry` | Reflect-odd normal velocity, reflect-even everything else |
| `outflow` | `outflow` | First-order extrapolation (`foextrap`) |
| `ho_outflow` | `ho_outflow` | Higher-order extrapolation |
| `open` | `open` | Lateral faces only. The code asserts against `zlo` and `zhi`. |
| `inflow`, `inflow_outflow` | `inflow`, `inflow_outflow` | Dirichlet (`ext_dir`) values from `<face>.velocity`, `density`, `theta`, `scalar`, `qv`, `qc`, and `KE`, or from a `dirichlet_file`/`inflow_profile` |
| `noslipwall`, `slipwall` | `no_slip_wall`, `slip_wall` | Wall scalar values can be Dirichlet, primitive Dirichlet, or Neumann |
| `surface_layer` | `surface_layer` | Impenetrable wall plus MOST fluxes. Valid only at `zlo`; ERF aborts otherwise. |
| (periodic) | `periodic` | Set by `geometry.is_periodic`, no keyword |

With real-data boundaries (`solverChoice.use_real_bcs`), every lateral face is forced to `outflow`, because the real-data machinery supplies the boundary values instead. In anelastic or pseudo-incompressible runs, `<face>.density` is only allowed on walls. The mapping of each type to AMReX math BCs (`ext_dir`, `foextrap`, `hoextrap`, `reflect_*`, and the ERF-specific `neumann`) is tabulated in the Sphinx docs.

For more inflow detail:

- `nonreflecting = true` on an inflow face switches ρθ from `ext_dir` to `foextrap`, so outgoing acoustic waves leave the domain.
- On a terrain-fitted mesh, inflow profiles follow the local terrain height. Extrapolating faces next to sloping terrain rebuild the ghost base state at the ghost-cell height and extrapolate perturbations, so a hydrostatic atmosphere at rest stays at rest.
- In a compressible run, inflow scalars are converted to conserved form with the face density.

## Ghost-cell filling: `ERFPhysBCFunct_*`

Each level has five functors (`physbcs_cons`, `physbcs_u`, `physbcs_v`, `physbcs_w`, `physbcs_base`), built in `ERF::make_physbcs` (`Source/ERF_MakeNewArrays.cpp`) and implemented in `ERF_PhysBCFunct.cpp` and `ERF_BoundaryConditions{Cons,Xvel,Yvel,Zvel,BaseState}.cpp`. Each `operator()`:

1. Calls `FillBoundary` for periodic and interior ghosts.
2. Calls `impose_lateral_*_bcs` on x and y faces. For extrapolating faces next to terrain, it uses `impose_lateral_cons_pert_extrap` with the base state.
3. Calls `impose_vertical_*_bcs` on the z faces. This uses `z_phys_nd` and the map factors so wall-normal conditions are correct on terrain.
4. Fills real-data and boundary-plane ghost values where configured (`fill_from_realbdy`, `fill_from_bndryregs`).

AMReX's `FillPatchSingleLevel` and `FillPatchTwoLevels` call these functors from `ERF::FillPatch*` (see [AMR and FillPatch](../mesh/amr-refinement-and-fillpatch.md)). `physbcs_base_new` exists for moving terrain.

## Time-dependent boundary data

### Boundary planes from a precursor run

- **Writing.** `erf.output_bndry_planes = 1` with `erf.bndry_output_planes_file`, an interval or period, and a start time makes `WriteBndryPlanes` (`m_w2d`) save planes of the state each step. `ERF::write_bndry_planes` drives it.
- **Reading.** `erf.input_bndry_planes = 1` with `erf.bndry_file` creates `ReadBndryPlanes` (`m_r2d`) in `InitData_pre`. Every coarse step, `Evolve` calls `m_r2d->read_input_files(time, dt, m_bc_extdir_vals)`, so the data spanning the step is in memory. The BC functors then interpolate it in time.
- Planes are stored by BC slot (`ReadBndryPlanes::plane_slot`), so all passive scalars share one plane.
- ERF aborts if the input and output plane folders resolve to the same directory. The run would otherwise overwrite the planes it's reading.

### Real-data lateral boundaries (wrfbdy, erfbdy, metgrid)

With `init_type = WRFInput` or `Metgrid` and real boundaries enabled:

- **Streaming.** At level 0, `ERF::timeStep` reads only the wrfbdy (NetCDF) or erfbdy (AMReX-native) time slices the step needs (`read_and_convert_from_wrfbdy` / `read_from_erfbdy`). It frees slices once the run is past them, except slice 0, which spatial interpolation still uses.
- **Specified and relaxation zones.** `erf.real_width` sets the total width of the specified zone plus the relaxation zone. `realbdy_compute_interior_ghost_rhs` (`Source/Utils/ERF_InteriorGhostCells.cpp`) sets boundary-normal values in the specified zone. In the relaxation zone it adds the nudging term G = ξ²(ψ_BDY − ψ*)/(A·Δt), where `A = erf.bdy_nudge_factor` (default 10).
- **Relaxed variables.** θ, q_v, u, and v are relaxed. ρ is also relaxed for compressible WRFInput boundaries when `erf.use_wrf_bdy_density` is on, which is the default for FullyCompressible runs. Hydrometeors other than vapor are set to zero in the ghost cells.
- **Fine levels.** `fine_compute_interior_ghost_rhs` handles the equivalent coarse-fine forcing.
- **erfbdy files.** `erf.write_erfbdy` writes an AMReX-native copy of the boundary data. Metgrid runs require this file, so the option defaults to true for them. `erf.use_erfbdy` reads that copy back. An erfbdy file records its domain, and ERF aborts if the domain doesn't match. It doesn't record which wrfbdy file it came from, so regenerate it when the source changes.

A lower-boundary file (`erf.nc_low_file`, wrflowinp) streams SST and TSK the same way, feeding the surface layer and finer levels. See [Initialization and real-data workflows](../integrations/real-data-initialization.md).

## Turbulent inflow perturbations

`erf.perturbation_type` (`source`, `direct`, `CPM`, `CPM_W`) uses `TurbulentPerturbation` (`Source/DataStructs/ERF_TurbPertStruct.H`) to trip turbulence near inflow faces:

- **`source` and `direct`.** The box perturbation method of DeLeon et al. (2018) perturbs ρθ. `source` adds the perturbation as a source term. `direct` adds `rate × dt` to ρθ at the start of every step.
- **`CPM` and `CPM_W`.** Cell perturbation methods add an increment once per refresh. `CPM_W` perturbs w.

`ERF::Advance` refreshes the perturbation and applies `direct`/CPM changes before converting velocities to momenta, then refills ghost cells so valid and ghost values agree (issue #4304). `Source/Initialization/ERF_InitTurbPert.cpp` sets up the boxes on each level's subdomains.

## Surface layer (MOST)

`class SurfaceLayer` (`Source/BoundaryConditions/ERF_SurfaceLayer.H`) is created for a `surface_layer` face; in practice that's only `zlo`. It's stored in `m_SurfaceLayer[Orientation]`. It doesn't set ghost values: it imposes an impenetrable normal velocity, extrapolates the other variables to higher order, and supplies the **diffusive fluxes** (stresses τ13 and τ23, heat flux, moisture flux) that the diffusion operators use at the bottom face.

Key choices, all under the `erf.surface_layer.*` and `erf.most.*` input keys:

- **Flux type** (`surface_layer.flux_type`, `FluxCalcType`): `moeng` (MOST, the default), `bulk_coeff` (drag coefficients), `custom` (user-specified u\*, θ\*, q\*), or `rico`. A separate rotated-flux option for terrain selects `ROTATE` instead.
- **Thermal boundary** (`ThetaCalcType`): `ADIABATIC`, `HEAT_FLUX`, or `SURFACE_TEMPERATURE`. The surface temperature can come from a constant, SST/TSK slices from wrflowinp, a coupled ocean, a land-surface model's skin temperature, or the force-restore SEB.
- **Roughness** (`RoughCalcType`): on land, `CONSTANT`, `VEGETATION_TABLE`, a custom file, or a value diagnosed from land-surface-model stresses. Over sea, `CHARNOCK`, `MODIFIED_CHARNOCK`, `DONELAN`, `WAVE_COUPLED` (needs the wave height and wavelength from WW3), or `CONSTANT`.
- **PBL height** (`PBLHeightCalcType`) for w\* and the Beljaars correction: MYNN25, YSU, or MRF style.

`ERF_MOSTStress.H` contains one GPU functor per combination of thermal type and roughness type, for example `surface_temp_charnock` and `surface_flux_wave_coupled`. Each iterates the similarity functions for u\*, θ\*, and q\*. `MOSTAverage` (`ERF_MOSTAverage.*`) supplies the reference-height velocity and scalars. These can be local, planar, or time-averaged, and are interpolated to a reference height on terrain.

`SurfaceLayer::update_fluxes` runs at the start of each level step in `ERF::Advance` and also during initialization. Land-surface models, SEB, and couplers feed it surface temperature and moisture, and it hands fluxes back to them (see [Land surface](../physics/land-surface-and-surface-energy-balance.md)). EB terrain has its own variant (`impose_SurfaceLayer_bcs_EB`, `ERF_EBMOSTStress.H`).

## Related

- Sponge layers and Rayleigh damping, which also act near domain edges, are source terms: see [Advection and source terms](../dycore/advection-and-source-terms.md).
- Wall-scalar boundary parsing (`ERF_WallScalarBC.H`) and wall thermodynamics for cloud-chamber walls live in the same directory.
