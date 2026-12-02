# ERF agent guide

Instructions for AI coding agents (Claude Code, Codex, pi, Cursor, Copilot) and for people
working with them in this repository. Read this file before changing code. Task-specific
procedures live in `.agents/skills/*/SKILL.md`; load the one that matches the task.

## What ERF is

ERF (Energy Research and Forecasting) is a compressible, anelastic or pseudo-incompressible
atmospheric model built on AMReX. The whole model is one class, `ERF : amrex::AmrCore`
(`Source/ERF.H`), whose member functions are spread over `Source/*/`. One executable,
`erf_exec`, runs every case; `erf.prob_name` in the inputs file selects the problem at run
time.

Run flow: `main` (`Source/main.cpp`) -> `ERF()` (`ERF_Constructors.cpp`: `ReadParameters`,
`SolverChoice`, physics objects) -> `InitData` -> `Evolve` (`Source/ERF.cpp`) -> per coarse
step `ComputeDt`, `timeStep(0)` (`TimeIntegration/ERF_TimeStep.cpp`, recursive over levels)
-> `Advance(lev)` (`TimeIntegration/ERF_Advance.cpp`) -> `post_timestep`, output.

Physics order inside `Advance`: surface layer fluxes, wind farm, radiation and SHOC from the
old state; `advance_dycore` (MRI Runge-Kutta with acoustic substeps or projection); then
microphysics, land surface, couplers. Changing this order changes answers.

More context:
- `openwiki/quickstart.md`, when present, maps tasks to architecture pages with source
  citations.
- `Docs/sphinx_doc/` is the user and theory guide (inputs in `Inputs.rst`, tests in
  `RegressionTests.rst` and `UnitTests.rst`, build in `building*.rst`).

## Where things live

| Path | Contents |
|---|---|
| `Source/ERF.H`, `ERF.cpp`, `ERF_Constructors.cpp`, `ERF_MakeNewLevel.cpp`, `ERF_MakeNewArrays.cpp` | Class, driver, level lifecycle, array allocation |
| `Source/TimeIntegration/` | `timeStep`, `Advance`, dycore, MRI integrator, substeps, `ComputeDt` |
| `Source/Advection/`, `Diffusion/`, `SourceTerms/`, `PBL/` | Right-hand-side operators and closures |
| `Source/LinearSolvers/` | Anelastic and pseudo-incompressible projection |
| `Source/BoundaryConditions/`, `Initialization/`, `Refinement/`, `EB/` | BCs and FillPatch, initial data, tagging, embedded boundaries |
| `Source/Microphysics/`, `Particles/`, `Radiation/`, `LandSurfaceModel/`, `WindFarmParametrization/` | Physics packages |
| `Source/*Coupling/`, `MovingBodies/`, `Coupling/` | Plugin couplings and driver interfaces |
| `Source/IO/`, `Diagnostics/` | Plotfiles, checkpoints, samplers, provenance, input preflight |
| `Source/DataStructs/ERF_DataStruct.H` | `SolverChoice`: most `erf.*` inputs |
| `Source/ERF_IndexDefines.H` | State component, BC slot and enum indices |
| `Source/Prob/`, `Exec/ERF_Prob.cpp` | Problem fragments dispatched on `erf.prob_name` |
| `Exec/RegTests/`, `Exec/CanonicalTests/` | Example input decks |
| `Exec/Tools/` | Python input checker, input creator, schema builder, domain advisor |
| `Tests/CTestList.cmake`, `Tests/ERFTestHelpers.cmake` | CTest registration and helpers |
| `Tests/test_files/<Test>/`, `Tests/ERFGoldFiles/<Test>/` | Regression inputs and reference plotfiles |
| `Tests/Unit/` | GoogleTest unit tests, by subsystem |
| `CMake/BuildERFExe.cmake`, `Exec/Make.ERF` | Source lists for CMake and GNU Make |

## Build and test

```bash
git submodule update --init Submodules/AMReX          # add RRTMGP, kokkos, Noah-MP, googletest as needed
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DERF_ENABLE_MPI=ON \
      -DERF_ENABLE_TESTS=ON -DERF_ENABLE_FCOMPARE=ON
cmake --build build -j 4
ctest --test-dir build -N                               # list
ctest --test-dir build -L unit --output-on-failure      # GoogleTest
ctest --test-dir build -R '^DensityCurrent$' --output-on-failure
build/Exec/erf_exec --validate-input path/to/inputs      # preflight a deck
build/Exec/erf_exec --describe                           # build options of this binary
python3 Exec/Tools/check_erf_inputs.py path/to/inputs    # static deck checks
```

Load `.agents/skills/erf-build` for options, backends, GNU Make and failure modes.

## Rules for changes

**Code style** (`CONTRIBUTING.md`, "ERF Coding Style Guide"):
- 4-space indents, no tabs, no trailing whitespace. CI checks tabs and trailing whitespace in
  source, Python, shell, `.rst`, `.txt` and `.yml` files, and runs codespell on everything.
- The GCC and MPICH builds fail on any compiler warning outside the submodules
  (`-DERF_ENABLE_ALL_WARNINGS=ON`). Build with that option before pushing.
- Braces on every block, including one-line `if` and `for` bodies.
- A space between the function name and `(` in declarations and definitions, not in calls.
- Member variables are prefixed `m_`.
- Don't restyle code you aren't otherwise changing.

**Precision and GPU safety.** Every change must build in both `ERF_PRECISION=DOUBLE` and
`SINGLE`, and for CUDA, HIP and SYCL.
- Use `amrex::Real` and the constants in `Source/ERF_NumericalConstants.H` (`zero`, `one`,
  `myhalf`, ...) instead of bare double literals.
- Inside device lambdas, never pass those constants by reference. Write
  `amrex::min(x, amrex::Real(zero))`, not `amrex::min(x, zero)`; nvcc otherwise reports
  `identifier "zero" is undefined in device code`.
- Loops over data use `amrex::ParallelFor` with `AMREX_GPU_DEVICE` lambdas over `MFIter`
  tiles. Capture `Array4`s and plain values, not `this` or host containers.

**Inputs.**
- Read new inputs with `pp.query`/`queryAdd` and a default, in the owning struct's
  `init_params` or the model constructor.
- Reject invalid or conflicting combinations with `amrex::Abort` and a message that names
  the keys.
- Document every new key in `Docs/sphinx_doc/Inputs.rst` (or the topic page).
- Load `.agents/skills/erf-add-input`.

**Answers and tests.**
- Any change that alters results must update the gold files of the affected regression
  tests in the same PR, with the reason in the PR description (`erf-update-gold`).
- New behavior needs a regression test (`erf-add-regression-test`) or a GoogleTest
  (`Tests/Unit/`, see `Docs/sphinx_doc/UnitTests.rst`).

**Facts that are easy to get wrong.**
- Grids are never split vertically by default (`amr.no_box_split_dir = 2`). Implicit
  vertical solves need whole columns.
- All passive scalars share one boundary-condition slot (`cons_bc_comp`).
- The moist components start at `RhoScalar_comp + NSCALARS`. Don't insert fields before
  `RhoQ1_comp`.
- `prob.*` inputs belong to the selected problem. Keys nothing reads are silently ignored.
- Deprecated inputs abort on purpose. Keep it that way when you rename a key.

## Pull requests

- PRs come from forks and target `development`. They're squash-merged, so the PR title and
  description become the commit message.
- Titles name the area first, for example `Kessler: remove the unused first fz loop`.
- `git add` explicit paths only. Never commit build directories, plotfiles or checkpoints,
  except gold files under `Tests/ERFGoldFiles/`.
- The tagged monthly release closes the merge window a few days before the first workday of
  each month. During that window only bug fixes merge.

## Skills in this repository

| Skill | Use when |
|---|---|
| `erf-build` | Configuring or building ERF, choosing options or backends, fixing build errors |
| `erf-add-input` | Adding, renaming or deprecating an `erf.*` input |
| `erf-add-problem` | Adding an idealized case selected by `erf.prob_name` |
| `erf-add-regression-test` | Registering a new CTest regression or checker test |
| `erf-update-gold` | Regenerating gold files after an intentional answer change |
| `erf-triage-ci` | Investigating a failing GitHub Actions check |

Claude Code finds these through `.claude/skills`, which links to `.agents/skills`.
