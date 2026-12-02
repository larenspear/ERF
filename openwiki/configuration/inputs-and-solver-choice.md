---
type: configuration
title: Inputs, SolverChoice and input validation
description: How ERF reads its ParmParse inputs. Covers main()'s AMReX defaults and aliases, ERF::ReadParameters and the SolverChoice struct with its per-topic sub-structs, the main enum switches (init, terrain, mesh, compressibility, time stepping, moisture, radiation, land surface, wind farm, turbulence), sanity checks, and the validation tools (duplicate-key check, --validate-input preflight, --describe build info, and the Python checker, creator, schema builder and domain advisor in Exec/Tools).
tags: [inputs, parmparse, solverchoice, configuration, validation, preflight, tooling]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-aa4859926f34bc05a1363f99
    resource: repo://Exec/Tools/erf_input_checker/README.md
  - id: openwiki-source-a29d982dcf2854bdb65d1237
    resource: repo://Source/DataStructs/ERF_DataStruct.H
  - id: openwiki-source-eea735f47c6051157867a4ce
    resource: repo://Source/ERF_InputsName.H
  - id: openwiki-source-a79a774af42f1b5f1da39593
    resource: repo://Source/ERF.cpp
  - id: openwiki-source-7cb86095232d2241cc8c9836
    resource: repo://Source/IO/ERF_InputPreflight.cpp
  - id: openwiki-source-6fa7ac07f0236dbc94a66052
    resource: repo://Source/IO/ERF_InputPreflight.H
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Inputs, SolverChoice and input validation

An ERF run is configured by one AMReX **ParmParse** inputs file plus optional `key=value` overrides on the command line. There's no other configuration layer: every behavior switch is a ParmParse key, most of them prefixed with `erf.`. Command-line `key=value` pairs override the file.

## Where inputs are read

1. **`add_par()` in `Source/main.cpp`.** This runs during `amrex::Initialize`. It sets AMReX defaults that suit ERF, such as never splitting grids vertically and `n_proper=2`, and translates `erf.n_cell`, `erf.prob_lo`/`prob_hi`/`prob_extent`, and `erf.is_periodic` into the `amr.*`/`geometry.*` keys. It aborts if both the legacy and `erf.` spellings are given. See [Architecture overview](../architecture/overview.md).
2. **`CheckForDuplicateInputs(inputs_file)` (`Source/ERF_InputsName.H`).** This scans the file, follows `FILE = <name>` includes, and aborts on a key set twice in one file or in sibling includes. A later include may re-set a key from an earlier base deck, and `UNSET = <key>` permits a reset. Command-line keys aren't checked.
3. **`ERF::ReadParameters()` (`Source/ERF.cpp`).** The constructor calls this. It first snapshots `user_specified_inputs = ParmParse::getEntries(pp_prefix)`, because every later `queryAdd` inserts its default into the table. After that point, "the key is present" no longer means "the user wrote it". It then reads time-stepping, I/O, restart, plotting, AMR, and file-name controls into `ERF` statics and members (`cfl`, `fixed_dt`, `max_step`, `stop_time`, `regrid_int`, `check_int`, `plot_int_*`, `use_fft`, `nc_init_file`, ...), calls `solverChoice.init_params(max_level, pp_prefix)`, optionally calls `solverChoice.display(...)`, and finishes with `ParameterSanityChecks()`.
4. **Per-model constructors.** Each model reads its own keys when it's created, for example the surface layer (`erf.most.*`), microphysics, land surface, radiation, and the coupling plugins.

`pp_prefix` is normally `erf`. The multiblock constructor changes it, so one process can hold differently configured ERF instances.

## `SolverChoice`

`struct SolverChoice` (`Source/DataStructs/ERF_DataStruct.H`, about 4,000 lines) is the run's algorithmic configuration. It's held as the static `ERF::solverChoice` and passed by const reference into most kernels. `init_params` reads the top-level switches and then delegates to sub-structs in `Source/DataStructs/`:

| Sub-struct | File | Covers |
|---|---|---|
| `advChoice` | `ERF_AdvStruct.H` | Advection scheme per variable class, horizontal and vertical |
| `diffChoice` | `ERF_DiffStruct.H` | Molecular diffusion type and coefficients, moist and non-moist q-state counts |
| `turbChoice[lev]` | `ERF_TurbStruct.H` | LES, RANS, and PBL closure per level |
| `dampingChoice` | `ERF_DampingStruct.H` | Rayleigh damping |
| `spongeChoice` | `ERF_SpongeStruct.H` | Sponge zones |
| `ebChoice` | `ERF_EBStruct.H` | Embedded-boundary options |
| `radChoice` | `ERF_RadStruct.H` | Radiation and two-stream SEB options |
| `canopyTurb` | `ERF_CanopyTurbStruct.H` | Canopy turbulence |

Other structs in `DataStructs/` carry input data rather than choices: `InputSoundingData`, `InputSpongeData`, `LargeScaleForcingData`, `TurbulentPerturbation`, `BaseStateParams`, and `ShocTransportStruct`.

### Main switches

The switches are declared with `AMREX_ENUM` near the top of `ERF_DataStruct.H`. Most are read case-insensitively with `query_enum_case_insensitive`:

| Key | Enum values | Notes |
|---|---|---|
| `erf.init_type` | `None, Input_Sounding, NCFile, WRFInput, Metgrid, Uniform, ConstantDensity, ConstantDensityLinearTheta, Isentropic, MoistBaseState, HindCast` | `WRFInput` and `Metgrid` set `use_real_bcs` and require `terrain_type = StaticFittedMesh`. `Real` and `Ideal` are rejected as deprecated. |
| `erf.terrain_type` | `None, StaticFittedMesh, MovingFittedMesh, EB, ImmersedForcing` | See [Mesh and terrain](../mesh/terrain-eb-and-immersed-boundaries.md) |
| (no key; `SolverChoice::mesh_type`) | `ConstantDz, StretchedDz, VariableDz` | Derived, not read: terrain-fitted meshes give `VariableDz`, and `erf.grid_stretching_ratio` or `erf.terrain_z_levels` turn a flat `ConstantDz` mesh into `StretchedDz` |
| `erf.buildings_type` | `None, ImmersedForcing` | |
| `erf.compressibility_type` (per level) | `FullyCompressible, Anelastic, PseudoIncompressible` | Replaces the deprecated `erf.anelastic`. Giving both aborts. |
| `erf.timestepping_type` (per level) | `RK3_ImplicitSubstep, RK3_NoSubstepping, RK2, MidPoint` | Replaces the deprecated `substepping_type` and `anelastic_type` |
| `erf.moisture_model` | `SAM, SAM_NoIce, SAM_NoPrecip_NoIce, Kessler, Kessler_NoRain, SatAdj, Morrison, Morrison_NoIce, WSM6, WDM6, SuperDroplets, MoistNoCondensation, SBM, None` | `erf.moisture_type` is rejected as deprecated |
| `erf.radiation_model` | `None, RRTMGP, Simple, TwoStream` | |
| `erf.land_surface_model` | `SLM, NOAHMP, None` | |
| `erf.windfarm_type` | `Fitch, EWP, SimpleAD, GeneralAD, None` | |
| `erf.les_type`, `erf.rans_type`, `erf.pbl_type` (per level) | see `ERF_TurbStruct.H` | |
| `erf.gradp_type` | `ChainRule, HydrostaticHybrid` | The old integers 0 and 2 still work with a warning, and 1 aborts |

**Per-level keys.** Many keys accept one value or one value per level (`query_one_or_per_level*`, `read_int_string`), for example `compressibility_type`, `timestepping_type`, `fixed_density`, `project_initial_velocity`, and `les_type`.

**Deprecations.** These are enforced at parse time with `amrex::Error`/`Abort` and an explanation (`use_terrain`, `use_moist_background`, `moisture_type`, `init_type = Real`). That's why old decks fail fast rather than silently changing behavior.

### Consistency checks

- `ERF::ParameterSanityChecks()` (`Source/ERF.cpp`) checks cross-field rules. For example, it asserts `cfl > 0 || fixed_dt > 0`, requires an eddy-diffusivity closure or molecular diffusion when `diffusive_dt_limit` is on, and allows `use_real_bcs` only with `WRFInput` or `Metgrid`.
- `SolverChoice::check_params(max_level, geom, phys_bc_type)` runs at the end of `InitData_pre`, once boundary types and geometry are known, for checks that need them.
- Many feature-specific checks live next to the feature, such as `ERF::check_seb_surface_layer` and `CheckFixedDtCFLLimitAfterRegrid`.

## Command-line utilities in the executable

| Flag | Effect | Code |
|---|---|---|
| `--validate-input <file>` | Runs input preflight without constructing an ERF simulation. It reads the deck with ParmParse rules, checks domain, cell-count, and periodicity aliases, `max_step`, `stop_time`, `cfl`/`fixed_dt`, plot and checkpoint intervals and periods, `use_fft` against the build, and that a restart path is an existing directory. It writes one JSON-style report on rank 0. Exit status 0 means passed, 2 means invalid input, and 3 means inspection failed. | `Source/IO/ERF_InputPreflight.cpp` |
| `--describe`, `--describe-json`, `--describe-yaml` | Prints build information: compile options, enabled features, and versions | `Source/IO/ERF_BuildDescription.cpp` |
| `-h`, `--help`, `--usage` | Prints the banner and usage | `Source/IO/ERF_ConsoleIO.cpp` |

## Python tooling (`Exec/Tools`)

These are standalone, dependency-light scripts. They don't run ERF.

- **`check_erf_inputs.py` and `erf_input_checker/`.** A ParmParse-compatible deck parser (includes, `#if` branches, last definition wins) with pluggable checkers under `checks/`: keys, domain, grid, refinement, timestep, boundary, init, files, physics, output, and schema. Each finding is graded ERROR, WARNING, ADVICE, or INFO, and the report can be text or JSON. It catches problems ParmParse ignores, such as misspelled keys that nothing reads, and real-data issues that would otherwise surface minutes into a run.
- **`erfcreateinput.py` and `erf_input_creator/`.** Generates a commented inputs file plus dummy auxiliary files for a new case from presets and recipes.
- **`build_erf_schema.py` and `erf_inputs_schema/`.** Uses `git archive` to scan ERF and the pinned AMReX source for literal ParmParse queries. It writes a per-build schema with each key's type, default, needed build feature (`#ifdef ERF_USE_X`), and whether it's refused, each tied to a source line. `check_erf_inputs.py --schema` validates a deck against it. See `Docs/sphinx_doc/InputsSchema.rst`.
- **`erfdomainadvisor.py` and `erf_domain_advisor/`.** For HRRR/WPS-driven runs, suggests the level-0 domain, nests, vertical grid, and time step from a point and a phenomenon. It also checks terrain slope, the relaxation zone, and gray-zone resolution, then writes `namelist.wps`, a starter `inputs` file, and `plan.json`.
- **`erf_plotfile.py`.** A standard-library-only reader for single-level AMReX plotfiles (planar averages, cell-center heights), used by the Python regression check scripts in `Tests/`.

## Adding a new input

1. Read it with `pp.query`/`queryAdd` in the owning struct's `init_params` (or the model's constructor), with a sensible default.
2. If it's per level, use `query_one_or_per_level*`.
3. If it conflicts with other options, abort in `init_params`, `check_params`, or `ParameterSanityChecks` with a message that names the keys.
4. Document it in `Docs/sphinx_doc/Inputs.rst`. The input checker's key check compares against the Sphinx docs and the strings read in `Source/`.
