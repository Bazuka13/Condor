# Future changes register

Plain-text copy of the register, in the given order: A, B, C, D.

---

## A. Literature reading — done

Done.

---

## B. SABRE comparison

See `docs/SABRE_COMPARISON_PLAN.md`. Not run; awaiting approval.

---

## C. Circuits and hardware

C. Circuits and hardware. Choose 20 to 30 new circuits in advance (QAOA, QFT and
random, 7 to 8 qubits), with fixed seeds written down before any run. Run four to five
hardware jobs, each with the same protocol as days 1 to 3. Record the two-qubit
calibration at submission and at execution for every job. Use a second device if one is
available. Quota is not the constraint; time is.

---

## D. Algorithm changes C1–C6

**C1.** Noise-aware admissible heuristic h = (max distance − 1)·(1 + β·ε_min), in `problem.py`.

**C2.** Fidelity SWAP cost −3·log(1−ε), with a gate term.

**C3.** Readout term (weight ω from Murali et al., ASPLOS 2019, Eq. 12: [R7] in [REFERENCES.md](REFERENCES.md)).

**C4.** Beam search fallback, width 8, replacing greedy above 16 qubits.

**C5.** Idle decoherence term.

**C6.** Hardware programme of 20–30 new pre-registered circuits, four to five runs, calibration
checked at submission and execution.

Each has a test and a success criterion.

Freeze (4 January 2027) locks v0.1-results; changes go to v0.2.

---

## Update, 26 December 2026: what the freeze locks

The line above is out of date and is kept as the original plan. **The freeze of 4 January 2027 locks `v0.2-results`,
not `v0.1-results`.** The new fallback changed the results, so there is no v0.1 results freeze. `v0.1-baseline` stays as
the tag of the starting point. The prepared freeze is [FREEZE_v0.2.md](FREEZE_v0.2.md); the owner sets the tag.
Changes after it go to v0.3.

| Item | Status |
|---|---|
| B. SABRE comparison | Run: `results/sabre_matrix/`, and with t\|ket⟩ in `docs/EXPANDED_SAMPLE.md` |
| C and C6. New circuits and hardware | Pre-registered and dry-run (`docs/HARDWARE_PREREG_V3.md`); not sent |
| C1. Noise-aware admissible heuristic | Done and tested; not the default (`docs/C1_RESULT.md`) |
| C4. Better fallback | Done differently: finish the 100 most advanced states (`docs/FALLBACK_EXPERIMENT.md`) |
| C2, C3, C5. Fidelity cost, readout, idle decoherence | Not done; future work |
