# ERF development image: ERF's Spack-built dependencies (the FROM image, pushed by
# spack buildcache push --base-image) plus the compilers and tools to build ERF from a
# source checkout. ERF itself is not in the image; mount a checkout and configure with
#   cmake -S <checkout> -B <build> -C /etc/erf/erf-dev.cmake
ARG SPACK_LAYERS
FROM ${SPACK_LAYERS}

# The Spack packages were compiled on the runner with /usr/bin/gcc-<GCC_VERSION>, and the
# MPI wrappers call that path, so the image installs the same major version at that path.
ARG GCC_VERSION
ARG PREFIX_PATH
ARG BIN_PATH

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       "gcc-${GCC_VERSION}" "g++-${GCC_VERSION}" "gfortran-${GCC_VERSION}" \
       cmake make ninja-build ccache git pkg-config python3 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && test -x "/usr/bin/gcc-${GCC_VERSION}"

COPY erf-dev.cmake /etc/erf/erf-dev.cmake

# CUDAHOSTCXX keeps nvcc's host compiler the same as the C++ compiler; CMake reads it
# only when CUDA is enabled.
ENV CC=/usr/bin/gcc-${GCC_VERSION} \
    CXX=/usr/bin/g++-${GCC_VERSION} \
    FC=/usr/bin/gfortran-${GCC_VERSION} \
    CUDAHOSTCXX=/usr/bin/g++-${GCC_VERSION} \
    CMAKE_PREFIX_PATH=${PREFIX_PATH} \
    PATH=${BIN_PATH}:${PATH} \
    CCACHE_DIR=/tmp/ccache

# NVIDIA's base image prints a banner before every command unless the entrypoint is cleared.
ENTRYPOINT []
CMD ["/bin/bash"]
