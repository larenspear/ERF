---
name: erf-triage-ci
description: Investigate a failing ERF GitHub Actions check on a pull request or on development - find the failing workflow and step, pull the log and test artifacts, classify the failure (style, lint, compiler warning, GPU or single-precision compile error, unit test, regression fcompare difference, timeout, infrastructure), reproduce it locally and propose the fix. Use when asked why CI failed, to fix a red check, to debug a failing GitHub Actions job, a failing ctest in CI, a codespell or whitespace failure, or a CUDA, HIP or SYCL build error in ERF's CI.
---

# Triage a failing ERF CI check

Workflows live in `.github/workflows/`. The ones that gate code changes:

| Workflow (check name) | What fails it |
|---|---|
| `gcc.yml` (Linux GCC; `ci-required` aggregates the matrix) | Any compiler warning, unit tests (`-L unit`), SBM, auxiliary, SHOC, parallel and regression tests, GNU Make build on merges |
| `ci.yml` (ERF CI, MPICH; pushes to development only) | Warnings, unit-test registration, regression tests |
| `cuda-ci.yml`, `hip.yml`, `sycl.yml` | Device compile and link errors (no tests run). PRs build DOUBLE; SINGLE builds on merge. |
| `macos.yml`, `windows.yml` | Platform build and tests |
| `gcc-rrtmgp.yml` | NetCDF and RRTMGP/Kokkos builds |
| `parent-project.yml` | ERF built from a parent CMake project |
| `style.yml` | Tabs, trailing whitespace, codespell |
| `lint.yml` | actionlint and shellcheck on workflows, cache-workflow contract tests |
| `docs.yml` | Sphinx/Doxygen build |

## Checklist

```
- [ ] 1. Identify the failing job and step
- [ ] 2. Get the log and artifacts
- [ ] 3. Classify the failure
- [ ] 4. Reproduce locally
- [ ] 5. Fix and verify; rerun only for infrastructure failures
```

### 1-2. Find and fetch

```bash
gh pr checks <PR> --repo erf-model/ERF                      # or on your fork
gh run list --repo erf-model/ERF --branch <branch> --limit 5
gh run view <run-id> --repo erf-model/ERF --log-failed > failed.log
gh run download <run-id> --repo erf-model/ERF --pattern 'erf-test-results-*'
gh run download <run-id> --repo erf-model/ERF --pattern 'backtraces-*'
```

The test-results artifact holds `LastTest.log`, `LastTestsFailed.log` and the per-test
results. Backtraces exist only when a test died on a signal.

### 3. Classify

| Symptom in the log | Likely cause | Fix |
|---|---|---|
| `style` job: a file and line listed | Tab, trailing whitespace or misspelling | Fix the text. Add a real word that codespell flags to `.codespell-ignore-words`. |
| `Report` step: `Warnings: N` with N > 0 | New compiler warning (`-DERF_ENABLE_ALL_WARNINGS=ON`) | Fix the warning. Don't silence it with a pragma unless the code is third-party. |
| `identifier "zero" is undefined in device code` (CUDA/HIP) | Constant passed by reference in a device lambda | `amrex::Real(zero)` |
| Lambda capture or `this` errors on device builds | Capturing a member or a host container | Copy to a local `const` or an `Array4` before the `ParallelFor` |
| Only the SINGLE leg fails to build | `double` literal or type mixed with `amrex::Real` | Use `amrex::Real` and `ERF_NumericalConstants.H` |
| Unit test failure | Contract broken or test assumption changed | Run the named test locally with `ctest -R '^Suite\.Test$'` |
| Regression test, fcompare lists field differences | Answer changed | If intended, follow `erf-update-gold`. Otherwise find the regression. |
| `Timeout` on a test | Slower code, oversubscribed runner, or a hang | Check the run time locally, and for deadlocks in MPI code paths |
| `--abort_if_not_all_found` failure | A plot variable was added or removed | Update the gold file or keep the variable list stable |
| Restart or parity test differs | Missing checkpoint field, or nondeterministic ordering | Write and read the new state in `Source/IO/ERF_Checkpoint.cpp` |
| Registry, network, runner lost, `No space left on device` | Infrastructure | Rerun the failed jobs |

### 4. Reproduce

Configure like the failing job. Copy its `cmake` line from the workflow file, for example
the Linux GCC configure step in `gcc.yml`:

```bash
cmake -S . -B build-ci -DCMAKE_BUILD_TYPE=RelWithDebInfo -DAMReX_ASSERTIONS=ON \
      -DERF_ENABLE_MPI=ON -DERF_ENABLE_TESTS=ON -DERF_ENABLE_FCOMPARE=ON \
      -DERF_ENABLE_ALL_WARNINGS=ON -DERF_PRECISION=DOUBLE
cmake --build build-ci -j 4 2>&1 | grep -E 'warning:|error:' | grep -v Submodules
ctest --test-dir build-ci -R '<failing test>' --output-on-failure
```

Style checks locally:

```bash
.github/workflows/style/check_tabs.sh
.github/workflows/style/check_trailing_whitespaces.sh
codespell                      # uses .codespellrc
```

You can't reproduce CUDA, HIP or SYCL errors without the toolchain. Read the first error in
the log and check it against the device-lambda patterns above.

### 5. Rerun policy

- Rerun only jobs that failed for infrastructure reasons: `gh run rerun <run-id> --failed`.
- Don't rerun code failures hoping they pass. Don't cancel runs on `development`; they save
  the shared compiler caches.
- After a fix, push once and let the new run replace the old one. Concurrency groups cancel
  stale PR runs automatically.
