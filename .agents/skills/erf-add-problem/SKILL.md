---
name: erf-add-problem
description: Add a new idealized ERF problem or case selected at run time by erf.prob_name, with initial perturbations and velocities, optional time-dependent sources, subsidence or geostrophic forcing, custom terrain, prob.* inputs, an example deck and a regression test. Use when asked to create a new test case, idealized simulation, benchmark setup, initial condition, bubble, vortex or forcing case in ERF, or to modify how an existing prob_name initializes.
---

# Add an ERF problem

ERF builds one executable for every case. `class Problem : public ProblemBase`
(`Exec/ERF_Prob.H`, `Exec/ERF_Prob.cpp`) dispatches on the lower-cased `erf.prob_name` and
textually `#include`s fragments from `Source/Prob/` inside its member functions.

## Checklist

```
- [ ] 1. Pick the name and the base state
- [ ] 2. Write the perturbation fragments
- [ ] 3. Wire the dispatch branches
- [ ] 4. Add forcing or terrain hooks if needed
- [ ] 5. Write the example deck
- [ ] 6. Add a regression test
- [ ] 7. Document prob.* inputs
```

### 1. Name and base state

- Choose a lower-case `erf.prob_name` that isn't already used:
  `grep -n 'my_prob_name_ci ==' Exec/ERF_Prob.cpp`.
- The background state comes from `erf.init_type` (`Uniform`, `ConstantDensity`,
  `Isentropic`, `MoistBaseState`, `Input_Sounding`, ...), not from the problem. The problem
  only adds perturbations, except when it overrides the `erf_init_dens_hse*` hooks.
- `prob.rho_0`, `prob.T_0` and `prob.p_inf` are read by the `Problem` constructor for every case.

### 2. Fragments

Copy the templates:

```bash
cp Source/Prob/ERF_InitCustomPert_UserDefined.H     Source/Prob/ERF_InitCustomPert_MyCase.H
cp Source/Prob/ERF_InitCustomPertVels_UserDefined.H Source/Prob/ERF_InitCustomPertVels_MyCase.H
```

Rules for fragments:
- They're pasted into a member function body, so they can't have their own `#include`s or
  header guards. Anything they need must be included at the top of `Exec/ERF_Prob.cpp`.
- They add to `state_pert` (cell state) or set face velocities, using the arguments already
  in scope (`bx`, `state`, `state_pert`, `r_hse`, `p_hse`, `z_cc`, `z_nd`, `geomdata`, `sc`,
  ...). Read the `UserDefined` versions for the exact names.
- Read `prob.*` inputs with `ParmParse pp("prob"); pp.query("x_c", x_c);` with the
  default on the same line, outside the `ParallelFor`.
- Use `amrex::Real` and `ERF_NumericalConstants.H` constants, and capture only plain values
  in the GPU lambda.
- Moisture components: use `sc.moisture_indices.qv` (and `.qc`, ...) as
  `ERF_InitCustomPert_AcousticEnergy.H` does, checking for `MoistureComponentIndices::absent`.
  Don't hard-code a moisture model unless the case requires it, and then abort if another
  model is selected.

### 3. Dispatch

In `Exec/ERF_Prob.cpp`, add a branch to `Problem::init_custom_pert` and, if you wrote one,
`Problem::init_custom_pert_vels`:

```cpp
} else if (my_prob_name_ci == "my case") {
#include "Prob/ERF_InitCustomPert_MyCase.H"
}
```

### 4. Optional hooks

| Need | Add |
|---|---|
| Large-scale heating or moistening | `Source/Prob/ERF_UpdateRhoThetaSources_MyCase.H`, `ERF_UpdateRhoQtSources_MyCase.H`, branches in `update_rhotheta_sources`/`update_rhoqt_sources` |
| Subsidence | `ERF_UpdateWSubsidence_MyCase.H`, branch in `update_w_subsidence` |
| Height-dependent geostrophic wind | `ERF_UpdateGeostrophicProfile_MyCase.H`, branch in `update_geostrophic_profile` |
| Rayleigh damping reference | `erf_init_rayleigh` (`Prob/ERF_InitRayleighDamping.H`) |
| Analytic terrain | `init_my_custom_terrain` / `init_custom_terrain` in `Source/ERF_ProbCommon.H`, or a terrain file (`erf.terrain_file_name`) |

The hooks only run when the deck turns them on: `erf.add_custom_rhotheta_forcing`,
`erf.add_custom_moisture_forcing`, `erf.add_custom_w_subsidence` (with
`add_do_theta_advection`, `add_do_mom_advection`) and `erf.add_custom_geostrophic_profile`.

### 5. Example deck

Create `Exec/RegTests/MyCase/inputs_my_case` (plus any `input_sounding` and terrain files).
Keep it small enough to run in seconds on a laptop. Set `erf.prob_name = "my case"`.

```bash
build/Exec/erf_exec --validate-input Exec/RegTests/MyCase/inputs_my_case
python3 Exec/Tools/check_erf_inputs.py Exec/RegTests/MyCase/inputs_my_case
cd /tmp/mycase && mpiexec -n 2 ~/path/build/Exec/erf_exec ~/path/Exec/RegTests/MyCase/inputs_my_case
```

### 6. Regression test

Load `erf-add-regression-test`. Copy the deck to `Tests/test_files/MyCase/MyCase.i`, shorten
it to a few steps, generate the gold file and register `add_test_r`.

### 7. Document

Add the case's `prob.*` keys under its section in `Docs/sphinx_doc/ProblemInputs.rst` (the
page indexes, per `Source/Prob` setup, which keys it reads).
