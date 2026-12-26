# Decision Log

Append-only. Every entry records what changed and why, per `PROJECT_BRIEF.md` ground rule 8.

---

## 2026-12-17 — Week 1 session 1 (environment, baseline, bug survey)

**D-1. Pinned the environment by freezing the existing `.venv` rather than resolving fresh.**
PyPI throughput this session was roughly 6 KB/s; `uv pip install -r requirements.txt` timed
out after 100 s and a retry with a 300 s timeout had not finished resolving after several
minutes. Freezing the existing `.venv` instead produced `requirements.lock.txt`
(76 packages, qiskit 2.6.1 / Python 3.12.7). This has a benefit beyond expedience: that
env is the one that produced the pilot `results.csv`, so the lock describes the
environment the existing numbers came from rather than whatever resolves today. The
existing `.venv` was verified byte-for-byte identical to the lock before the tests were
run in it. Recorded as open issue E-1 in `KNOWN_ISSUES.md`: the lock is not yet
demonstrated to install from clean, and the Week 1 `reproduce.sh` clean-clone checkpoint
is what will establish it.

**D-2. Created `.venv-pinned` as a second environment instead of replacing `.venv`.**
Replacing `.venv` would have destroyed the environment the pilot results came from before
a clean install was proven to work. `.venv-pinned` was then built from the lock, verified
byte-for-byte identical to it, and the test suite run there: 11 passed in 17.99s, matching
the 11 passed in 17.42s from `.venv`. `.venv-pinned` is now the environment of record;
`.venv` is kept until the clean-clone test at the `reproduce.sh` checkpoint, then it can
go. The clean install resolved against a warm pip HTTP cache rather than a cold network,
which is recorded as the caveat on E-1.

**D-3. Tagged `v0.1-baseline` at `e74f5a1`, excluding two uncommitted whitespace changes.**
`candor/qiskit_bench.py` and `tests/test_qiskit.py` each carried one added trailing blank
line. The baseline is meant to mark the original repository state, so the tag points at
the commit rather than a new commit of the working tree. Noted in `KNOWN_ISSUES.md`
section 7; the two newlines are still uncommitted.

**D-4. Recorded verified defects, not just test failures, in `KNOWN_ISSUES.md`.**
The test suite passes 11/11, so a literal "list of failures" would have been empty and
would have read as a clean bill of health. The eleven green tests detect none of the
defects in `PROJECT_BRIEF.md` section 5. Six defects were reproduced directly with read-only
probe scripts run outside the repository (K-1 through K-6) and eight more were located in
the baseline source (K-7 through K-14). No project code was changed.

**D-5. Did not fix anything.** Per the Week 1 instruction and ground rule 6, the bug list
was recorded and the baseline tagged before any code change. Fixes for issues 1, 3, 11 and
the stochastic rename (issue 6) are the next step and are not started.

**Open from this session:**
- The root `.gitignore` has `.venv/` and `venv/` but not `.venv-pinned/`. No commit risk
  today: `uv venv` wrote a self-ignoring `.venv-pinned/.gitignore` containing `*`. Still
  worth adding the pattern to the root file so the protection does not depend on a
  tool-generated file inside the env.
- `requirements.txt` (unpinned) and `requirements.lock.txt` (pinned) both exist with
  nothing stating which `reproduce.sh` uses.

---

## 2026-12-17 — Week 1 session 2 (bug fixes K-1, K-2, K-3, K-6; device decision)

**D-6. One device and one region setting: `heavy_hex(3, 3)` (68 qubits), `region=False`.**
This resolves K-4 and K-11 together, and the region half was the substantive decision.

*Device.* `load_backend("synthetic")` has always returned `heavy_hex(3, 3)`, which is 68
qubits. The "24 qubits" in `hardware.py` and the README was simply wrong and was never a
property of the code. Nothing about the device changed; the documentation was corrected
to match it, and `SYNTHETIC_DEVICE_QUBITS = 68` now pins it so the two cannot drift apart
again. 68 qubits also accommodates the Week 3 scaling sweep (15–30 qubit circuits)
without changing devices mid-study, which would break comparability across weeks.

*Region.* Changed the `route()` default from `region=True` to `region=False`, so every
circuit is routed on the full 68-qubit device. Two reasons, in order of weight:

1. With `region=True` the extracted sub-region is sized from the circuit
   (`num_qubits + region_slack`). Measured across the benchmark suite, that produced
   devices of 7, 8, 8, 10, 10, 10 and 12 qubits — *a different device per circuit*. "The
   device" was not one device, and comparing QAOA-6 against QAOA-10 was comparing results
   from two different machines. This alone is disqualifying.
2. `region=False` also turns out to route better. Measured on the suite with a 20,000
   node budget, SWAP counts with `region=True` vs `region=False`: QAOA-8 10 vs **6**,
   QFT-5 8 vs **5**, QFT-6 12 vs **9**, Random-8 7 vs **5**, QAOA-6 5 vs 5, GHZ-8 0 vs 0.
   Only QAOA-10 was worse (13 vs 15), and both of those are budget-exhausted fallbacks.
   Runtimes were comparable. So the pilot's `region=True` setting was understating CANDOR
   on four of seven circuits.

Region extraction is a noise-aware pre-selection step, not routing. Removing it keeps the
research question about routing, which is what the study claims to measure. The fairness
argument is unaffected either way, since `route()` already passed the same `sub` graph to
both CANDOR and the Qiskit path; the inconsistency was between entry points, not between
methods. `compare_with_qiskit` no longer passes `region` explicitly, so both entry points
now inherit the one default.

**D-7. Noise provenance is recorded on the object, not left to a warning.**
`from_backend` substituted synthetic noise for placeholder calibration data and announced
it only through `warnings.warn`, which pytest and plain scripts discard by default.
`Hardware.synthetic_noise` now records it, `best_region` propagates it to sub-regions, and
the substitution is logged through the `candor.hardware` logger as well as warned. Measured:
`fake_kyoto` has placeholder rates on **all 144 couplers** and is substituted;
`fake_brisbane` carries measured errors and is not. The README now states this per backend
and says plainly that Kyoto results are simulation on a real topology. Generator
topologies (`heavy_hex`, `grid`, `line`) default to `synthetic_noise=True`, which they are.

**D-8. Removed the "99%+ optimality" claim from `astar.py`.**
Ground rule 1 forbids stating a number that is not in a results file, and no measurement
in this repository supports that figure. The docstring now says what the code actually
guarantees — optimality over the restricted frontier-touching action set only — and points
at fix item 17 for the measurement. The code was already correct: `astar.py` leaves
`RouteResult.optimal` False whenever `restrict_swaps` is on, which is the default.

**D-9. Marked the README's pilot results table as superseded rather than deleting it.**
Ground rule 7 says to ask before deleting results. The table is kept with a header stating
that it predates the fairness fixes, lists what was wrong with it (mismatched layouts, two
depth definitions, per-circuit devices, unmarked fallbacks), and says not to cite it.

**D-10. Renamed the randomized baseline rather than calling Qiskit's pass (K-8).**
Fix item 6 offered two options: call `transpile(..., routing_method="stochastic")`, or
rename the custom router. The first option is **not available**. Measured on the pinned
environment (qiskit 2.6.1):

```
stochastic   TranspilerError: 'Invalid plugin name stochastic for stage routing'
sabre        OK
lookahead    OK
basic        OK
```

Qiskit 2.x removed the StochasticSwap routing plugin, so no comparison against the real
pass is possible at all. Renaming was the only option, not a preference.

- `stochastic_route` -> `randomized_route`; method name `CANDOR-Randomized`.
- Registry key `Qiskit-Stochastic` -> `CANDOR-Randomized`, algo tag `qiskit_stochastic`
  -> `randomized`, so it no longer dispatches through the Qiskit code path and cannot be
  mistaken for one by the `algo.startswith("qiskit_")` test.
- `qiskit_route(routing_method="stochastic")` now raises `ValueError` naming the
  replacement, instead of silently serving a CANDOR router under a Qiskit label.
- `compare_with_qiskit` returns `candor_randomized` in place of `qiskit_stochastic`.
- README section retitled, with a correction note: the old text claimed "a faithful
  implementation of Qiskit's StochasticSwap" and reported CANDOR's margin "vs
  StochasticSwap", which was CANDOR compared against CANDOR. Figures retained for
  provenance, marked not to be cited (ground rule 7).
- `app.py` and `run_benchmarks.py` updated so the renamed method stays reachable.

A test asserts that `transpile` still rejects `"stochastic"`, so if a future Qiskit
restores the pass the suite will say so rather than leaving the decision stale.

**D-11. Fix item 12 resolved by measurement: the existing `p = 4e/3` is correct. No change.**
Fix item 12 asked whether Qiskit's `depolarizing_error` parameter matches the
average-gate-error convention `quantum_eval.py` assumes, and whether the factor should be
5/3 rather than 4/3. Resolved numerically by constructing the channel and computing its
average gate fidelity from the Choi matrix, rather than reasoning about it.

Qiskit's `depolarizing_error(p, 2)` builds `E(rho) = (1-p) rho + p I/d` with `d = 4`.
Measured average gate infidelity against the identity:

```
       p   avg gate err 1-F    (1-F)/p
 0.00100       0.0007500000   0.750000
 0.01000       0.0075000000   0.750000
 0.10000       0.0750000000   0.750000
 0.50000       0.3750000000   0.750000
 0.93750       0.7031250000   0.750000
```

The ratio is exactly 3/4 at every p, so `e = 3p/4` and `p = 4e/3`. Round-tripping a
target error through the project's formula:

```
  target e     p=4e/3   measured 1-F  rel.err %
    0.0010   0.001333   0.0010000000    +0.0000
    0.0100   0.013333   0.0100000000    +0.0000
    0.0228   0.030400   0.0228000000    -0.0000
    0.0500   0.066667   0.0500000000    +0.0000
```

Exact at every tested rate. The 5/3 alternative overshoots by exactly 25%
(`e=0.0228` -> measured 0.0285). So **the code was already right and nothing was
changed**; only the comment was corrected, which had asserted the relation without
having been checked.

Where a 25% gap could still come from: with `p = 4e/3` the *process* infidelity is
`5e/4`, not `e`. Mixing the average-gate and process conventions is exactly the 4/3-vs-5/3
confusion the fix item describes, and `test_process_infidelity_is_the_other_convention`
now documents it.

Caveat recorded in the source and in KNOWN_ISSUES as a new item: this treats
`hw.err(u, v)` as an **average gate error**, which is what IBM reports for two-qubit
gates, while the ESP metric elsewhere treats the same number as a per-gate **failure
probability**. Those are two different conventions applied to one number. It does not
affect fix item 12, and is logged separately as K-15.

The clamp `min(..., 15/16)` never binds: hardware errors are capped at 0.5, so
`p <= 0.667 < 0.9375`.

**D-12. Verified that pytest's assertions survive `python -O` before relying on them.**
The suite is now run under `-O` as evidence that verification no longer depends on
asserts. That evidence is only meaningful if the *tests'* own asserts still fire under
`-O`. Checked directly: a deliberately failing `assert 1 == 2` test fails under both
`python -m pytest` and `python -O -m pytest`, because pytest rewrites assertions at the
AST level before compilation. The subprocess script inside
`test_legality_check_still_enforced_under_python_O` gets no such rewriting, so its
"am I really under -O?" guard was changed from an `assert` to an explicit raise.

---

## Week 1 close-out and Week 2 start (17 December 2026)

**D-13. `week1-fixes` was fast-forwarded into `master`, not merged with a merge commit.**
`master` had not moved since `v0.1-baseline` (`e74f5a1`), so the branch was a strict
descendant and `git merge --ff-only` produced a linear history with no merge commit.
Verified afterwards: `v0.1-baseline` still dereferences to `e74f5a1` both locally and on
origin, it remains an ancestor of `master`, and `git log --merges e74f5a1..HEAD` is empty.
A merge commit would also have been correct but would have added a branch point to a
history that has only ever had one author.

**D-14. `reproduce.sh` regenerates into `results/`, and never touches the tracked `results.csv`.**
`results/` is gitignored, so regeneration destroys no file of record (PROJECT_BRIEF.md ground
rule 7). The tracked `results.csv` at the repository root is the superseded pilot; the
README already marks it do-not-cite, and it is kept rather than deleted. The script
prints this distinction at the end of every run so nobody mistakes one for the other.

The script also writes `results/run-manifest.txt`: commit, dirty flag, interpreter,
Qiskit and Aer versions, every benchmark flag, and the row count. Ground rule 1 requires
each number to trace to a results file; the manifest is what makes a CSV traceable back
to the code and settings that produced it.

Stages are individually runnable (`./reproduce.sh tests`) because the full run takes
minutes and the environment stage dominates on a cold cache.

**D-15. `reproduce.sh` runs the suite twice: normally and under `python -O`.**
K-1 was that `-O` strips asserts and silently disabled every verification check. A
regression would be invisible to a normal test run, so the `-O` run is part of
reproduction rather than a thing to remember to do. Costs about 19 seconds.

**D-16. `requirements.txt` now pins exact versions matching the lock file (E-2).**
It previously carried loose specifiers, `qiskit>=1.0` among them. That is not merely
untidy: Qiskit 1.x still ships the StochasticSwap routing pass, whose absence
`tests/test_baseline_naming.py` now asserts, so a reader following the old
`requirements.txt` could install an environment where the K-8 decision does not hold.

`requirements.txt` keeps only the nine packages CANDOR imports itself and documents why
each is there; `requirements.lock.txt` remains the full 76-package closure and is what
`reproduce.sh` installs. `tests/test_requirements.py` fails if the two ever disagree
again, if any requirement loses its exact pin, or if the live environment drifts from
either file.

**D-17. The headline Qiskit comparison is SABRE at optimization level 0 with CANDOR's layout.**
Resolves PROJECT_BRIEF.md fix item 7 / K-9. `route()` now hands Qiskit the same
`greedy_placement` result CANDOR is given, and runs the transpiler at
`optimization_level=0`.

Level 0 was chosen over level 1 because levels 1 and above re-run layout selection and
can override the requested `initial_layout`, which would defeat the point. The cost is
that level 0 also disables Qiskit's optimization passes, so the change is not purely
about layout. That conflation is why level 1 is kept as a **separately labelled column**,
`Qiskit-Sabre-L1`, rather than dropped: the two columns together show what the fairness
change did.

What it did is large, and it does not flatter the fair protocol's own framing. Measured
on the 68-qubit heavy-hex at `region=False`, SWAPs inserted by SABRE, level 1 with a free
layout versus level 0 with CANDOR's layout:

| Circuit | L1, free layout | L0, matched layout |
|---|---|---|
| qaoa_6 | 5 | 9 |
| qaoa_8 | 8 | 11 |
| qaoa_10 | 11 | 20 |
| qft_5 | 5 | 8 |
| qft_6 | 9 | 13 |
| ghz_8 | 3 | 0 |
| rand_8 | 3 | 6 |

SABRE does worse under the fair protocol on six of seven circuits. Any CANDOR advantage
measured against the level-0 column is therefore partly an artefact of handing SABRE a
layout it did not choose and denying it its optimization passes. **The report must quote
both columns.** Quoting only the level-0 column would overstate CANDOR exactly as the
pilot's mismatched layouts did, in the opposite direction.

**D-18. Qiskit results are verified against the transpiled circuit, not the op schedule.**
Resolves K-7. `check_routing` and `check_unitary` cannot be applied to Qiskit results:
those ops carry `gate_index = -1`, so there is no DAG entry to look up. Two new checks in
`verify.py` work on the materialized circuit instead:

- `check_physical_circuit` walks the transpiled circuit and raises if any two-qubit
  operation, SWAPs included, spans a pair the device does not couple.
- `check_unitary_transpiled` compares operators with the routing permutation undone.

The operator comparison needed two things to be correct, and the first attempt got the
second wrong:

1. The transpiled circuit spans all 68 device qubits, so its full operator is 2^68. The
   comparison is restricted to the physical qubits the routed circuit actually touches.
   Under the fair protocol that support equals the logical qubit count, so the check runs
   at the same 10-qubit ceiling as the A* path and is not skipped more often on one side.
2. The permutation must cover **ancillas**. The first implementation built it from the
   logical qubits only and reported LookaheadSwap's output as *not equivalent* on
   `qaoa_6`. The cause was the check, not Qiskit: Lookahead had swapped idle qubits 0 and
   30, far from the circuit, so a permutation covering only the six logical qubits was
   not a bijection. It is now read from `TranspileLayout` with `filter_ancillas=False`,
   and the support set is closed under it.

The permutation is realized with explicit SWAP gates rather than `PermutationGate` so its
convention is unambiguous, and `test_permutation_circuit_moves_content_where_it_claims`
pins that convention by moving a marked basis state.

A check that cannot fail proves nothing, so every circuit is also tested in a corrupted
form: an added X gate on a used physical qubit leaves legality intact and must be caught
by the operator comparison alone.

**D-19. `CANDOR-Randomized` is verified too.**
It returned early alongside the Qiskit methods, so it was equally unverified. It emits
CANDOR-style ops with real gate indices, so the existing `check_routing` and
`check_unitary` apply to it directly.

**D-20. LookaheadSwap is labelled `Qiskit-Lookahead-L1` and run at level 1, not dropped.**
Measured: 0.36s at level 1 with a free layout, versus >90s abandoned (>20 min in the full
run) at level 0 with CANDOR's layout, on qaoa_8. See KNOWN_ISSUES K-21.

Three options were available. **Deleting** the baseline would hide a real measurement and
lose a working level-1 comparison. **Leaving it unlabelled** at level 1 would place a
non-fair-protocol row inside the fair-protocol table, which is precisely the defect K-18
records. **Labelling it** keeps the result and states its protocol in its name. Chosen.

This makes the SABRE-only comparison forced rather than chosen: StochasticSwap does not
exist in Qiskit 2.x (K-8) and LookaheadSwap cannot run the fair protocol, so SabreSwap is
the only Qiskit router that can. The README says so in those terms.

**D-21. Long runs are launched with `python -u` and watched by progress, not liveness.**
Diagnosing D-20 took several times longer than the fix, because buffered stdout made a
wedged run and a healthy run produce identical evidence, and because the watch checked
only whether the process was alive. A process holding 1.0 cores of CPU while emitting
nothing looks healthy by that measure and was in fact stuck.

Monitors now track rows emitted and report a stall with the name of the last completed
row. That is what localized K-21 after per-component timings had exonerated every
individual function. Recorded as K-22.

**D-22. Withdrawn numbers are kept in one provenance section, not deleted.**
The pilot percentages could have been deleted outright. They are kept instead, in a single
`Provenance: superseded pilot results (do not cite)` section, each paired with the reason
it fails.

The reason is that these numbers have already left the repository: they appeared in earlier
README versions and in CV bullets. Deleting them makes the repository self-consistent but
leaves anyone holding an old copy with no way to discover that a figure was withdrawn, or
why. A reader who remembers "−23.5% depth" and greps for it should find the refutation, not
silence. Silence reads as an oversight; a withdrawal table reads as a correction.

The cost is a README that documents its own errors at some length. That is the right
trade for a project whose stated purpose is an honest study, and the section is marked and
placed after the current results so it cannot be mistaken for them. Recorded as K-26.

**D-23. `results/results.csv` and its manifest are committed; the figures are not.**
Ground rule 1 requires every number to trace to a results file. Until now that file was
gitignored, so the README's numbers could be checked only by regenerating them — about
four minutes, and only if the environment built correctly. The CSV and `run-manifest.txt`
are now tracked via a `.gitignore` negation; `results/*.png` stays ignored.

The CSV is 10 KB of plain text and changes only on a deliberate regeneration, so it belongs
in version control on the same reasoning as a lock file: it pins what was measured. The
figures are derived from it and are rebuilt by `reproduce.sh`, so committing them would add
500 KB of binary churn for nothing.

The root `results.csv` is left in place, superseded, and is **not** deleted — ground rule 7
requires asking first, and it is the only surviving record of the pilot protocol. The README
now states plainly that two files share the name and which one is current.

One consequence to keep in mind: a committed CSV invites `git diff` as a reproduction check,
and `K-24` means BFS rows will not always match. The README says so where it recommends the
check, rather than implying a clean diff is guaranteed.

**D-24. The manifest records which files were uncommitted, not just that some were.**
`git_dirty : yes` conflates "uncommitted changes to the router" with "uncommitted changes to
the README". The first invalidates a run and the second does not. `reproduce.sh` now writes
`git_dirty_files` alongside it. Recorded as K-28.

## D-25. Depth is recorded three ways, and the first stays equal to Qiskit's `depth()`

**What changed.** `results.csv` gains `depth_2q` and `depth_2q_cx` alongside `depth`.

**Why.** Two-qubit gates dominate error on superconducting hardware, and a single total-depth
figure hides that. Keeping `depth` numerically identical to Qiskit's `depth()` — verified on
16 circuit/method pairs — means the historical column stays continuous rather than being
redefined under the same name, so older rows remain comparable.

**Why `depth_2q_cx` as well.** A SWAP occupies one layer in both Qiskit's measure and
`depth_2q`, but the hardware executes three CNOTs. Reporting only the one-layer version
understates SWAP-heavy routings by roughly two layers per SWAP on the critical path. Both
are recorded and no claim mixes them.

## D-26. Timing and memory are measured in two separate passes, not one

**What changed.** `--profile both` (default) runs the benchmark suite twice: an untraced pass
for `runtime_s` and a traced pass contributing only `mem_kb`.

**Why.** `tracemalloc` inflated search-heavy rows by 4–8x, measured. One pass cannot report
an honest runtime and an honest peak memory at the same time, and the alternative — dropping
memory figures entirely — loses a number that distinguishes the methods usefully.

**Cost accepted.** About two extra minutes per full run. `CANDOR_PROFILE=timing` skips it.
The memory pass deliberately skips Aer simulation, which would roughly double its cost for
numbers the first pass already has.

## D-27. No search is bounded by wall-clock time; `time_limit` is kept but inert

**What changed.** A* joins BFS in being bounded by `max_nodes` only. `route(time_limit=...)`,
`--time-limit` and `CANDOR_TIME_LIMIT` are accepted but have no effect.

**Why kept rather than removed.** Removing the parameter breaks existing callers for no gain.
Instead it is documented as inert, the runner prints a notice when a value is passed, and the
manifest records `time_limit_s : inert`. An inert flag that looks live is a trap, so it is
labelled in all three places a reader would look.

**Why it mattered despite never firing.** The clock never decided a committed row. But the
two-pass split (D-26) made the traced pass 4–8x slower than the untraced one, so a clock
bound could have fired in one pass and not the other and produced two different circuits for
the same CSV row.

## D-28. Week 3 analysis rules, fixed BEFORE any Week 3 result was produced

Committed on 18 December 2026, before running any Week 3 experiment, so the rules cannot
have been chosen to fit the results. The commit that adds this entry contains the harness
and tests only, no results.

**Calibration samples.** Two SYNTHETIC calibration samples on the one 68-qubit heavy-hex
topology: noise seed 0 (identical to `load_backend("synthetic")`, pinned by a test) and
noise seed 1. Neither is real calibration data.

**Fair protocol, unchanged from Week 2.** CANDOR and `Qiskit-Sabre` (SabreSwap, level 0)
get the same greedy initial placement; `region=False`; `beta=10`; `max_nodes=20000`; no
clock bound; depth by the shared ASAP scheme; runs untraced. `Qiskit-Sabre-L1` appears only
as a separately labelled column.

**Benchmark set.** QAOA-8 (graph seed 2), QAOA-10 (seed 3), QFT-5, QFT-6, and 30 random
circuits from `random_cx(width, depth=6, seed)` with seeds 1000-1029 and widths cycling
6,7,8,9,10. Seed 1001 turned out to draw only single-qubit gates. **It is kept, not
replaced**: replacing a seed after seeing its circuit is selection. It is flagged trivial
and excluded only from analyses where its gain is undefined (0 SWAPs vs 0 SWAPs).

**"Exact search" (6-12 qubits)** means A\* with `w = 1` and the frontier-restricted action
set. A completed run is optimal **only** with respect to that action set, for the fixed
initial placement and the relaxed commutation DAG. A run that hit the node budget is a
greedy fallback and is never counted as exact.

**"Bounded variant" (15-30 qubits).** No beam search exists in the codebase and routing code
is frozen this week, so the bounded variant is the only existing configuration that trades
optimality for reach: **weighted A\*, `w = 2.0`, same 20,000-node budget, same action set**.

It is declared **working** only if ALL of the following hold over its 15-30 qubit
instances, both calibration samples pooled:

1. It completes without greedy fallback on **at least 80%** of instances.
2. Every routed circuit passes the legality check.
3. On completed instances, its **median SWAP ratio against SABRE is at most 1.0**.

If any criterion fails, it is reported as not working, with the measured values, and the
recommendation is to drop it at the 2 January decision point and list it as future work.

**Structure analysis.**
- *Structure metric:* commuting fraction = 1 - (2Q-2Q pairs ordered in the commutation DAG)
  / (2Q-2Q pairs ordered in program order), using the router's own `DependencyDAG`.
- *Primary gain:* relative SWAP reduction against SABRE,
  `(SABRE swaps - A*-noise+comm swaps) / SABRE swaps`, defined only when SABRE swaps > 0.
- *Mechanism-isolating gain:* `A*-hop swaps - A*-hop+comm swaps`, the SWAPs saved by
  commutation alone with noise held off.
- *Exclusions:* any row where an A\* cell is a greedy fallback (not an A\* result); any row
  where the gain is undefined. Both counts are reported.
- *Statistic:* Spearman rank correlation, 95% percentile bootstrap CI with 2,000 resamples
  and a fixed seed, **resampling whole circuits** (both calibration rows together), since
  two calibrations of one circuit are not independent observations.
- *Circuits:* a dedicated set of 8-qubit, 16-gate `tunable_commuting` circuits sweeping
  `p_commute` from 0 to 1, because across natural families commuting fraction is
  confounded with family (QAOA high, everything else low). The benchmark-set correlation
  is reported alongside it, labelled as confounded.
- A CI that includes zero is reported as "no detectable relationship", not as weak support.

**Timings.** Every run is untraced. Timings are reported only as min-max ranges from the
new Week 3 files; no runtime from any earlier file is quoted.

## D-29. The bounded variant is dropped (18 December 2026)

**What changed.** Weighted A\* (`w = 2`) is no longer a candidate method for 15-30 qubits.

**Why.** It failed two of the three criteria fixed in D-28 before the run: it completed 0 of 48
instances (C1 requires at least 80%) and so has no completed SWAP ratio (C3). It passed legality
(C2). Source: `results/week3/scaling_summary.csv`, `criterion:*` rows.

**Why now rather than on 2 January.** The plan sets 2 January as the decision point. Routing code
is frozen in Week 3 and no new algorithm is allowed in January (PROJECT_BRIEF.md section 10), so no
change that could rescue the variant is in scope before then. Waiting would not change the data.

**Future work.** A bounded search that finishes at 15-30 qubits: beam search, or a node budget
that scales with circuit size.

**Kept.** The 16-30 qubit greedy-completion rows stay in the data as evidence about structure.
They are labelled as greedy completions and never reported as A\* results.

## D-30. One structure check that was not pre-registered, reported separately

**What.** In addition to the D-28 analysis, the structure correlation was recomputed with fallback
rows kept, and the fallback rate was tabulated by commuting-fraction bin.

**Why.** D-28 excludes fallback rows. If fallbacks clustered at one end of the commuting range, that
exclusion alone could produce a correlation. The check is how to tell.

**How it is kept honest.** It was added after seeing the D-28 result, so it is labelled
"SENSITIVITY, NOT PRE-REGISTERED" in `results/week3/structure_summary.csv` and in the findings,
and it does not replace the pre-registered figure. It agreed in direction (primary ρ = +0.548,
CI [+0.461, +0.624]); had it disagreed, that would have been reported as a limitation of the
pre-registered result.

## D-31. Model ESP beside a hardware job is always labelled a prediction

**Rule.** Wherever ESP computed from a device's reported calibration appears next to a hardware
job (the log, the report, the poster, a figure, a caption), it is labelled **predicted** or
**model**, and it is never placed where a measured value belongs. The hardware result is
whatever the hardware returns. If the two disagree, the measured value stands and the gap is
reported as a finding, not corrected away.

**Why.** For the first test job the model predicted 0.9444 for CANDOR and 0.9314 for SABRE.
Those figures look like results and are exactly the kind of number that drifts into a summary
sentence. The model ignores crosstalk, readout error, coherent errors and drift, so it cannot
stand in for a measurement. This extends PROJECT_BRIEF.md rule 3 (simulation is labelled as simulation)
to the one case where simulation and hardware sit in the same table.

**Kept as is.** The `esp_model` field name in `results/hardware/jobs.jsonl` is unchanged, so the
test job and the real runs share one record format; `docs/HARDWARE_LOG.md` defines it. The
script's printed label now reads `predicted_ESP(model)` and adds a line saying it is not a
hardware result.

## D-32. Hardware fidelity intervals: centred on the observation, width from the bootstrap

**What.** Hellinger-fidelity intervals for hardware counts are `observed +/- 1.96 x SE`, with the
standard error estimated from 2,000 multinomial resamples of the counts.

**Why not the percentile bootstrap.** Tried first on job `dcimrksf4m3s73cdnik0`, it gave CANDOR
[0.9267, 0.9541] around an observed 0.9551, so the "interval" excluded its own point estimate.
Resampling an empirical distribution adds sampling noise a second time, and Hellinger fidelity
falls as noise rises, so every resample sits low. The spread of the resamples is still a fair
estimate of shot-noise variability; only their centre is biased.

**Limits, stated wherever the interval appears.** Shot noise only. It does not include drift
across calibration windows or variation across circuits. A perfect-device ceiling, computed by
sampling the ideal distribution with the same shot count, is reported beside every hardware
fidelity, because with 1,000 shots it is about 0.98, not 1.0.

## D-33. Hardware run selection rules, fixed before any candidate was evaluated

Written on 18 December 2026 before `scripts/plan_hardware_runs.py` was run on any circuit.

**Candidates.** Every 6-10 qubit circuit already in the study: the Week 2 suite (`qaoa_6`,
`qaoa_8`, `qaoa_10`, `qft_5`, `qft_6`, `ghz_8`, `rand_8`) and the 30 Week 3 random circuits.
No new circuits.

**Eligible only if all hold, routed on `ibm_fez`'s current calibration:**
1. `A*-noise+comm` completes without greedy fallback (a fallback is not an A\* result).
2. The two routers' native circuits are not identical (otherwise there is nothing to compare).
3. The ideal output is far enough from uniform for Hellinger fidelity to register noise:
   the uniform distribution must score **below 0.90** against the ideal. If a fully
   depolarised device would already score 0.90 or more, the metric has too little headroom
   to separate two routers. Fixed before computing any ideal distribution.

**Choice among eligible circuits, not by expected advantage.**
- `qaoa_6` first, if eligible, for continuity with the test job.
- At most two QAOA circuits in total, so one family cannot dominate.
- Remaining places filled from the other eligible circuits **in their fixed listed order**
  (suite order, then random seeds ascending), never by SWAP difference, predicted ESP or any
  other measure of how well CANDOR is expected to do.
- Target 6 circuits; fewer if fewer are eligible, minimum 4.

**Known bias, stated rather than hidden.** Rule 1 keeps only circuits where A\* finishes, and in
simulation completed A\* never used more SWAPs than SABRE (Week 3 step 1). The hardware set is
therefore the regime most favourable to CANDOR by construction. Results apply to that regime
only.

**On each submission day.** Every circuit is rerouted on that day's calibration (the noise-aware
router is meant to use current calibration). If A\* falls back for a circuit that day, the circuit
is skipped that day and recorded as skipped; it is not replaced.

### D-33 addendum. Rule 2 implementation fixed before the plan was shown (18 Dec 2026)

The first planner run compared the two routed circuits with `QuantumCircuit ==`. That counts
gate emission order and global phase, so three zero-SWAP circuits (`rand_7_s1001`,
`rand_6_s1020`, `rand_7_s1026`) were wrongly marked "different" and `rand_7_s1001` was selected.
The check now compares dependency graphs with global phase cleared
(`_same_physical_circuit`, tested in `tests/test_ibm_job_script.py`). The rule itself is
unchanged. The first run's output was discarded and the planner rerun; only the rerun is
committed. Selection after the fix replaces `rand_7_s1001` with `rand_7_s1006`, the next
eligible circuit in fixed listed order.

## D-34. Day 2 is labelled a repeat, not an independent calibration (19 Dec 2026)

Before day 2 was submitted, `scripts/compare_calibrations.py` compared `ibm_fez`'s backend properties
at the day-1 submission time and on 19 Dec. The calibration timestamp changed, but none of the 352
two-qubit (CZ) error values did; single-qubit, readout and T1/T2 values did change. CANDOR routes on
two-qubit errors only, so it produced identical circuits. Decision (the user's): the report states
that the calibration was refreshed but the reported errors didn't change, so day 2 is a repeat under
similar conditions, not an independent calibration, and makes no claim about day-to-day drift from
it. Day 2, when submitted, is one 12-pub job, identical in protocol to day 1. The same comparison
is run before day 3.

### D-34 addendum (19 Dec 2026): the day-2 label is corrected

The pre-day-3 calibration check found a new `ibm_fez` calibration (17:22:30 IST, 11:52:30 UTC) published
between day 2's submission (11:50:16 UTC) and its execution (12:02:24 UTC), with 338 of 352 two-qubit
errors re-measured. Day 2 was routed on two-qubit data identical to day 1 but executed after the refresh.
The log is corrected (HARDWARE_LOG, "CORRECTION (19 Dec)"). The draft hardware section keeps the user's
agreed headline unchanged and carries a flagged note until the user decides on the wording. For future
runs: compare the calibration at submission and at execution for every job, not only at submission.

## D-35. Structure analysis over every benchmark-set circuit (19 Dec 2026)

`scripts/structure_benchmark_set.py` writes the commuting fraction and simulated SWAP gain for every
benchmark-set circuit and calibration (68 rows, with each row's status), and two correlations: the
pre-registered D-28 row (completed A* only; reproduces `structure_summary.csv` exactly) and an
all-non-trivial row that keeps greedy-fallback rows. The second is NOT pre-registered and was added
because the request asked for every circuit; it is reported beside the first, never instead of it.
Both are observations, not proven effects: commuting fraction is confounded with circuit family.

**D-36. Commit 10eaa03 is documented, not rewritten (19 Dec 2026).** It fails 4 of its own tests
(a draft property-test file was committed early); `15d4025` fixes it. The branch is pushed and
merged, so rewriting history would require a force-push. A note in `docs/KNOWN_ISSUES.md` records
it instead.

**D-37. Day 3 is labelled a new calibration AND a new layout (21 Dec 2026).** Between day-2
execution and day-3 execution, 342 of 352 reported CZ errors changed, including all ten couplers
the day-2 circuits used. Routing responded: eight of twelve routings changed, and the greedy
placement moved the whole job from around qubits 103-108 to around 100-124. Day 3 is therefore the
first day that tests re-routing on fresh two-qubit data, but it changes two things at once, so a
day 2 to day 3 difference cannot be attributed to calibration or layout alone. Unlike day 2 (D-34),
day 3 was routed and executed on identical two-qubit data (0 of 352 changed between submission and
execution). Recorded in `docs/HARDWARE_LOG.md`.

**D-38. rand_7_s1006 on day 3 is reported, not excluded (21 Dec 2026).** Both routings cross
coupler 102-103, whose reported error is 0.12205, about 50x the median of 0.002461 over the 348
re-measured values in `calibration_compare_day2_execution_vs_day3_execution.json`; CANDOR crosses it 7
times and SABRE 8. The hardware favoured SABRE (0.607903 against 0.437859) while the predicted ESP
favoured CANDOR (0.309404 against 0.354596). Excluding the circuit after seeing the result would be
selection on the outcome, so it stays in the table with the coupler named. It is reported as a
worked case for K-15: predicted ESP and measured Hellinger fidelity are different quantities.

**D-39. The prediction check averages the predictor over runs, explicitly (21 Dec 2026).**
`scripts/prediction_check.py` previously refused to run when the predicted ESP differed between
days, by design, so that averaging could never happen silently. Day 3 re-routed (D-37), so the
predictor is no longer constant. The script now averages the predicted ESP difference over the
listed runs exactly as it already averaged the hardware difference, records each run's predicted
value as its own column, and sets `predictor_varies_between_runs`. The statistic, resample count
(2,000), bootstrap seed (20261219) and exact permutation test are unchanged, so the three-run result
is comparable with the two-run one. Three days: rho 0.2571, bootstrap 95% CI [-1.0000, +1.0000],
permutation p = 0.6583. With n = 6 this is inconclusive and is not reported as support for the model.

**D-40. The rand_7_s1006 reversal is recorded as unexplained (21 Dec 2026).** Earlier wording in
`docs/HARDWARE_LOG.md` said the circuit "is dominated by one bad coupler" and that its fidelity "is
set by that coupler rather than by routing quality". That is not supported: CANDOR crosses coupler
102-103 seven times and SABRE eight, places fewer two-qubit gates (59 against 62) and is shallower
(245 against 264), yet scored lower. The coupler is now recorded as a possible contributor and the
cause as unexplained, in that file and in a new case study `docs/CASE_RAND7_S1006.md`. The earlier
sentences are marked as corrected in place rather than deleted.

**D-41. The 18-pair sign test planned in D-33 is not applied (21 Dec 2026).** The 18 circuit-run
pairs are not independent: 12 of them come from two runs of the same routed circuits (D-34), and the
remaining 6 differ from those in calibration and layout at once (D-37). Counts are reported instead
(15 of 18 point estimates favouring CANDOR, 7 intervals excluding zero for CANDOR, 1 for SABRE), with
the dependence stated. Recorded in `docs/REPORT_HARDWARE_DRAFT.md`.

**D-42. The project is renamed from QRoute to CANDOR, and the frozen results are not rewritten
(24 Dec 2026).** Sinha, Azad & Singh named their router **QRoute** (arXiv 2104.01992, AAAI 2022),
with public code at `github.com/AnimeshSinha1309/qroute-router` that is importable as `qroute`. The
collision is total: same problem, same package name. The project is therefore renamed to **CANDOR**,
package `candor`. (*An expansion of the name stood here until 25 December 2026. It was removed on the owner's
instruction, D-73.*)

What changed: the package directory (`git mv`, so history follows the files), every import, the
project name in `README.md`, `PROJECT_BRIEF.md` and all of `docs/`, the environment variables
`QROUTE_*` -> `CANDOR_*` in `reproduce.sh`, and two registry labels — `QRoute-Randomized` ->
`CANDOR-Randomized`, and the `compare_with_qiskit` keys `qroute`/`qroute_randomized` ->
`candor`/`candor_randomized`. The ablation labels (`A*-noise+comm` and the rest) never carried the
project name and are unchanged, and no Qiskit baseline label was touched.

What did **not** change, and why:

- **Every results file written before today.** `results/hardware/`, `results/week3/` and
  `results/sabre_matrix/` are frozen experimental records. They carry the label `QRoute` and refer
  to the same router. Rewriting them to look as though they had been produced under the new name
  would falsify the record. `candor.pipeline.LEGACY_METHOD_NAMES` and `canonical_method_name()`
  exist so that code reading one still matches its rows; every loader that keys on a method label
  now calls it (`scripts/analyse_structure.py`, `analyse_sabre_matrix.py`, `noisy_simulation.py`,
  `summarise_benchmark_set.py`, and through the first of those,
  `scripts/structure_benchmark_set.py`).
- **Column and JSON key names inside those files**: `qroute_swaps`, `qroute_higher`,
  `qroute_fallback`, `predicted_esp_qroute_MODEL`, `unitary_check_qroute`, `qubits_only_qroute`,
  `couplers_only_qroute`. The scripts that write them keep the old spelling, with a comment at each
  site, so a regenerated file would still line up column-for-column with the frozen one.
- **The SABRE-matrix configuration label `(qroute)`**, which is the name of the frozen file
  `results/sabre_matrix/config_qroute.csv`.
- **The repository URL.** `github.com/Bazuka13/qroute` stays as written; renaming the GitHub
  repository is a manual step for the owner, and the citations are marked "(repository rename
  pending)".

**The rename changed no result.** `results/results.csv` was regenerated and compared against the
pre-rename version with `scripts/check_rename_diff.py`: 70 rows, identical order, **0 differing
cells across all 14 result columns** (swaps, depth, depth_2q, depth_2q_cx, noise_cost, esp,
expanded, generated, ok, fallback, unitary_check, sim_fidelity and its note, circuit). The only
differences are 7 relabelled `method` cells, 14 `note` cells whose text contains the project name,
and `runtime_s` / `mem_kb`, which measure the machine.

**D-43. AI assistance is disclosed in two places, and history is not rewritten (24 Dec 2026).**
Policy, on owner instruction:

- Disclosure appears in **`README.md`** and in **`docs/DISCLOSURE.md`** (ready to paste into the
  paper's acknowledgments), and nowhere else. Mentions elsewhere in the working tree were removed.
- **No attribution trailer on any new commit**, from this one onward. There is no git hook, commit
  template or config in the repository that adds one; this was checked (`.git/hooks` holds only
  samples, `commit.template` is unset).
- **Past commits are not rewritten.** 57 of the 70 commits carry a `Co-Authored-By` trailer.
  Rewriting them would change every subsequent hash and break the hashes cited in
  `docs/HARDWARE_LOG.md` and `results/run-manifest.txt`, which are the project's reproducibility
  record. The trailers stay in history; removing them from the working tree is not the same thing
  as removing them from history, and this entry is the record of that distinction.
- The disclosure's content is fixed by **`docs/AI_USE_AUDIT.md`**, an evidence-based audit written
  before the wording. It found six categories beyond the owner's understanding — test authoring,
  documentation drafting (including all 1,097 lines of `docs/PROJECT_REPORT.md`), README writing,
  routing-package implementation, the reproduction pipeline, and the project brief itself — and the
  disclosure names all of them.

**D-44. One bibliography, with a status field, and three citations deleted (24 Dec 2026).**
`docs/REFERENCES.md` is now the project's single bibliography; where any other document disagrees
with it, it is correct and the document is the thing to fix. Every entry carries a status —
VERIFIED, NUMBERS UNVERIFIED, IDENTIFIERS UNCONFIRMED or NOT OBTAINED — and a marker saying how the
record was checked.

- **34 identifiers were resolved** against the arXiv API and the Crossref API on 24 December 2026.
  **No paper's full text was read in that pass**, so a resolved identifier says only that the
  paper is the one named. Every figure quoted in this repository remains either the owner's own
  reading or secondhand, and is labelled as such.
- **Corrections made:** Zulehner, Paler & Wille is **2019** (IEEE TCAD 38(7)), not 2018; Tan & Cong's
  journal article is **2021** (IEEE Trans. Comput. 70(9)), not 2020; "Itoko et al. (2019),
  *Integration*" was **two papers conflated into one** — ASP-DAC 2019 (pp. 191–196) and the
  *Integration* **2020** extension (70:43–50), of which `arXiv:1907.02686` is the preprint; Siraichi's
  third author is **Collange**, not "Oliveira"; Cowtan's second author is **Silas** Dilkes, not "R.";
  Kattemölle & Hariharan is **2023**, not 2025, and makes no claim about IBM hardware; TANGO is
  **March 2025**, not 2026.
- **Deleted, not weakened:** "Schoot et al. (2025)" (the QUEST-IS 2025 bridge-gate paper's author list
  is unverified and the name appears to be a corruption of **Eddie Schoute**, who is an author on a
  different paper); "Huang et al. (2023)" routing review (unidentifiable); "Ferrari et al. (2023)"
  heavy-hex rationale (unidentifiable — replaced by IBM's own published material and Chamberland
  et al., PRX 10:011022, 2020). Note that **Ferrari & Amoretti, arXiv:2108.11874, is a real and
  different paper** and must not be conflated with the deleted one.
- **A guessed DOI was caught by the rule.** A DOI was constructed for DEAR's IEEE TCAD 2024 journal
  version and resolved to an entirely unrelated paper on eFPGA accelerators. It is **not** printed;
  the entry is marked IDENTIFIERS UNCONFIRMED and the incident is recorded in the file as a warning.
  Constructing a DOI from a pattern is fabricating a citation.
- **One question left open for the owner:** README.md and `docs/PROJECT_REPORT.md` cite "Murali
  et al., **ASPLOS 2020**" for the log-fidelity cost, but the ASPLOS 2020 Murali paper is the
  *crosstalk-mitigation* one; the *noise-adaptive compiler mapping* paper is **ASPLOS 2019**. Neither
  body was read, so which paper publishes the objective is not settled here. Both are recorded, and
  the wording the owner fixed was **not** silently changed.
- **Dropped as irrelevant, with the reason recorded:** QuFid (`arXiv:2601.14713`) is a measurement
  budget planner for already-transpiled circuits, not a mapper; CAMEL (`arXiv:2311.18160`) scores
  crosstalk and schedule with no error term in its objective.

**D-45. The optimality check was run at 5-7 qubits, not 5-10 (24 Dec 2026).**
`scripts/verify_optimality.py` was designed for 5 to 10 qubits. It was **stopped after the 7-qubit
widths**, so `results/optimality_check/optimality_check.csv` holds 16 instances (32 rows) rather than
the planned 40 instances.

**Why.** MQT QMAP's exact mapper is an exhaustive formulation whose cost grows sharply with width and
two-qubit gate count, and its `Configuration.timeout` is not enforced inside the solver call: with a
90-second budget, `qft_7@line_7` took roughly 140 seconds of wall clock, and two 6- and 7-qubit QFT
instances timed out outright. The 8-, 9- and 10-qubit instances were projected to return timeouts
rather than SWAP counts, which would have added hours and no comparisons. A timeout is not evidence,
so the widths were dropped rather than reported as data. The truncation is stated in the first
paragraph of `docs/OPTIMALITY_CHECK.md` §4 and in `summary.json` under `run_truncated`, so no reader
can mistake the covered range.

**What the check returned.** No instance shows CANDOR returning more SWAPs than the exact solver from
the same fixed initial layout while its optimal flag is True, with the commutation-aware DAG both
enabled and disabled; the phase 5.7 stop condition did not fire. 13 of 14 solved instances agree per
setting. The single disagreement goes the other way (`qft_6@grid_2x3`, CANDOR 5 against QMAP 6, with
CANDOR's unitary check passing) and is recorded as a third difference in problem statement, not as a
CANDOR advantage.

**Two findings that qualify the study's claims and are recorded, not buried.** First, the fallback
rate on the frozen 68-qubit benchmark set is **50-75% on QAOA and 55-60% on random circuits**, so the
admissibility argument applies to a minority of the headline rows; `docs/ADMISSIBILITY.md` now says so
at the top. Second, on the GHZ instances CANDOR spends 3-5 SWAPs from its own greedy placement where
the same search from QMAP's layout spends 0 - **the cost is in the initial placement, not the search**.

**D-46. `PROJECT_BRIEF.md` stays tracked (24 Dec 2026).** The 24 December task asked for `CLAUDE.md`
to be untracked with `git rm --cached`. No such file exists: `b88bc6a` renamed it to
`PROJECT_BRIEF.md` on 21 December, and there was no untracked copy. `CLAUDE.md` was added to
`.gitignore` as a forward-looking no-op, and the brief was left tracked pending the owner's decision.
**The owner confirmed on 24 December that it stays tracked.** The reasoning: the earlier rename was
itself a decision to keep the brief in the repository under a neutral name, and Claude Code does not
read `PROJECT_BRIEF.md` as configuration, so the concern that motivated untracking `CLAUDE.md` — a
tracked file silently steering an assistant — does not apply to it. Nothing in the working tree
changes as a result of this decision; it is logged because ground rule 8 requires every decision to
be recorded, including one that confirms the status quo.

**D-47. The QMAP disagreement was a difference in gate order (25 Dec 2026). Corrects D-45.** On
`qft_6@grid_2x3` CANDOR returned 5 SWAPs and QMAP's exact mapper 6. CANDOR's circuit is legal and
unitary-equivalent. The four suspected causes (final permutation, counting, an inexact solver run,
different input) were each tested and none holds. The cause is that QMAP keeps the two-qubit gates in
the order the circuit lists them, while CANDOR keeps only the order that dependencies force. The exact
minimum is 6 under the first rule and 5 under the second, and QMAP returns 5 when given the same circuit
in CANDOR's order. D-45 called QMAP's count a lower bound on CANDOR's; that was wrong.

Compared under one rule at a time, on the full 5-7 qubit set: **CANDOR matched an independent exact
search on 90 of 90 comparisons and QMAP on 14 of 14**. A negative control at weight 5.0 returned too many
SWAPs on 21 of 90, and the check caught all 21. The check now reads as a clean result, for β = 0, a fixed
layout, unrestricted SWAPs and 5-7 qubits only.

**D-48. The Qiskit scorer overcounted SABRE's SWAPs, and the headline changes (25 Dec 2026).** `swap`
gates already in a circuit were counted as SWAPs that SABRE had inserted (`KNOWN_ISSUES` K-32). Against
`Qiskit-Sabre-L0-decay` on finished searches the result is **13 wins, 16 ties, 0 losses, median 0.00,
mean −1.31 [−2.41, −0.48]**, not 18 / 11 / 0, −1.00 and −1.72. The scorer is fixed, with a test that
failed first. The frozen results directories keep the original counts, and
`results/sabre_swap_correction/corrections.csv` lists every published statistic beside its corrected
value.

**D-49. The headline is a property of finished searches, and tables must say so (25 Dec 2026).** All 13
wins are on finished searches. On the 37 fallback pairs CANDOR wins none and loses 34. With the search
switched off, CANDOR's greedy router loses to SABRE on the finished pairs, so the A\* search is what earns
the wins. Over all 66 pairs CANDOR inserts more SWAPs than SABRE (mean +8.59). When the search runs out of
budget, the route it hands over is worse than plain greedy from the start on 27 of 37 pairs; that is
recorded, not changed. **Rule:** every results table with a CANDOR row carries the fallback rate per
family, and reports finished and fallback rows separately. `docs/FALLBACK_ANALYSIS.md`.

**D-50. Bibliography: one status per entry, Murali resolved, one deletion reversed (25 Dec 2026).
Corrects D-44.**

- Each of the 46 entries has exactly one primary status: 34 VERIFIED, 12 NUMBERS UNVERIFIED, 0
  IDENTIFIERS UNCONFIRMED. "Not obtained" is now a flag. `tests/test_references.py` checks the counts.
- The log-fidelity cost for mapping and routing is **Murali et al., ASPLOS 2019** (Eq. 12). The ASPLOS
  2020 paper has a similar objective (Eq. 15) for scheduling around crosstalk. Both were read in the
  relevant sections. README (twice), `docs/PROJECT_REPORT.md` (sections 2 and 3.5) and
  `candor/__init__.py` now cite 2019.
- All 37 identifiers were looked up again and none was downgraded. The 13 works without a confirmed
  record now have one.
- D-44 deleted "Schoot et al. (2025)" as a corrupted name. **That was wrong**: Ward van der Schoot is the
  paper's first author. The entry is restored as [R45].

**D-51. `results/results.csv` went from 70 to 84 rows (25 Dec 2026).** Commit `f4ddca5` added two SABRE
configurations, `Qiskit-Sabre-L0-decay` and `Qiskit-Sabre-L0-ownlayout`, to the benchmark. The file has 7
circuits per method, so 10 methods became 12 and 70 rows became 84. The file was next regenerated for the
CANDOR rename (`35494fa`), which is when the change showed. `scripts/check_rename_diff.py --old-rev
f56f865` finds all 70 original rows present, with 0 differing cells across the 14 compared result columns.
Only the method labels changed.

**D-52. The t|ket⟩ baseline and the larger sample are on hold (25 Dec 2026).** The task said to stop
before Phase 5 if Phase 1 or 2 invalidated a headline claim. D-48 did. Neither phase has been started, and
the owner decides whether they go ahead on the corrected scorer. One point for that decision: QFT and GHZ
circuits are fixed for a given size, so more seeds can enlarge only the QAOA and random families.

**D-53. The owner approved the t|ket⟩ baseline and the larger sample (25 Dec 2026). Supersedes D-52.** Both
run on the corrected scorer. The t|ket⟩ settings, the seed list and the analysis rules were committed in
`9e18766` before any run.

**D-54. How t|ket⟩ is configured (25 Dec 2026).** `pytket` 2.18.6, routing only, in three configurations:
bridges disabled, bridges allowed, and t|ket⟩'s own placement. A bridge costs three extra CX gates, as a
SWAP does, so the count compared is SWAPs plus bridges. The placement search uses a match limit and not the
default clock limit, because the default gave different results under machine load. t|ket⟩ is kept out of
`METHODS`, so `run_benchmarks.py` and `reproduce.sh` do not need `pytket`.

**D-55. The effective sample is reported as distinct problems (25 Dec 2026).** 30 seeds per width gives 212
circuits but 168 distinct problems, because the 60 QAOA circuits are relabellings of 16 graphs. Intervals
are computed over both, and the wider reading is quoted. QFT has no seed and was not enlarged.

**D-56. Results of the larger comparison (25 Dec 2026).** `docs/EXPANDED_SAMPLE.md`.

- CANDOR against t|ket⟩ on finished searches: 126 / 123 / 3 over 252 pairs, median −0.50. The rule set in
  advance is met. Over all 418 pairs CANDOR averages more SWAPs: +2.53 against t|ket⟩, +3.67 against SABRE.
- The advantage is mostly on QAOA (about 5 SWAPs). On random circuits it is about half a SWAP.
- **Against CANDOR:** SABRE with its own placement beats it on random circuits even where the search
  finishes (+0.51 [+0.22, +0.80]). There is one loss to SABRE on finished searches, so "never loses" is
  withdrawn from `docs/PROJECT_REPORT.md` and qualified in `docs/WEEK3_FINDINGS.md`.
- t|ket⟩ was not the stronger baseline: SABRE averaged 1.14 fewer added SWAPs.
- 402 of the 420 intervals that could change narrowed. Pooled depth on finished searches changed sign
  because the share of QAOA circuits rose, so no depth gain is claimed from it.

**D-57. The fallback rate in the original sample was high partly by chance (25 Dec 2026).** It is 39.2% on
212 circuits against 54.4% on 34. The six original 8-qubit random circuits were unusually large (29.3
two-qubit gates on average, against 14.2 for the 24 new ones from the same generator). Nothing above 30
two-qubit gates finished in either sample. Both rates are reported, each with its own sample.

**D-58. The GitHub repository is now `Bazuka13/CANDOR` (25 Dec 2026).** The owner renamed it, which closes the
step left open when the project was renamed. The clone instructions, `PROJECT_BRIEF.md` and the link in
`app.py` use the new address. GitHub redirects the old `Bazuka13/qroute` address, and earlier log entries
that mention it are left as written.

**D-59. `week3-experiments` is merged into `master`, and new work goes on `experiments` (25 Dec 2026).** The
owner asked for both. The merge is a fast-forward, so no commit was rewritten and every hash quoted in
`docs/HARDWARE_LOG.md` and `results/run-manifest.txt` is unchanged. Every other branch and tag was already
contained in `week3-experiments`, and none was deleted. Before merging, 388 tests passed plain and under
`python -O`. New changes are tried on `experiments` and reach `master` only when the owner says so.

**D-60. The SWAP-counting bug, described in full (25 Dec 2026). Adds to D-48.**

- **What was counted wrongly.** Some random circuits contain `swap` gates of their own. The scorer counted
  every gate named `swap` in SABRE's output as one that SABRE had inserted, so the circuit's own swaps were
  charged to SABRE. CANDOR's scorer never did this. **The error favoured CANDOR.** The noise-weighted SWAP
  cost of SABRE was inflated by the same gates.
- **Where.** The test `if op.name == "swap":` in the metrics loop of `candor/qiskit_bench.py`.
- **When.** Introduced on 12 November 2026 in `e74f5a1`, with the first Qiskit benchmark. On 23 December
  `7d03fe7` moved the loop unchanged into `_metrics_from_transpiled`, which every Qiskit baseline then
  shared. Fixed on 25 December in `7cb7928`.
- **What it could not touch.** Predicted ESP, which prices a SWAP as three CX under either rule, and depth,
  which is read from the routed circuit and not from this count.
- **Test.** `tests/test_program_swaps.py` has 19 cases. All pass on the fixed code. Run against `08c3fa3`, the
  commit before the fix, all 16 SABRE cases fail. The 3 that pass are CANDOR's, whose count was always right.

**D-61. Everything the bug reached (25 Dec 2026).** Counted by `scripts/check_swap_bug_scope.py` into
`results/sabre_swap_correction/scope.csv`. Published and corrected statistics are in `corrections.csv` beside
it.

| Record | SABRE counts wrong | Effect |
|---|---|---|
| `results/sabre_matrix/` (each of a, b, b-decay, c) | 26 of 68 | Finished searches vs b-decay: 18 / 11 / 0 becomes **13 / 16 / 0**, median −1.00 becomes **0.00**, mean −1.72 becomes **−1.31** |
| `VERDICT_V2.md` | uses the rows above | All three conditions still pass; 1 and 3 now with nothing to spare. Erratum added |
| `SUMMARY.md` (v1 verdict) | uses the rows above | Still fails, on one ground instead of two. Erratum added |
| `docs/SABRE_COMPARISON_PLAN.md` 7.1, 7.2 | criteria unaffected | Erratum added beneath 7.2 |
| `results/week3/benchmark_set.csv` | 52 of 136 | Finished searches vs SABRE: 20 / 9 / 0 becomes **15 / 14 / 0**, ratio 0.833 becomes **0.889** |
| `results/week3/scaling.csv` | 24 of 96 | Random-circuit ratios rise by up to 0.03. QAOA unchanged |
| `results/week3/noisy_simulation.csv` | 18 of 42 | SWAP column only. Simulated fidelities unaffected |
| `results/week3/structure_runs.csv` | 0 of 396 | None |
| `docs/WEEK3_FINDINGS.md` | uses the rows above | Tables were corrected in place on 25 December with a dated note; it is a findings report, not a pre-registration |
| **Hardware, `jobs.jsonl` days 1, 2, 3** | **2 of 6 on each day** | `rand_6_s1000` too high by 1, `rand_6_s1005` by 2. Record not edited |
| **`docs/HARDWARE_LOG.md`** | **1 table** | Four printed SABRE counts too high. Erratum added |
| Hardware fidelities, intervals, day comparisons, prediction check | none | No file or script behind them holds or reads a SWAP count |
| `results/hardware/plan_candidates.csv` | 13 of 36 | Not used to select circuits and not quoted |
| `docs/CASE_RAND7_S1006.md` | 0 | `rand_7_s1006` has no swaps of its own |
| `results/results.csv` | 0 of 28 | None of its circuits has a swap of its own |
| `README.md` | 0 | Every SABRE figure there was already corrected, or comes from `results/results.csv` |
| `docs/PROJECT_REPORT.md` 3.8 | 1 figure | Still said 0.83×. Now 0.89× |
| `results/expanded_matrix/` | 0 | Run after the fix |

**D-62. The task stops after Phase 1 (25 Dec 2026).** The task said to stop if the hardware analyses are
affected, and not to start the cost-function experiment if the bug reached them. It reached the hardware job
records and one published table, and no measured result. That is enough to apply the rule as written, so the
TOQM notes, the cost-function experiment and the new heuristic were not started. Whether the rule was meant
to cover a wrong SWAP count beside unaffected fidelities is the owner's decision.

**D-63. The one SWAP loss is written up and nothing was changed for it (25 Dec 2026).**
`docs/CASE_LOSS.md`. On `rand_10_s2418` CANDOR used 14 SWAPs against SABRE's 13 because two SWAPs on a better
coupler cost 0.0097 less than one on the worst coupler of the device. That is the cost function doing what it
is defined to do.

**D-64. The hardware block is lifted (25 Dec 2026).** Owner's decision, answering D-62: the measured hardware
results were not affected, and the printed-table error is covered by the errata. The remaining phases may run.

**D-65. Corrected data files sit beside the originals (25 Dec 2026).** Each file with wrong SABRE SWAP counts
now has a `.corrected` companion, and each directory has a `README.md` saying which is which. No original was
edited. `scripts/write_corrected_files.py` writes them and `tests/test_corrected_files.py` checks that only
SWAP-derived columns differ.

- **`results/sabre_matrix/`**: four configurations, 26 of 68 rows each. The corrected values come from the
  post-fix rows in `results/expanded_matrix/`, after checking that every other cell matches.
- **`results/week3/`**: `benchmark_set.csv` (52 rows), `scaling.csv` (24), `noisy_simulation.csv` (18), and the
  five summaries computed from them.
- **`results/hardware/`**: `jobs.jsonl` (6 entries over days 1 to 3) and `plan_candidates.csv` (13 rows). No
  fidelity changes.
- The analysis scripts skip `.corrected.` files unless asked, so no published analysis changes by accident.

**D-66. The tag `v0.1-baseline` contains the SWAP-counting defect, and stays where it is (25 Dec 2026).** It
points at `e74f5a1`, whose `qroute/qiskit_bench.py` counts every SWAP in SABRE's output, including those the
circuit already had. Checked by running the tagged code on a circuit that needs no routing and holds one SWAP
of its own: it reports 1 for SABRE and 0 for A*.

- The tag was **not** moved or recreated. It records what the project started from.
- **Any paper text that names `v0.1-baseline` must say that its SABRE SWAP counts are too high on circuits that
  contain SWAP gates,** and that the fix is commit `7cb7928`.
- No current paper text names the tag. `docs/KNOWN_ISSUES.md` does, and now carries the warning at the top.

**D-67. What the TOQM paper says is recorded as verified (25 Dec 2026).** Read in full by the owner. The facts
are in `docs/REFERENCES.md` [R6], `docs/PROJECT_REPORT.md` 3.8, `docs/ADMISSIBILITY.md` 2.5 and
`docs/FALLBACK_ANALYSIS.md`. One difference is stated there because the short version hides it: TOQM's bound is
a maximum over all remaining gates, and ours is a maximum over the gates that are ready now.

**D-68. CANDOR's overall SWAP loss comes from the fallback (25 Dec 2026).** On the 212 circuits, fallback rows
hold 128% of the excess over SABRE and 148% of the excess over t|ket⟩; finished rows hold −28% and −48%. All of
it is on random circuits. Two causes were measured: the search hands over a state with 35% of the gates done
when it holds one with 69% done, and greedy then adds 1.32 SWAPs per gate against SABRE's 0.75. **No new
fallback was written.** That is the owner's decision. `docs/FALLBACK_ANALYSIS.md`.

**D-69. The noise-weighted cost helps slightly where the search finishes, and not overall (25 Dec 2026).**
Pre-registered in commit `29b5a12`, before the run. Primary test, QAOA with both searches finished: median ESP
+0.0019 [+0.0007, +0.0039], which meets the "helps" rule. Over all QAOA rows there is no detectable benefit, and
β = 0 finished 21 more searches of 418. CANDOR's lead over t|ket⟩ on QAOA is the same size with the cost
switched off, so it does not come from the cost. Nothing was tuned or re-run. The default stays β = 10, because
changing it is the owner's decision. `docs/COST_FUNCTION_EXPERIMENT.md`.

**D-70. The noise-weighted heuristic is valid and not worth a claim (25 Dec 2026).** `heuristic="noise"` counts
each remaining SWAP as 1 + β × (lowest coupler error on the device). No violation in 523,662 exactly solved states
or along 258 finished routes. Completion goes from 252 to 255 of 418 (+0.7 points [0.0, +1.7]) with about 5% fewer
states. The default stays `"hop"`, so every published result still comes from the default search. β was not tuned.
`docs/C1_RESULT.md`.

**D-71. `results/results.csv` regenerated: no SWAP cell changed (25 Dec 2026).** `reproduce.sh` ran end to end
from commit `64d9b7b` and wrote `results/run-manifest.txt`. Against the last version made with the counting bug,
84 rows and 1,596 cells: **0 SWAP-count cells differ**. The cells that differ are timing (74) and memory (65),
which measure the machine. Zero is the expected number, because none of the seven circuits in that file has a
SWAP gate of its own (D-61). Tests: 483 pass plain and under `python -O`; in the pinned environment 474 pass and
1 file is skipped, because pytket is not installed there.

**D-72. The fallback now completes the 100 most advanced states and keeps the cheapest route (26 Dec 2026).**
Pre-registered in `f5510fe`, before any run: five hand-over rules, and a tighter bound for the search. All rows, mean
SWAPs, before and after: +3.67 → **−1.31 [−2.08, −0.41]** against SABRE, +2.53 → **−2.45 [−3.16, −1.67]** against t|ket⟩,
from CANDOR's placement. Every pre-registered criterion is met.

- **Engineering, not a contribution.** `docs/FALLBACK_EXPERIMENT.md` reports all ten configurations, the losers included.
- **The tighter bound is valid but not adopted.** No violation in 523,662 states. It lowers the mean by 1.50 on its own
  and by nothing on top of the new hand-over. The idea is TOQM's.
- **One change after the first timing pass:** a 17 s stall decided a criterion, so the pass was repeated twice and
  medians are used. The rule was committed (`9fcb730`) before the repeats.
- **Older results are untouched.** Their scripts pass `BEFORE_V0_2`, so the new default does not reach them, and
  `tests/test_fallback_policies.py` checks both settings against committed rows.
- `route()` now defaults to β = 10, the value every published result used. It was 5.
- **What it does not show:** with SABRE on its own placement the average is +0.90 [−0.03, +1.93].

**D-73. The t|ket⟩ facts are recorded as read, and the name is not an acronym (25 Dec 2026).** The owner read section 7
of the t|ket⟩ paper, and the text was checked: `docs/REFERENCES.md` [R28]. Our cost-function result now
"corroborates" their finding and is no longer set against a second-hand claim. The pre-registered part of
`docs/COST_FUNCTION_EXPERIMENT.md` keeps its old wording as a record, with a dated note above it. CANDOR is the
system's name. The expansion was removed everywhere, and no other one replaces it.

**D-74. The third hardware series is prepared, and nothing was sent (26 Dec 2026).** `docs/HARDWARE_PREREG_V3.md` was
committed (`eb0c093`) before the circuit list existed. It compares β = 10 with β = 0 in measured fidelity and expects
no detectable difference. `scripts/hw3_run.py` is a dry run unless the owner passes `--owner-approves-submission`, and it
refuses even then without the freeze tag.

**D-75. Freeze v0.2 is prepared and not tagged (26 Dec 2026).** `docs/FREEZE_v0.2.md` has the settings, the final numbers,
the reproduction check and the tag command. The tag is the owner's.

- **β stays 10.** Every published result and the hardware pre-registration use it. The case for 0 rests on a comparison
  made with the old fallback, which has not been repeated. This is the owner's call.
- **A clean clone reproduces `results/results.csv` exactly.** The file was regenerated first: the four QAOA-10 rows, all
  fallbacks, changed with D-72. The main one went from 15 to 12 SWAPs and from depth 17 to 22.
- **The README's result tables are now tested against the files** (`tests/test_readme_numbers.py`), so a table cannot
  drift from its data unnoticed.

**D-76. β stays 10, decided by a rule written first (26 Dec 2026).** The comparison was repeated with the new fallback, on the
development set. Mean ESP over all 418 pairs, β = 10 minus β = 0: +0.0060 [+0.0038, +0.0085]. The rule in
`docs/FAIRNESS_EXPERIMENTS.md` section 9 (`1169278`) then keeps 10. It costs 0.17 SWAPs on average, and β = 0 still finishes 21 more
searches. The decision was committed before the fresh test set was routed. Details: `docs/COST_FUNCTION_EXPERIMENT.md`, section 13.

**D-77. The headline is now the fresh test set, and every document gives its limits next to it (26 Dec 2026).** The configuration was frozen
first, then routed once on 212 new circuits and two new calibrations: −1.33 [−2.09, −0.45] SWAPs against SABRE and −2.37 [−3.06, −1.57]
against t|ket⟩, from CANDOR's placement. The development set gave −1.31 and −2.45, so no selection bias is detectable (gap −0.02
[−1.18, +1.18]). The set will not be used to choose anything.

**D-78. The effort objection is answered, not closed (26 Dec 2026).** By the rule in `docs/FAIRNESS_EXPERIMENTS.md` section 6, CANDOR is ahead of
SABRE at equal time (−1.03 [−1.80, −0.15]) and not at equal candidates (−0.68 [−1.55, +0.34]). Both are reported everywhere. The lead costs 244
times SABRE's median routing time. The rule for fitting SABRE's trials to the time was changed before any result was read (section 11).

**D-79. "No detectable difference" from own placements is withdrawn (26 Dec 2026).** With the same heuristic on both sides, SABRE from its own placement
adds 2.30 fewer SWAPs than CANDOR from its own [+1.56, +3.19]. The +0.90 used until now compared with SABRE's weaker heuristic. CANDOR's
predicted success is higher there (+0.1348), because its placement sees error rates.

**D-80. The scored placement is measured and not adopted (26 Dec 2026).** It raises predicted success by 0.1444 [+0.1268, +0.1610] over the frozen
placement, and all of that comes from the error data. This supports the claim that error data matters more at placement than in the routing. The idea is
t|ket⟩'s and Murali et al.'s. The frozen placement does not change, as fixed before the run. Adopting it would change the headline and the prepared
hardware series, so it is the owner's decision.
