# ERF's Spack package

`spack_repo/erf` is a [Spack](https://spack.io) package repository with one
package, `erf`, and one override, `amrex`.

## Getting Started

Use Spack 1.1 or newer and a recent `spack/spack-packages` checkout.

Register the repository from a local checkout or directly from GitHub:

```sh
# From a local ERF checkout
spack repo add /path/to/ERF/Build/spack/spack_repo/erf

# Or directly from GitHub, without a local checkout
spack repo add https://github.com/erf-model/ERF.git
```

Then install ERF or inspect its build options:

```sh
spack install erf                                      # latest release, MPI on, double precision
spack install erf@26.11 +netcdf +noahmp +rrtmgp +fft     # release with optional physics and I/O
spack info erf                                         # available variants
```

Keep Spack's builtin repository (`spack/spack-packages`, registered by default)
registered too. It supplies the build systems and dependencies, including
AMReX, MPI, NetCDF, and GoogleTest.

## Build options and limitations

For GPU builds, use `+cuda cuda_arch=<n>`, `+rocm amdgpu_target=<gfx>`, or
`+sycl %oneapi`.

The `+rrtmgp` and `+noahmp` variants enable RTE-RRTMGP radiation and Noah-MP.
For ERF 26.09 to 26.11 only, `+eamxx_shoc` builds the EAMxx SHOC turbulence;
later versions have only the native SHOC, which needs no variant. The recipe
fetches the sources and the required Kokkos stack (Kokkos itself from 26.12, EKAT
and its Kokkos before) at the commits pinned by the selected ERF version.

The following platform and toolchain limits apply:

* Through ERF 26.11, RRTMGP and EAMxx SHOC are unavailable on Apple Silicon with
  ERF's EKAT pins.
* For ERF releases through 26.09, SYCL builds with RRTMGP or SHOC need oneAPI
  older than 2026. ERF 26.11 and development use the newer EKAT/Kokkos stack,
  which supports oneAPI 2026.
* OpenMP on macOS needs GCC for C and C++ throughout the dependency tree:
  `spack install erf +openmp %%c,cxx=gcc`.
* CUDA builds with `+tools` require ERF 26.09 or newer.
* GPU builds with RRTMGP or SHOC require a single GPU architecture for their
  bundled Kokkos.

## Documentation

See [Getting Started](https://erf.readthedocs.io/en/latest/GettingStarted.html)
for instructions on running an ERF example. The
[ERF documentation](https://erf.readthedocs.io/en/latest/) describes the model,
build options, and input parameters.

The [Spack documentation](https://spack.readthedocs.io/en/latest/) covers
package installation, compilers, environments, and package development.

## Development model

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for how to contribute to ERF
development.

This repository contains ERF's maintained Spack recipe. Spack's builtin
repository also carries an `erf` package, which may lag behind this version.
Registering this repository puts it ahead of builtin, so `spack install erf`
uses this recipe.

| File | Purpose |
|---|---|
| `spack_repo/erf/packages/erf/package.py` | ERF recipe for releases from 23.10 and `develop`, with variants for supported build options |
| `spack_repo/erf/packages/amrex/package.py` | AMReX override adding `particles_precision` for `ERF_PARTICLES_PRECISION` |
| `spack_repo/erf/repo.yaml` | Repository namespace (`erf`) and package API version |
| `check_pins.py` | Checks dependency pins against ERF's source tree and EKAT's dependencies (to 26.11) |
| `../../spack-repo-index.yaml` | Locates this repository for `spack repo add <git URL>` |

When updating the package:

* After changing dependency pins, run `python3 Build/spack/check_pins.py`
  from the ERF root. The RRTMGP/Kokkos (RRTMGP/EKAT through 26.11) and Noah-MP
  commits, and the AMReX commit used by `@develop` or a release in
  `_amrex_release_commits`, must match ERF's submodule pins. For 26.09 to 26.11
  the E3SM commit must match those releases' `Build/GNU_Ekat/eamxx_clone.sh`.
  Use `--fix` to update the recipe's development Noah-MP and AMReX pins.
* For a new release, add the version and tarball's SHA-256 checksum
  (`spack checksum erf <version>`), plus its Noah-MP pin
  (`git ls-tree <tag> Submodules/Noah-MP`). Check the AMReX gitlink too; if
  the release needs fixes beyond the AMReX tag, add its exact commit to
  `_amrex_release_commits`.
* To expose a supported CMake option, add a variant with
  `when="@<first release>:"`, its `define_from_variant` in `cmake_args`, and
  any conflicts ERF's CMake enforces.
* Remove the AMReX override once spack-packages carries the
  `particles_precision` variant, which maps to `ERF_PARTICLES_PRECISION`.

ERF releases from 24.10 usually use the AMReX release of the same month.
ERF 24.10 uses AMReX 24.11 for an API added after the AMReX 24.10 tag. ERF
26.11 uses its exact AMReX submodule commit through `amrex@develop commit=...`:
that commit includes fixes beyond AMReX 26.11, including the FillPatch fix
for multilevel tests with Clang floating-point exception trapping. The commit
is fixed; it does not follow the AMReX development branch. Before ERF 25.03,
embedded boundaries are off, matching ERF's CMake settings. ERF 23.10 through
24.09 use their bundled AMReX.

## Container images

`.github/workflows/spack-containers.yml` builds and publishes runnable images
from this recipe to GitHub Container Registry (GHCR):

* `ghcr.io/erf-model/erf` — CPU (`x86_64_v3`) on a digest-pinned Ubuntu 24.04
  base, with tags `development` and `<latest release>`.
* `ghcr.io/erf-model/erf-cuda` — CUDA `sm_80` on a digest-pinned NVIDIA
  Ubuntu 24.04 runtime base, with tags `development-sm80` and
  `<latest release>-sm80`. Run with the host GPU driver exposed and
  `amrex.use_gpu_aware_mpi=0`.

Each tag also has an immutable dated twin (`<tag>-YYYYMMDD`). Both images
include MPICH (built without CUDA awareness), NetCDF, HDF5, Noah-MP, RRTMGP,
FFT, and particles. `erf_exec` is on `PATH`, example inputs are under
`share/erf/examples`, and ERF's static build archives are pruned from the
runtime prefix.

Development images build the exact commit that triggered the workflow and record
it in the `org.opencontainers.image.revision` label. Before building, each job
verifies the concretized Spack plan (external CUDA toolkit, intended GCC for
ERF/AMReX/Kokkos, and `mpich~cuda`). Before publishing any dated or moving tag,
each job verifies the image contract: no entrypoint or startup banner, matching
CUDA runtime version, requested `--describe-json` features, and an on-disk size
budget.

### Development images

Each runtime image has a development twin for building ERF from source:

* `ghcr.io/erf-model/erf-dev` — the CPU image's dependencies on the same
  Ubuntu 24.04 base.
* `ghcr.io/erf-model/erf-cuda-dev` — the CUDA image's dependencies on NVIDIA's
  digest-pinned CUDA 12.8 `devel` base, which adds `nvcc` and the CUDA headers.

The tags match the runtime images. A development image contains the same
Spack-built AMReX, MPICH, NetCDF, HDF5, and FFT as its runtime twin, plus
GCC 12, CMake, Ninja, ccache, and Git. It does not contain ERF. Mount an ERF
checkout with its submodules and configure it with the initial cache at
`/etc/erf/erf-dev.cmake`, which the workflow generates from this recipe:

```sh
git clone --recurse-submodules https://github.com/erf-model/ERF.git
docker run --rm -it -v "$PWD/ERF:/src" ghcr.io/erf-model/erf-dev:development bash -c '
  cmake -S /src -B /src/build-container -C /etc/erf/erf-dev.cmake &&
  cmake --build /src/build-container --target erf_exec --parallel 4'
```

The resulting `erf_exec` has the build options of the runtime image with the
same tag. RRTMGP, Kokkos, and Noah-MP build from the checkout's submodules.
AMReX comes from the image (`ERF_USE_INTERNAL_AMREX=OFF`). To build a
modified ERF against a fixed environment, pin the image by digest and record
that digest with the source commit and any patches.

A development image is published only after it builds ERF from source. For
the CPU image, the workflow configures ERF at the commit or release the
image was built for, builds `erf_exec`, runs two steps of `ScalarAdvDiff`,
and checks that `--describe-json` reports that commit. The runners have no
GPU, so for the CUDA image the workflow only configures ERF, which shows
that `nvcc`, the CUDA build of AMReX, and the recipe's options resolve.

## License

See [LICENSE.md](../../LICENSE.md) for ERF's license.

## Citation

See the [main README](../../README.md#citation) for publications to cite
when using ERF.
