---
type: operations
title: Building ERF
description: How to build ERF. Covers the CMake build (ERF_ENABLE_* options, backend selection, internal or external AMReX, Kokkos and RTE-RRTMGP, Noah-MP, NetCDF/HDF5, plugin directories, the ERF::erf library and erf_setup_executable), the GNU Make build (Exec/Make.ERF, USE_* flags, ERF_PROBLEM_DIR), git submodules, Build/ helper scripts, the in-tree Spack repository, containers, HPC system guides, and documentation builds.
tags: [build, cmake, gnu-make, submodules, kokkos, rrtmgp, noahmp, netcdf, spack, containers, hpc]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-02T20:48:38.594Z
sources:
  - id: openwiki-source-80d4f79cdbdc5b9c92198f57
    resource: repo://Build/spack/README.md
  - id: openwiki-source-d44494ef3e497fea81240ef8
    resource: repo://CMakeLists.txt
  - id: openwiki-source-c4aa3c2f0991f1259a295bcf
    resource: repo://Exec/CMakeLists.txt
  - id: openwiki-source-e99101f08e929cafae6bb19d
    resource: repo://Exec/Make.ERF
  - id: openwiki-source-5648fc6e5fb6095acec1bc27
    resource: repo://spack-repo-index.yaml
generated: { by: "pi", at: "2026-12-02T20:48:38.594Z" }
---

# Building ERF

ERF builds with **CMake** (the primary path, used by CI and tests) or **GNU Make** (AMReX-style, per-problem directory). Both produce one executable that runs every problem. The full user guide is in `Docs/sphinx_doc/building*.rst`, `buildingHPC.rst`, `buildingTroubleshooting.rst`, and the per-machine pages (`perlmutter_build_run.rst`, `kestrel_build_run.rst`, `aurora_build_run.rst`).

## Submodules (`.gitmodules`)

| Path | Repository | Needed for |
|---|---|---|
| `Submodules/AMReX` | amrex-codes/amrex | Always, unless you use an external AMReX |
| `Submodules/RRTMGP` | E3SM-Project/rte-rrtmgp (branch `jgfouca/more_perf`) | RRTMGP radiation |
| `Submodules/kokkos` | kokkos/kokkos | RRTMGP, unless you provide an installed Kokkos |
| `Submodules/Noah-MP` | erf-model/noahmp | Noah-MP land surface |
| `Submodules/googletest` | google/googletest | Unit tests |

To fetch them, run `git submodule update --init --recursive`, or only the ones you need.

## CMake

`CMakeLists.txt` requires CMake 3.20 or newer. It adds Fortran to the project languages only when a Fortran-based option is on (Noah-MP or the Morrison, WSM6, or WDM6 Fortran bridges).

### Main options

| Option | Default | Effect |
|---|---|---|
| `ERF_ENABLE_MPI`, `ERF_ENABLE_OPENMP` | OFF | Parallelism |
| `ERF_ENABLE_CUDA` / `_HIP` / `_SYCL` | OFF | GPU backend. At most one of OpenMP, CUDA, HIP, and SYCL may be on; more than one is a configure error. GNU Make enforces the same rule for `USE_OMP`/`USE_CUDA`/`USE_HIP`/`USE_SYCL`. `ERF_ENABLE_NVHPC` adds NVHPC math libraries for CUDA. |
| `ERF_PRECISION` | `DOUBLE` | `SINGLE` or `DOUBLE`. `ERF_PARTICLES_PRECISION` follows it by default. |
| `ERF_USE_INTERNAL_AMREX` | ON | `add_subdirectory(Submodules/AMReX)`. If OFF, it uses `find_package(AMReX)`. |
| `ERF_ENABLE_NETCDF` | OFF | Real-data I/O and NetCDF plotfiles. `ERF_ENABLE_HDF5` follows it. |
| `ERF_ENABLE_PARTICLES` | OFF | Tracers and super-droplet microphysics |
| `ERF_ENABLE_RRTMGP` | OFF | RTE-RRTMGP. Turns on Kokkos and C++20. |
| `ERF_ENABLE_NOAHMP` | OFF | Noah-MP (Fortran) |
| `ERF_ENABLE_WINDFARM` | OFF | Wind-farm parametrizations |
| `ERF_ENABLE_FIRE` / `_FLOOD` / `_DUST` / `_MOVING_BODIES` | OFF | Coupling layers, with `ERF_FIRE_ENGINE_DIRS`, `ERF_FLOOD_ENGINE_DIRS`, `ERF_DUST_MODEL_DIRS` (plus `ERF_NUM_DUST_SCALARS`), and `ERF_STRUCTURE_MODEL_DIRS` (see [Couplings](../integrations/coupling-plugins.md)) |
| `ERF_ENABLE_WSM6_FORT`, `ERF_ENABLE_WDM6_FORT` (and the cache variable `ERF_ENABLE_MORR_FORT`) | OFF | Fortran microphysics bridges. WSM6 and WDM6 require `DOUBLE`. |
| `ERF_ENABLE_TESTS`, `ERF_ENABLE_REGRESSION_TESTS_ONLY`, `ERF_ENABLE_UNIT_TESTS`, `ERF_ENABLE_FCOMPARE` | OFF | Tests and the AMReX `fcompare` tool (see [Testing](../testing/regression-and-unit-tests.md)) |
| `ERF_ENABLE_SBM_AMR_QUALIFICATION` | OFF | Separate qualification build for spectral-bin microphysics (SBM) on AMR |
| `ERF_ENABLE_ML_UPHYS_DIAGNOSTICS` | OFF | ML microphysics diagnostics in SDM |
| `ERF_ENABLE_TOOLS`, `ERF_ENABLE_DOCUMENTATION` | OFF | Extra tools (`Exec/Tools`, for example `erf_plt_to_nc` from `Source/Tools/ERF_PlotfileToNetCDF.cpp` with NetCDF), and Doxygen/Sphinx docs |
| `ERF_DIM` | 3 | Only 3 is supported |

`CMake/` holds the helpers:

- `SetAmrexOptions.cmake`: AMReX components such as EB and FFT.
- `SetERFCompileFlags.cmake`, `SetRpath.cmake`, `UtilityTargets.cmake`.
- `FindNetCDF.cmake`.
- `CrayDetection.cmake` and `CrayCompilerDetection.cmake`, which configure Cray PE and MPI manually.
- `ERFConfig.cmake.in` for installs.

### Kokkos and RRTMGP

With `ERF_ENABLE_RRTMGP`, Kokkos is built from `Submodules/kokkos` (Kokkos 5.1 or newer with the legacy View, matching backends) unless `-DKokkos_ROOT` or `-DKokkos_DIR` points at an install. A `Kokkos_ROOT` set only in the environment isn't used. An installed Kokkos whose GPU backend doesn't match aborts configure. RRTMGP is then added from `Submodules/RRTMGP/cpp`. `main()` finalizes Kokkos only if it was initialized.

### Targets

- **`Exec/CMakeLists.txt`.** Builds the OBJECT library `erf_srclib` (alias **`ERF::erf`**) through `build_erf_lib` in `CMake/BuildERFExe.cmake`, which lists every source file. It then builds `erf_exec` from `Exec/ERF_Prob.cpp` with `build_erf_exe`. A parent project that sets `ERF_BUILD_LIBRARY_ONLY` gets only the library.
- **`erf_setup_executable(target)`.** Lets a parent project build its own executable against `ERF::erf` with its own problem file (`Tests/ParentExecutable/`).
- **Install.** Installs headers, the library, and `ERFConfig.cmake`.

`Build/cmake.sh` is the reference configure line (MPI, tests, and fcompare on, Release). The other `Build/cmake_*.sh` scripts are variants for CUDA, HIP, SYCL, macOS, NetCDF, particles, radiation, Noah-MP, FFT, multiblock, and Kokkos-heavy builds. `Build/setup_cmake_validation.sh` and `wrapper_clean_build*.sh` wrap clean builds.

## GNU Make

Each run directory has a `GNUmakefile` that sets options and includes `Exec/Make.ERF`. `Exec/GNUmakefile` is the default: gnu, MPI on, NetCDF on, `DEBUG = FALSE`, `TEST = TRUE`, and `ERF_PROBLEM_DIR = $(ERF_HOME)/Exec`.

`Exec/Make.ERF`:

- Sets `AMREX_HOME ?= $(ERF_HOME)/Submodules/AMReX` and includes AMReX's `Make.defs`. EB is always on (`USE_EB = TRUE`).
- Maps `USE_*` flags to `ERF_USE_*` defines and source directories: `USE_NETCDF`, `USE_PARTICLES`, `USE_FFT`, `USE_NOAHMP` (`NOAHMP_HOME`), `USE_RRTMGP` (builds Kokkos under `Submodules/kokkos/build/<config>` unless `ERF_KOKKOS_HOME` is set), `USE_FIRE`/`FIRE_HOME`, `USE_FLOOD`/`FLOOD_HOME`, `USE_DUST`/`DUST_HOME`/`NUM_DUST_SCALARS`, `USE_WINDFARM`, `USE_MORR_FORT`, `USE_WSM6_FORT`, `USE_WDM6_FORT`, and `USE_CUDA`/`HIP`/`SYCL`.
- Includes every `Source/*/Make.package` and the problem directory's `Make.package` (`ERF_PROBLEM_DIR ?= $(CURDIR)`).
- Rejects retired variables with explicit hints. For example, the `EKAT_*` variables point to their `ERF_KOKKOS_*` replacements, and `USE_SHOC`/`USE_EAMXX_SHOC` say to use `erf.pbl_type = NATIVE_SHOC`.

`Build/GNU_Kokkos/` has helper commands for building Kokkos for GNU Make, including Perlmutter CUDA.

## Spack

`Build/spack/spack_repo/erf/` is an in-tree Spack repository with packages `erf` and an `amrex` override. `spack-repo-index.yaml` at the root lets you run `spack repo add https://github.com/erf-model/ERF.git` directly (Spack 1.1 or newer). Variants include `+netcdf`, `+noahmp`, `+rrtmgp`, `+fft`, `+cuda cuda_arch=…`, `+rocm amdgpu_target=…`, and `+sycl %oneapi`. `Build/spack/check_pins.py` checks pinned dependency versions. See `Build/spack/README.md`.

## Containers and HPC

- `Build/erf_containerfile` and `Docs/sphinx_doc/containers.rst` show a CUDA container for Perlmutter (`podman-hpc`, shifter). The `spack-containers` workflow builds Spack-based images (see [CI workflows](ci-workflows.md)).
- `Build/machines/aurora_erf.profile` holds the Aurora environment, and `Build/Perlmutter/` holds Perlmutter CMake scripts (CUDA; RRTMGP plus Noah-MP; HDF5/NetCDF/FFTW). `hpcSystemGuides.rst` indexes the site guides.

## Documentation

- `Docs/sphinx_doc/` is the Sphinx user and theory guide, published to Read the Docs (`.readthedocs.yml`).
- `Docs/Doxyfile*` and `Docs/main.dox` produce the Doxygen API docs.
- `Docs/BuildDocs.sh` builds both locally, and `ERF_ENABLE_DOCUMENTATION` adds them to CMake.
- The `docs` workflow builds and deploys HTML.

## Inspecting a build

`erf_exec --describe` (or `--describe-json`, `--describe-yaml`) prints what the binary was built with (`Source/IO/ERF_BuildDescription.cpp`). Run records and provenance capture the same information (see [Output and diagnostics](io-and-diagnostics.md)).
