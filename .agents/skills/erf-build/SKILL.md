---
name: erf-build
description: Configure and build ERF with CMake or GNU Make, choose optional features (MPI, OpenMP, CUDA, HIP, SYCL, NetCDF, particles, RRTMGP, Noah-MP, wind farm, fire, flood, dust, moving bodies, FFT) and precision, and diagnose ERF build failures. Use when asked to build, compile, configure, rebuild or set up ERF, enable a feature flag, build for a GPU, build tests, or fix a CMake, GNU Make, Kokkos, NetCDF or link error.
---

# Build ERF

ERF builds with CMake (the path CI and the tests use) or GNU Make. Both produce one
executable that runs every problem.

## Checklist

```
- [ ] 1. Submodules present for the features you need
- [ ] 2. Configure in a fresh build directory
- [ ] 3. Build with a bounded job count
- [ ] 4. Confirm the binary has the features (--describe)
- [ ] 5. Run a smoke test
```

### 1. Submodules

| Submodule | Needed for |
|---|---|
| `Submodules/AMReX` | Always, unless `-DERF_USE_INTERNAL_AMREX=OFF` with an installed AMReX |
| `Submodules/googletest` | `ERF_ENABLE_TESTS` or `ERF_ENABLE_UNIT_TESTS` |
| `Submodules/kokkos`, `Submodules/RRTMGP` | `ERF_ENABLE_RRTMGP` (the Kokkos RRTMGP backend) |
| `Submodules/Noah-MP` | `ERF_ENABLE_NOAHMP` |

```bash
git submodule update --init Submodules/AMReX Submodules/googletest
```

### 2. Configure (CMake)

Start from the reference line in `Build/cmake.sh`, or:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
      -DERF_ENABLE_MPI=ON -DERF_ENABLE_TESTS=ON -DERF_ENABLE_FCOMPARE=ON
```

Main options (all default OFF unless noted):

| Option | Effect |
|---|---|
| `ERF_ENABLE_MPI`, `ERF_ENABLE_OPENMP` | Parallelism |
| `ERF_ENABLE_CUDA`, `_HIP`, `_SYCL` | GPU backend. At most one of OpenMP, CUDA, HIP and SYCL. |
| `ERF_PRECISION` | `DOUBLE` (default) or `SINGLE` |
| `ERF_ENABLE_NETCDF` | WRF/metgrid input, NetCDF output. Noah-MP needs a NetCDF built with parallel I/O. |
| `ERF_ENABLE_PARTICLES` | Tracers and super-droplet microphysics |
| `ERF_ENABLE_RRTMGP` | Kokkos RRTMGP backend; turns on Kokkos and C++20. The AMReX RRTMGP backend needs only NetCDF. |
| `ERF_ENABLE_NOAHMP` | Noah-MP (adds Fortran) |
| `ERF_ENABLE_WINDFARM`, `_FIRE`, `_FLOOD`, `_DUST`, `_MOVING_BODIES` | Optional physics and plugin couplings (`ERF_FIRE_ENGINE_DIRS` and similar for out-of-tree engines) |
| `ERF_ENABLE_TESTS`, `_UNIT_TESTS`, `_REGRESSION_TESTS_ONLY`, `_FCOMPARE` | Tests and AMReX `fcompare` |

The `Build/cmake_*.sh` scripts hold ready configure lines for CUDA, HIP, SYCL, macOS,
NetCDF, particles, radiation, Noah-MP and FFT. `Build/Perlmutter/` and
`Build/machines/aurora_erf.profile` hold machine setups.

### 3. Build

```bash
cmake --build build -j 4
```

Keep the job count small on shared login nodes (`-j4` or less). A full CUDA or HIP build
can need several GB per job; see "Out of Memory During Compilation" in
`Docs/sphinx_doc/buildingTroubleshooting.rst`.

### 4. Confirm

```bash
build/Exec/erf_exec --describe    # or --describe-json
```

It lists precision, backends and every `ERF_USE_*` feature compiled in. A run that selects a
feature not compiled in aborts at startup with a message naming it.

### 5. Smoke test

```bash
cd build && ctest -R '^DensityCurrent$' --output-on-failure
```

## GNU Make

```bash
make -C Exec -j 4 USE_MPI=TRUE USE_NETCDF=FALSE
```

`Exec/GNUmakefile` sets defaults; `Exec/Make.ERF` maps `USE_*` flags (`USE_CUDA`,
`USE_PARTICLES`, `USE_RRTMGP`, `USE_NOAHMP`, `USE_WINDFARM`, `USE_FIRE`/`FIRE_HOME`, ...) to
`ERF_USE_*` defines. The executable is `ERF3d.<compiler>.<options>.ex` (the name encodes the
configuration; match it with `ERF3d.*.ex`). Retired variables (`EKAT_*`, `USE_SHOC`, `USE_EAMXX_SHOC`) stop the
build with a hint naming the replacement.

## Common failures

| Symptom | Cause and fix |
|---|---|
| `At most one of ERF_ENABLE_OPENMP, ERF_ENABLE_CUDA, ...` | Two backends on. Pick one. |
| `Kokkos submodule not found` | Run `git submodule update --init Submodules/kokkos`, or pass `-DKokkos_ROOT=`. An environment `Kokkos_ROOT` alone isn't used. |
| Kokkos backend mismatch | The installed Kokkos was built for another GPU backend. Drop `Kokkos_ROOT` to build the submodule. |
| `'netcdf_par.h' file not found` | NetCDF isn't a parallel build (for example Homebrew's). Use a parallel `netcdf-c` over MPI-enabled HDF5. |
| WSM6/WDM6 Fortran bridge with `SINGLE` | Those bridges need `DOUBLE`. |
| Settings don't change after reconfigure | Stale cache, especially on Cray. Use a fresh build directory. |
| `identifier "zero" is undefined in device code` | A constant from `ERF_NumericalConstants.H` passed by reference in a device lambda. Wrap it: `amrex::Real(zero)`. |
| Single-precision build fails | A bare double literal or `double` variable in new code. Use `amrex::Real` and the named constants. |

For anything else, start with the "Quick Diagnostic" section of
`Docs/sphinx_doc/buildingTroubleshooting.rst`.
