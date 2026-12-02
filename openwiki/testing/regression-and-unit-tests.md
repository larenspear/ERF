---
type: testing
title: Regression and unit testing
description: How ERF is tested. Covers the CMake/CTest setup (ERF_ENABLE_TESTS and related options, rank counts, fcompare tolerances), the regression-test helpers in ERFTestHelpers.cmake (add_test_r against ERFGoldFiles, restart, abort and parity variants), scripted checker tests driven by CMake scripts, C++ checkers and Python checks, CTest labels, the GoogleTest unit suite in Tests/Unit, the nightly AMReX regression-testing ini files, and how to add tests or update gold files.
tags: [testing, ctest, regression, gold-files, fcompare, gtest, unit-tests, nightly]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-3260329d28ecf8e7dc3cb13d
    resource: repo://Tests/CMakeLists.txt
  - id: openwiki-source-e7550ab04996353b382f7094
    resource: repo://Tests/CTestList.cmake
  - id: openwiki-source-bf0f64b6dc11fbeb8f317772
    resource: repo://Tests/ERFTestHelpers.cmake
  - id: openwiki-source-2191db7254f0978e64a3f37d
    resource: repo://Tests/Nightly/ERF-tests-cpu-only.ini
  - id: openwiki-source-ce563e935d7e7f9a8c0a3591
    resource: repo://Tests/Unit/CMakeLists.txt
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Regression and unit testing

ERF's tests run through **CTest**. Configure with `-DERF_ENABLE_TESTS=ON` (regression and unit tests), `-DERF_ENABLE_REGRESSION_TESTS_ONLY=ON`, or `-DERF_ENABLE_UNIT_TESTS=ON` (GoogleTest only, which needs `Submodules/googletest`). Then run `ctest` in the build directory. The user guides are `Docs/sphinx_doc/RegressionTests.rst`, which tabulates the cases and describes the verification problems, and `UnitTests.rst`, a detailed contributor guide with a step-by-step "agent and contributor quick path".

## Configuration (`Tests/CMakeLists.txt`)

| Cache variable | Default | Meaning |
|---|---|---|
| `ERF_TEST_NRANKS` | 2 | MPI ranks per regression test |
| `ERF_PARALLEL_TEST_NRANKS` | `2` | Rank list for parity tests that run at several rank counts (CI uses `1;2;4`) |
| `ERF_PARALLEL_TEST_ALLOW_OVERSUBSCRIBE` | OFF | Lets MPI oversubscribe on small runners |
| `ERF_TEST_FCOMPARE_RTOL`, `ERF_TEST_FCOMPARE_ATOL` | `2.0e-10` | Plotfile comparison tolerances |
| `ERF_TEST_GOLD_FILES_DIRECTORY` | `Tests/ERFGoldFiles` | Reference plotfiles, one directory per test name |
| `ERF_TEST_EXTRA_FILES_DIRECTORY` | `Tests/test_files/` | Per-test inputs and extra files |
| `ERF_TEST_ENABLE_EXTRA_SDM_TESTS`, `ERF_TEST_ENABLE_EXTRA_LSM_TESTS`, `ERF_TEST_SDM_SMOKE_GATED` | OFF | Long or machine-specific suites |

`FCOMPARE_EXE` is AMReX's `fcompare`, built when tests or `ERF_ENABLE_FCOMPARE` are on. `Tests/MPILauncher.cmake` and `ResolveExecutable.cmake` build the launch commands and find `erf_exec`. The CMake helpers have their own self-tests: `ResolveExecutableSelfTest.cmake`, `CompareDataLogsSelfTest.cmake`, and `CheckTerrainPoissonDivergenceSelfTest.cmake`.

## Regression tests

`Tests/CTestList.cmake` registers the cases using helpers from `Tests/ERFTestHelpers.cmake`. That file is separate so a parent project can include it (see [Couplings](../integrations/coupling-plugins.md)).

- **`setup_test()`** copies `Tests/test_files/<TEST_FILES_DIR or TEST_NAME>/` into the build tree, sets `PLOT_GOLD = <gold dir>/<TEST_NAME>`, and sets the MPI command for `ERF_TEST_NRANKS` ranks. fcompare always runs on one rank.
- **`add_test_r(NAME DIR EXE PLTFILE [INPUT_SOUNDING ...] [RUNTIME_OPTIONS ...] [FCOMPARE_RTOL/ATOL ...])`** is the standard regression test. It runs `erf_exec <test>/<test>.i [runtime options] > <test>.log` and then `fcompare --abort_if_not_all_found -a -r rtol --abs_tol atol <gold> <plt>`. The test has a 600 s timeout and the `regression` label. The log is attached on failure. It aborts at configure time if a required variable is empty.
- **Variants:**
  - `add_test_0` compares the run against its own initial plotfile.
  - `add_test_restart_abort` expects a restart to fail with a given message.
  - `add_test_restart_parity` checks that a restarted run matches a continuous one.
  - `add_test_lsm` covers land-surface cases.
  - `add_test_shoc_r` covers SHOC cases.
  - Box, rank, and tiling parity (`RunBoxParity.cmake`, `TilingInvariance.cmake`) check that results don't change with decomposition or threading.
- **Scripted checker tests.** Many tests run a CMake script (`Tests/Run*.cmake`) that runs ERF one or more times and then a checker. Checkers are either small C++ programs built as test targets (`AnelasticWallDiffusionCheck.cpp`, `CloudChamberCheck.cpp`, `ImmersedAverageDownCheck.cpp`, `ImmersedCFHeatBalanceCheck.cpp`, `EBSurfaceLayerActivationCheck.cpp`, ...) or Python scripts (`Tests/check_*.py`, about 30, using `Exec/Tools/erf_plotfile.py`). They check physical invariants, such as conservation, field bounds, column bounds, hydrostatic rest over terrain, PI drift, frame invariance, and IBSEB radiation, rather than bitwise answers. `CompareDataLogs.cmake` compares `sum_*` and profile logs.
- **Labels** group tests for selective runs: `regression`, `unit`, `integration`, `wrfinput`, `radiation`, `obs-nudging`, `structures`, `flood`, `cloud-chamber`, `immersed`, `slm`, `station`, `rans`, `restart`, `particles`, `sbm`, `auxiliary`, `shoc`, `anelastic`, and more. CI runs `ctest -L unit`, `-L sbm`, `-L auxiliary`, `-L shoc`, and the regression set (see [CI workflows](../operations/ci-workflows.md)).

There are about 100 gold-file directories in `Tests/ERFGoldFiles/`, named after the tests. Regression decks live in `Tests/test_files/<Test>/`, separate from the user-facing decks in `Exec/` (see [Problem setups](../problems/problem-setups-and-exec-cases.md)).

### Updating gold files

When a change intentionally alters answers:

1. Run the affected tests to produce new plotfiles.
2. Replace `Tests/ERFGoldFiles/<Test>/` with the new plotfile directory.
3. Explain the reason in the PR.

Tolerances are tight (2e-10 relative), and comparisons cover all fields in the gold file (`--abort_if_not_all_found`). Per-test tolerance overrides exist for cases that are sensitive to round-off.

## Unit tests (`Tests/Unit/`)

GoogleTest sources are organized by subsystem directory, mirroring `Source/`: `Advection`, `AuxiliaryState`, `BoundaryConditions`, `Diagnostics`, `Diffusion`, `EB`, `FireCoupling`, `FloodCoupling`, `Initialization`, `IO`, `LandSurfaceModel`, `LinearSolvers`, `Microphysics`, `MovingBodies`, `Prob`, `Radiation`, `Shoc`, `SourceTerms`, `SurfaceCoupling`, `TimeIntegration`, and `Utils`.

- **Targets.** They're built into `erf_unit_tests`, plus separate targets for SHOC and MPI or integration checks (for example `erf_immersed_cutoff_check` and `erf_sbm_checkpoint_corruptor`).
- **Registration.** `gtest_discover_tests` registers each case with CTest under the `unit` label by default.
- **Shuffle and repeat.** A shuffle-and-repeat run (`erf_unit_tests_shuffle_repeat`) catches order dependence.
- **Plugins.** A plugin model can add its own GoogleTests to `erf_unit_tests` (for example `erf_structure_model_add_unit_tests`). CI checks that `StructureModelExample.` is listed.

`UnitTests.rst` sets conventions:

- One observable contract per test, with an independent oracle.
- Every tolerance justified.
- Invalid input tested without death tests.
- Device-path tests whenever an AMReX kernel is launched.
- Each affected precision, backend, and MPI configuration run.

## Nightly tests (`Tests/Nightly/`)

`ERF-tests-cpu-only.ini` (about 70 cases) and `ERF-tests-cuda.ini` drive the AMReX regression-testing scripts on CCSE machines. They use GNU Make builds (`useCmake = 0`, `TEST=TRUE USE_ASSERTION=TRUE`), compare against their own benchmarks, and publish results online (links in `RegressionTests.rst`).

## Adding a regression test

1. Create `Tests/test_files/<Name>/<Name>.i`, plus soundings and other inputs.
2. Generate the reference plotfile, and commit it as `Tests/ERFGoldFiles/<Name>/`.
3. Add `add_test_r(<Name> "" "erf_exec" "plt000NN" ...)` to `Tests/CTestList.cmake`, with feature guards (`if(ERF_ENABLE_NETCDF)` and similar) when it needs optional components.
4. Check it's registered with `ctest -N -R <Name>`, then run it.
