# Files

- [Inputs, SolverChoice and input validation](inputs-and-solver-choice.md) - How ERF reads its ParmParse inputs. Covers main()'s AMReX defaults and aliases, ERF::ReadParameters and the SolverChoice struct with its per-topic sub-structs, the main enum switches (init, terrain, mesh, compressibility, time stepping, moisture, radiation, land surface, wind farm, turbulence), sanity checks, and the validation tools (duplicate-key check, --validate-input preflight, --describe build info, and the Python checker, creator, schema builder and domain advisor in Exec/Tools).
