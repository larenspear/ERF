---
name: erf-update-gold
description: Create or regenerate ERF regression gold files in Tests/ERFGoldFiles after an intentional change in answers, or for a new add_test_r test - find which tests changed, confirm the differences are expected, rebuild on a CI-matching configuration, copy the new plotfiles, verify with fcompare and explain the change in the PR. Use when regression tests fail with fcompare differences after a deliberate algorithm change, when asked to update, regenerate, refresh or rebaseline gold files or benchmarks, or when adding a gold file for a new test.
---

# Update ERF gold files

`add_test_r` compares the test's plotfile with `Tests/ERFGoldFiles/<TestName>/` using AMReX
`fcompare` at 2e-10 relative and absolute tolerance by default, over every field in the
gold file. The gold directory is the plotfile directory itself (`Header`, `Level_0/`, ...).

**Only regenerate a gold file when the answer change is intended and understood.** An
unexpected difference is a bug until shown otherwise.

## Checklist

```
- [ ] 1. Find the affected tests
- [ ] 2. Confirm every difference is expected
- [ ] 3. Build on a CI-matching configuration
- [ ] 4. Run the tests and copy the new plotfiles
- [ ] 5. Verify and check the size
- [ ] 6. Explain the change in the PR
```

### 1. Find the affected tests

```bash
ctest --test-dir build -L regression -j 4 2>&1 | tee regression.log
grep -E 'Failed|\*\*\*' regression.log
```

The failing test's log is `build/Tests/test_files/<Name>/<Name>.log`. The last lines show
fcompare's per-field absolute and relative errors.

### 2. Confirm the differences are expected

For each failing test, check that:
- The changed fields are the ones your change should affect. A change to moisture code
  shouldn't move a dry case.
- The size of the difference fits the change. Round-off-level changes (1e-12 to 1e-9)
  follow from reordering arithmetic. Order-one changes need a physical explanation.
- The run still finishes cleanly: no new warnings, NaN checks or aborts in the log.

Compare old and new runs directly when in doubt:

```bash
FCOMPARE=$(ls build/Submodules/AMReX/Tools/Plotfile/amrex_fcompare*)
$FCOMPARE -a -r 2e-10 --abs_tol 2e-10 Tests/ERFGoldFiles/<Name> build/Tests/test_files/<Name>/plt00010
```

### 3. Build on a CI-matching configuration

CI compares gold files in the Linux GCC workflow (`gcc.yml`, `ci.yml`): GCC with MPI,
`DOUBLE` precision, `RelWithDebInfo` with AMReX assertions, and 2 MPI ranks
(`ERF_TEST_NRANKS`). Generate gold files on that kind of setup:

```bash
cmake -S . -B build-gold -DCMAKE_BUILD_TYPE=RelWithDebInfo -DAMReX_ASSERTIONS=ON \
      -DERF_ENABLE_MPI=ON -DERF_PRECISION=DOUBLE -DERF_ENABLE_TESTS=ON -DERF_ENABLE_FCOMPARE=ON
cmake --build build-gold -j 4
```

Gold files generated with Apple Clang or on a GPU can differ from GCC by more than the
tolerance. If you can't build on Linux, generate them anyway, then confirm the GCC
regression job passes on the PR before asking for review.

Enable the same optional features (`ERF_ENABLE_PARTICLES`, `ERF_ENABLE_NETCDF`, ...) that
the affected tests' guards in `Tests/CTestList.cmake` require.

### 4. Run and copy

For each affected test:

```bash
ctest --test-dir build-gold -R '^<Name>$'            # fails against the old gold; that's fine
PLT=plt00010   # the PLTFILE argument of this test's add_test_r line in Tests/CTestList.cmake
rm -rf Tests/ERFGoldFiles/<Name>
cp -R build-gold/Tests/test_files/<Name>/$PLT Tests/ERFGoldFiles/<Name>
```

For a **new test**, `Tests/ERFGoldFiles/<Name>` doesn't exist yet. The first run fails in
fcompare, but it still writes the plotfile; copy it the same way.

### 5. Verify

```bash
ctest --test-dir build-gold -R '^<Name>$' --output-on-failure      # must pass now
du -sh Tests/ERFGoldFiles/<Name>                                  # keep it small
git status --short Tests/ERFGoldFiles/                            # only the intended tests
```

If a gold directory is large, reduce the test (fewer cells, fewer plot variables with
`erf.plot_vars_1`, one plotfile) rather than committing a big reference.

Some super-droplet tests keep machine-specific gold files outside this repository (see
`ERF_TEST_ENABLE_EXTRA_SDM_TESTS` in `Tests/CMakeLists.txt`). Don't copy those here.

### 6. Explain

Stage gold files explicitly (`git add Tests/ERFGoldFiles/<Name>`). In the PR description,
list each updated test, the fields that changed, the size of the change, and why, so
reviewers can tell an intended answer change from a regression.
