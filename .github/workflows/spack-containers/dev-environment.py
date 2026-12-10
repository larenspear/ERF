"""Write the build environment of an installed ERF spec for a development image.

Usage: spack python dev-environment.py "<spec>" <output directory>

A development image carries ERF's dependencies, not ERF. This script lists those
dependencies and turns the recipe's CMake arguments into an initial cache, so a
source checkout configured with `cmake -C /etc/erf/erf-dev.cmake` builds with
the options and dependencies of the runtime image built from the same spec.

Outputs:
  roots.txt      /<hash> of every installed link or run dependency, for spack buildcache push
  prefixes.txt   their prefixes, ':'-separated, for CMAKE_PREFIX_PATH
  bin-path.txt   their existing bin directories, ':'-separated, for PATH
  erf-dev.cmake  the CMake initial cache
"""

import os
import re
import sys

import spack.cmd
import spack.store

# Arguments that point into the Spack build stage. A source checkout has its own copies.
STAGE_ONLY = re.compile(r"FETCHCONTENT_SOURCE_DIR_")
DEFINE = re.compile(r"-D([^:=]+)(?::([A-Z]+))?=(.*)", re.S)


def cmake_quote(value):
    return value.replace("\\", "\\\\").replace('"', '\\"')


def main(text, outdir):
    abstract = spack.cmd.parse_specs([text])[0]
    found = spack.store.STORE.db.query(abstract, installed=True)
    if len(found) != 1:
        raise SystemExit(f"{len(found)} installed specs match {text}; expected one")
    erf = found[0]

    # Externals (the CUDA toolkit, build tools) come from the base image or apt, not Spack.
    deps = [
        node
        for node in erf.traverse(root=False, deptype=("link", "run"))
        if not node.external
    ]
    if not any(node.name == "amrex" for node in deps):
        raise SystemExit("amrex is not an installed link dependency of erf")

    build_type = erf.variants["build_type"].value if "build_type" in erf.variants else "Release"
    lines = [
        "# CMake initial cache for building ERF from source in this image.",
        "# Generated from the ERF Spack recipe for the runtime image's spec:",
        f"#   {erf.format('{name}{@version}{variants}')}",
        f"#   /{erf.dag_hash()}",
        "# Usage: cmake -S <ERF checkout> -B <build> -C /etc/erf/erf-dev.cmake",
        f'set(CMAKE_BUILD_TYPE "{build_type}" CACHE STRING "")',
    ]
    for arg in erf.package.cmake_args():
        if not arg:
            continue  # a variant this version does not have
        match = DEFINE.fullmatch(arg)
        if not match:
            raise SystemExit(f"unexpected CMake argument from the recipe: {arg!r}")
        name, kind, value = match.groups()
        if STAGE_ONLY.match(name):
            continue
        lines.append(f'set({name} "{cmake_quote(value)}" CACHE {kind or "STRING"} "")')

    prefixes = [str(node.prefix) for node in deps]
    bins = [os.path.join(p, "bin") for p in prefixes if os.path.isdir(os.path.join(p, "bin"))]

    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "roots.txt"), "w") as f:
        f.write("\n".join(f"/{node.dag_hash()}" for node in deps) + "\n")
    with open(os.path.join(outdir, "prefixes.txt"), "w") as f:
        f.write(":".join(prefixes))
    with open(os.path.join(outdir, "bin-path.txt"), "w") as f:
        f.write(":".join(bins))
    with open(os.path.join(outdir, "erf-dev.cmake"), "w") as f:
        f.write("\n".join(lines) + "\n")

    print(f"{len(deps)} dependencies of /{erf.dag_hash(7)}:")
    for node in deps:
        print(f"  {node.format('{name}{@version}{/hash:7}')}")
    print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
