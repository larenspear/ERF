---
name: erf-add-regression-test
description: Add a CTest regression test to ERF - an add_test_r gold-file comparison with fcompare, a restart or parity variant, or a scripted checker test that runs ERF and then a C++ or Python checker - including the Tests/test_files deck, the gold plotfile, labels, MPI ranks and feature guards. Use when asked to add, register or write a regression test, test case, CTest, gold-file test, checker or invariant test for ERF, or to cover a new feature or bug fix with a test.
---

# Add an ERF regression test

Regression tests are registered in `Tests/CTestList.cmake` with helpers from
`Tests/ERFTestHelpers.cmake`. Unit tests (GoogleTest, `Tests/Unit/`) are a separate path; see
`Docs/sphinx_doc/UnitTests.rst` for those.

## Choose the kind

| Kind | Helper | Use when |
|---|---|---|
| Gold-file comparison | `add_test_r` | A short run whose final plotfile should stay the same |
| Self comparison | `add_test_0` | The final state must equal the initial state (steady solutions) |
| Restart parity | `add_test_restart_parity` | Restarting from a checkpoint must reproduce a continuous run |
| Expected abort | `add_test_restart_abort` and the abort helpers | Bad inputs or restarts must stop with a given message |
| Scripted checker | `add_test(... -P Tests/Run<Name>.cmake)` | A physical invariant (conservation, bounds, balance) checked by `Tests/<Name>Check.cpp` or `Tests/check_<name>.py` |

Prefer an invariant checker when the property is physical, such as conservation or rest
staying at rest. It survives intentional answer changes that would force a gold update.

## Gold-file test checklist

```
- [ ] 1. Write Tests/test_files/<Name>/<Name>.i
- [ ] 2. Register add_test_r with guards and labels
- [ ] 3. Reconfigure and confirm registration
- [ ] 4. Generate the gold file
- [ ] 5. Run the test against it
```

### 1. Deck

- Directory and file names must match the test name: `Tests/test_files/<Name>/<Name>.i`.
  Everything in the directory is copied into the build tree (`setup_test`).
- Start from an `Exec/` deck and cut it to a few steps on a small grid. Most tests finish in
  seconds; the default timeout is 600 s.
- Write exactly one plotfile at the step you compare, for example `erf.plot_int_1 = 10` with
  `max_step = 10`, so the gold directory stays small. `Tests/ERFGoldFiles` is already about
  500 MB.
- Put soundings or other inputs in the same directory. `INPUT_SOUNDING` passes one as
  `erf.input_sounding_file`.

### 2. Register

```cmake
add_test_r(<Name> "" "erf_exec" "plt00010")
add_test_r(<Name>_tight "" "erf_exec" "plt00010" FCOMPARE_RTOL 1e-12 FCOMPARE_ATOL 1e-12)
add_test_r(<Name> "" "erf_exec" "plt00010" INPUT_SOUNDING "input_sounding" RUNTIME_OPTIONS "erf.foo=1 ")
# INPUT_SOUNDING is appended directly to RUNTIME_OPTIONS, so end RUNTIME_OPTIONS with a space.
```

- Arguments: test name, executable subdirectory (`""` for the shared `Exec` build), executable
  target, and the plotfile to compare.
- Place it next to related tests in `Tests/CTestList.cmake`.
- Wrap it in the feature guard it needs: `if(ERF_ENABLE_NETCDF)`, `if(ERF_ENABLE_PARTICLES)`,
  `if(ERF_ENABLE_RRTMGP)`, `if(ERF_ENABLE_NOAHMP)`, and so on.
- `add_test_r` sets the `regression` label. For a custom `add_test`, set `LABELS` (topic
  labels such as `radiation`, `immersed`, `wrfinput` help selective runs), `PROCESSORS`,
  `TIMEOUT` and `ATTACHED_FILES_ON_FAIL`.
- Runs use `ERF_TEST_NRANKS` ranks (default 2). fcompare runs on one rank.

### 3. Confirm

```bash
cmake build      # reconfigure
ctest --test-dir build -N -R '^<Name>$'
```

### 4. Gold file

Load `erf-update-gold` and follow "New test". In short: run once, then copy the plotfile
from `build/Tests/test_files/<Name>/` to `Tests/ERFGoldFiles/<Name>/`, generated on a
configuration that matches CI.

### 5. Run

```bash
ctest --test-dir build -R '^<Name>$' --output-on-failure
```

The log is `build/Tests/test_files/<Name>/<Name>.log`. A run that dies on a signal leaves
`Backtrace.<rank>` in the same directory.

## Scripted checker test

1. Write the checker:
   - C++: `Tests/<Name>Check.cpp`, built as an executable target in `Tests/CMakeLists.txt`.
   - Python: `Tests/check_<name>.py`, using only the standard library and
     `Exec/Tools/erf_plotfile.py` to read plotfiles.
2. Write `Tests/Run<Name>.cmake`. It runs ERF (with `MPIEXEC`, `NRANKS`, `TEST_EXE`, `INPUT`
   passed in) and then the checker, and calls `message(FATAL_ERROR ...)` on failure. Copy
   the shape of an existing one, such as `Tests/RunConservation.cmake` or
   `Tests/RunFieldBounds.cmake`.
3. Register it with `add_test(NAME ... COMMAND ${CMAKE_COMMAND} -D... -P ${PROJECT_SOURCE_DIR}/Tests/Run<Name>.cmake)`
   and `set_tests_properties` (see `EB_SurfaceLayerActivation` at the top of
   `Tests/CTestList.cmake`).
4. Make the checker fail on a deliberately broken input once, to prove it can detect the bug.
   `add_test_immersed_average_down` registers such a leg with `EXPECT_CHECKER_FAIL ON`.

## Documentation

Add the test to the table or a section in `Docs/sphinx_doc/RegressionTests.rst` when it
covers a new physical case.
