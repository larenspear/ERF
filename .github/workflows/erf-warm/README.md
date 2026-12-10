# Warm ERF images (fork-only, for EARL)

`erf-warm` (CPU) and `erf-cuda-warm` (CUDA `sm_80`) are a published `erf-dev` or
`erf-cuda-dev` image, pinned by digest, plus ERF built from source at the same
commit:

| Path | Contents |
| --- | --- |
| `/opt/erf/src` | ERF checkout with submodules and `.git` (`$ERF_SRC`) |
| `/opt/erf/build` | Ninja build tree configured with `/etc/erf/erf-dev.cmake` (`$ERF_BUILD`) |
| `/opt/erf/build/Exec/erf_exec` | the built executable, on `PATH` |

A source change recompiles only the files that change and the files that
include them, then relinks. Always build the `erf_exec` target. The image
builds only that target, so a plain `cmake --build` would also build the other
executables from scratch.

The workflow `.github/workflows/erf-warm.yml` runs on manual dispatch on
`larenspear/ERF` and publishes to `ghcr.io/larenspear/`. Before publishing, it
checks the following in fresh containers:

- The build tree is up to date. A dry run (`ninja -n`) may list only
  `AMReX_buildInfo.cpp`, which AMReX regenerates on every build, and the
  relink.
- Touching one `Source/PBL` file recompiles at most three files.
- For CPU, the executable reports the commit and runs two steps of
  ScalarAdvDiff.

## Labels

- `org.opencontainers.image.base.name`: the development image digest.
- `org.opencontainers.image.revision`: the ERF commit.

A candidate's identity is the warm image digest plus the patch.

## Use with a patch (Docker)

```sh
docker run --rm -it -v "$PWD/candidate.patch:/tmp/candidate.patch:ro" \
  ghcr.io/larenspear/erf-warm@sha256:<digest> bash -c '
    git -C "$ERF_SRC" apply /tmp/candidate.patch &&
    cmake --build "$ERF_BUILD" --target erf_exec &&
    erf_exec --describe-json'
```

## Use on Perlmutter (podman-hpc)

The build tree records the absolute paths `/opt/erf/src` and `/opt/erf/build`.
Keep each candidate in its own directory on `$SCRATCH` and mount it back at
`/opt/erf`. `cp -a` keeps the timestamps that make the rebuild incremental.

```sh
IMG=ghcr.io/larenspear/erf-warm@sha256:<digest>
podman-hpc pull "$IMG"

# Once per warm image: copy the baseline out of the image.
base=$SCRATCH/earl/warm-<digest>
mkdir -p "$base"
podman-hpc run --rm -v "$base:/out" "$IMG" cp -a /opt/erf/. /out/

# Per candidate: copy the baseline, apply the patch, rebuild, run.
cand=$SCRATCH/earl/cand-<id>
cp -a "$base" "$cand"
git -C "$cand/src" apply candidate.patch
podman-hpc run --rm -v "$cand:/opt/erf" "$IMG" \
  cmake --build /opt/erf/build --target erf_exec --parallel 4
srun -n 4 podman-hpc run --rm --mpi -v "$cand:/opt/erf" -v "$PWD:/work" -w /work "$IMG" \
  /opt/erf/build/Exec/erf_exec inputs ...
```

Run builds in a compute job. Login nodes are limited to `-j4`.

## Caveats

- **Untested.** Nothing has run on Perlmutter yet, including the Cray MPICH
  swap (`--mpi`) for this image's MPICH.
- **The first rebuild may recompile more than expected.** `cp -a` keeps
  timestamps, and `git apply` updates only the files it patches. Copying
  without `-a`, a `git checkout`, or a filesystem that drops timestamps
  rebuilds more. Run `ninja -n` to see how much will rebuild.
- **Wide changes rebuild most of ERF.** A patch to a widely included header,
  or a change to the CMake options, rebuilds most of ERF whatever image you
  start from.
- **The CUDA image needs a GPU to run.** `erf-cuda-warm` is built and checked
  for incremental rebuilds on a runner without a GPU. Run it only on a GPU
  node, with `--gpu`.
