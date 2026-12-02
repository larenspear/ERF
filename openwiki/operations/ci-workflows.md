---
type: operations
title: Continuous integration workflows
description: A map of ERF's CI. Covers the GitHub Actions workflows (Linux GCC and MPICH CPU builds and tests, CUDA, HIP and SYCL compile checks, macOS, Windows, NetCDF+RRTMGP, GNU Make, parent project, style and lint, docs, paper, Spack containers, ccache caching on GHCR, stale-run cancellation, metrics), the ci-required gate, PR versus merge tiers, and the LLNL LC GitLab pipelines.
tags: [ci, github-actions, ccache, ghcr, gitlab, testing, workflows]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T21:21:41.479Z
sources:
  - id: openwiki-source-e023375f1aa3efb53f37ef0d
    resource: repo://.github/actions/ccache-trunk/action.yml
  - id: openwiki-source-79b37831c9c81206da1d88ec
    resource: repo://.github/dependabot.yml
  - id: openwiki-source-164e2da859b5277df81c7d94
    resource: repo://.github/workflows/ci.yml
  - id: openwiki-source-7b9b8b3c39c848937160e0a7
    resource: repo://.github/workflows/gcc.yml
  - id: openwiki-source-210c4c4d7b45aaa17af09a1e
    resource: repo://.github/workflows/post-pr.yml
  - id: openwiki-source-a5b569c6fd25de305ca5e972
    resource: repo://.github/workflows/pr-sync.yml
  - id: openwiki-source-95c9cab570dc7973ec0238cf
    resource: repo://.gitlab/LC/pipelines.yml
generated: { by: "pi", at: "2026-12-02T21:21:41.479Z" }
---

# Continuous integration workflows

ERF's CI lives in `.github/workflows/`, with composite actions in `.github/actions/`, helper scripts in `.github/scripts/`, and self-tests in `.github/tests/`. Pipelines for LLNL Livermore Computing (LC) machines live in `.gitlab/LC/`. PRs target `development`. Commits are squashed on merge, and tagged releases are cut on the first workday of each month after a closed merge window (`CONTRIBUTING.md`).

## Build and test workflows

| Workflow file (name) | Triggers | What it builds and runs |
|---|---|---|
| `gcc.yml` (Linux GCC) | push to `development`, PRs, dispatch | `library` job: GCC, OpenMPI, CMake, matrix over particles ON/OFF and mesh/particle precision. Builds with tests on and runs ctest groups by label (`unit`, `sbm`, `auxiliary`, `shoc`, and selected regression tests). `gnumake` job, merges only: `make -C Exec` plus an out-of-tree structure model build. **`ci-required`** job: fails unless the matrix result is `success` or `skipped`. |
| `ci.yml` (ERF CI) | push to `development` only, dispatch | MPICH matrix over OS and particles. Builds with tests, checks for compiler warnings, lists unit tests, and runs regression tests with `ERF_PARALLEL_TEST_NRANKS='1;2;4'` |
| `cuda-ci.yml`, `hip.yml`, `sycl.yml` | push, PRs, dispatch | GPU-backend builds on hosted runners (compile and link, no GPU). The PR tier builds DOUBLE only, and SINGLE builds on merge to `development`. |
| `macos.yml`, `windows.yml` | push, PRs, dispatch | Platform builds and tests (Windows matrix over MPI, precision, and particles; `ERF_TEST_NRANKS=2`) |
| `gcc-rrtmgp.yml` (Linux GCC NetCDF RRTMGP) | push, PRs, dispatch | NetCDF and RRTMGP/Kokkos builds, using a Spack build cache on GHCR for dependencies |
| `parent-project.yml` (ParentProject) | push, PRs touching `Tests/ParentProject` or `Tests/ParentExecutable` | Builds ERF via `add_subdirectory` with an out-of-tree structure model, and as a library for a parent executable, then runs `ctest -R ParentProject` (see [Couplings](../integrations/coupling-plugins.md)) |

Most build workflows use **path filters**. Changes only to docs, `*.md`/`*.rst`, `paper/`, `Build/spack/`, or other workflows don't trigger them. They also use **concurrency groups** keyed on PR or ref. PR runs cancel in progress. Pushes to `development` finish the active run and keep only the newest pending one.

## Compiler caching

Every build workflow restores and saves a **ccache "trunk"** through `.github/actions/ccache-trunk`:

- It stores the ccache directory as an image on GHCR, using Docker on Linux and ORAS on macOS and Windows, keyed by `CCACHE_TRUNK_KEY` (for example `ubuntu-22.04-x64-gcc-openmpi-DOUBLE-particles-ON`).
- If the trunk misses, it falls back to `actions/cache` with per-SHA keys.
- Registry failures are only warnings.
- Saving needs `packages: write`. Trunks are saved only from non-PR runs on the default branch (`development`), so PRs read but never write them.

`cleanup-cache.yml` (daily) prunes Actions caches. `cache-smoke.yml` (manual) round-trips the trunk to test it. `.github/tests/test_cache_workflows.py` checks workflow cache contracts with mocked registry commands.

## Stale-run cancellation

GitHub doesn't stop a PR's builds when it merges, and fork PRs get a read-only token. To work around that:

- `post-pr.yml` (PR closed) and `pr-sync.yml` (PR synchronize) are no-op workflows whose only job is to trigger `cancel-stale-ci.yml` through `workflow_run`. That workflow runs in the base repository with `actions: write` and cancels runs nobody is waiting for.
- `cleanup-merged-pr-ci.yml` sweeps obsolete PR jobs after each merge (`.github/scripts/cleanup_closed_pr_ci.py`).

## Quality, docs and other workflows

| Workflow | Purpose |
|---|---|
| `style.yml` | Tabs, trailing whitespace (`.github/workflows/style/*.sh`), and codespell (`.codespellrc`, `.codespell-ignore-words`) |
| `lint.yml` | actionlint on workflow files, shellcheck on `run:` blocks and helper scripts, cache-helper and contract tests |
| `docs.yml` | Builds Sphinx and Doxygen HTML (`.github/workflows/dependencies/documentation.sh`) and deploys it |
| `draft-pdf.yml` | Builds the JOSS paper PDF from `paper/` |
| `spack-containers.yml` | Weekly and on tags: builds runnable ERF images from `Build/spack` (MPICH, NetCDF/HDF5, Noah-MP, RRTMGP, FFT, particles; x86_64_v3) and pushes them to GHCR with `development`, release, and dated tags |
| `metrics.yml` | Weekly: CI duration and failure metrics over a window (`.github/workflows/metrics/ci_metrics.py`) |

Dependabot (`.github/dependabot.yml`) bumps the `Submodules/AMReX` submodule monthly and GitHub Actions weekly.

A `.github/workflows/openwiki-update.yml` workflow (daily `openwiki code --update` that opens a PR with `openwiki/` changes) may appear in a working tree after OpenWiki setup. It isn't part of upstream ERF CI, and it needs model-provider API secrets before it can run.


## LLNL LC GitLab pipelines (`.gitlab/LC/`)

`pipelines.yml` and `jobs/*.yml` define build-and-test jobs on LC systems: `dane`, `matrix`, `tioga`, and `tuolumne`. Each can be switched off with `ON_<MACHINE>`. `runners/*.yml` hold the machine-specific runner settings. `gitlab_test.sh` drives the CMake build and ctest, and prints phase timings, the slowest Ninja steps, and the slowest tests.

## Nightly testing

`Tests/Nightly/ERF-tests-cpu-only.ini` and `ERF-tests-cuda.ini` configure AMReX regression-testing-style nightly runs outside GitHub Actions (see [Testing](../testing/regression-and-unit-tests.md)).

## Practical notes

- **Aggregate check.** `ci-required` in `gcc.yml` is a single aggregate status for the Linux GCC matrix, suitable for branch protection. Branch-protection settings themselves aren't in the repository. GPU, macOS, and Windows builds report as separate checks.
- **Gold-file changes.** Changing answers on purpose means updating `Tests/ERFGoldFiles` in the same PR.
- **CI-only changes.** A PR that touches only workflow files triggers the workflows whose path filters list those files.
