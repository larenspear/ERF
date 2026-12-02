# Files

- [Architecture overview](overview.md) - How the ERF atmospheric model is organized as a single AMReX AmrCore application. Covers the main() driver, the ERF class's construction, initialization and evolution lifecycle, the physics objects it owns, compile-time feature flags, and how Source/ subdirectories map onto subsystems.
- [State variables, staggering and data layout](state-and-data-layout.md) - The layout of ERF's prognostic data. Covers the conserved cell-centered state (rho, rho*theta, rho*KE, passive scalars, moisture), staggered face velocities and momenta, the hydrostatic base state, old/new time levels, terrain and map-factor metric arrays, and the IndexDefines component and boundary-condition slot contracts.
