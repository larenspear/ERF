# Files

- [Problem setups and Exec cases](problem-setups-and-exec-cases.md) - How ERF defines a problem and where example cases live. Covers the single Problem class in Exec/ERF_Prob.cpp built on ProblemBase, runtime dispatch on erf.prob_name to the header fragments in Source/Prob (initial perturbations and velocities, hydrostatic density, Rayleigh profiles, time-dependent sources, subsidence and geostrophic profiles), custom terrain hooks, prob.* inputs, the Exec/RegTests and Exec/CanonicalTests input decks, and how to add a new problem.
