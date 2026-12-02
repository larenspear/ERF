---
name: erf-add-input
description: Add, rename, deprecate or remove an ERF ParmParse input (erf.*, amr.*, prob.*, or a model prefix such as slm. or super_droplets_moisture.), including per-level inputs, enum-valued inputs, validation, documentation and the Python input checker. Use when asked to add a new input or option or parameter or flag to ERF, expose a constant as an input, change a default, rename or retire an input key, or make an input per-level.
---

# Add or change an ERF input

Inputs are AMReX ParmParse keys. Most `erf.*` keys are read into `SolverChoice`
(`Source/DataStructs/ERF_DataStruct.H`) or one of its sub-structs, and the rest in
`ERF::ReadParameters` (`Source/ERF.cpp`) or a model's constructor.

## Checklist

```
- [ ] 1. Choose the owner and the prefix
- [ ] 2. Read the key with a default
- [ ] 3. Validate it and its combinations
- [ ] 4. Use it (pass through SolverChoice or the model, GPU-safe)
- [ ] 5. Document it
- [ ] 6. Update the Python input checker if retiring or renaming
- [ ] 7. Test it
```

### 1. Owner

| The input controls | Read it in |
|---|---|
| A solver-wide algorithm switch | `SolverChoice::init_params` (`ERF_DataStruct.H`) |
| Advection, diffusion, turbulence, damping, sponges, EB, radiation | The sub-struct `init_params` in `Source/DataStructs/` (`ERF_AdvStruct.H`, `ERF_DiffStruct.H`, `ERF_TurbStruct.H`, `ERF_DampingStruct.H`, `ERF_SpongeStruct.H`, `ERF_EBStruct.H`, `ERF_RadStruct.H`) |
| Time stepping, output, restart, AMR driver controls | `ERF::ReadParameters` (`Source/ERF.cpp`) |
| A single physics model (microphysics, LSM, wind farm, coupler) | That model's constructor or `Define` |
| Only one idealized problem | A `prob.*` key in that problem's `Source/Prob/` fragment |

Use the `erf.` prefix (`pp_prefix`) for model inputs. `prob.*` keys are problem-local and
silently ignored by other problems.

### 2. Read

```cpp
// in init_params (pp is ParmParse(pp_prefix))
pp.queryAdd("my_new_option", my_new_option);           // default set in the member initializer
pp.query_enum_case_insensitive("my_mode", my_mode);     // AMREX_ENUM-backed choice
query_one_or_per_level(pp, "my_coef", my_coef, lev, max_level);   // one value or one per level
```

- Declare the member with its default in the struct (`amrex::Real my_coef = amrex::Real(0.1);`).
- For enums, declare them with `AMREX_ENUM(Name, ValueA, ValueB)` next to the others.
- Per-level helpers are in `Source/DataStructs/ERF_TurbStruct.H` (`query_one_or_per_level`,
  `query_one_or_per_level_enum_case_insensitive`); `read_int_string` reads per-level ints.
- `ReadParameters` snapshots `user_specified_inputs` before any `queryAdd`. If you need to
  know whether the user set a key, use `pp.contains` before `queryAdd` or that snapshot.

### 3. Validate

- Reject impossible values and conflicting combinations with `amrex::Abort` (or
  `amrex::Error`). The message must name the keys and the allowed values.
- Put checks in `init_params` if they need only inputs, in `SolverChoice::check_params` if
  they need geometry or boundary types, or in `ERF::ParameterSanityChecks`.
- A feature that needs a build flag must abort at startup when selected without it, naming
  the flag (`ERF_ENABLE_...` / `USE_...`).

### 4. Use

Pass the value through `SolverChoice` (or the model) to kernels. Inside
`amrex::ParallelFor` lambdas, copy it to a local `const` first. Never capture
`solverChoice` by reference or `this`.

### 5. Document

Add a row to the right table in `Docs/sphinx_doc/Inputs.rst` (key in `**bold**`, meaning,
values, default) or the topic page. The input checker's misspelled-key check builds its
list of known keys from the bold keys in `Inputs.rst` and the literal keys read in
`Source/`, so an undocumented key still passes as long as it's read literally.

### 6. Rename or retire

- Keep the old key working with a warning for one release where practical. Otherwise make
  it abort with a message that names the replacement (see `use_terrain`, `moisture_type`,
  `anelastic` in `SolverChoice::init_params`).
- Add the old key to `RETIRED_KEYS` or `DEPRECATED_KEYS` in
  `Exec/Tools/erf_input_checker/checks/keys.py`. Add a retired value to `RETIRED_VALUES`.
- Add a self-test case in `Exec/Tools/erf_input_checker/selftest.py`, then run
  `python3 Exec/Tools/check_erf_inputs.py --self-test`.
- Search decks for the old key and update them: `grep -rn 'old_key' Exec Tests/test_files`.

### 7. Test

- A unit test in `Tests/Unit/` for parsing and validation logic when it's nontrivial.
- If the input changes results, add or update a regression test (`erf-add-regression-test`,
  `erf-update-gold`).
- Check a deck: `erf_exec --validate-input deck` and `python3 Exec/Tools/check_erf_inputs.py deck`.
