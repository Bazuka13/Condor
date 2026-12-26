# Is the comparison fair? Effort, a fresh test set, and placement

**Sections 1 to 10 were written and committed on 26 December 2026, before anything in them was run. Results are added
below them and do not change them.** Everything here is simulation on synthetic calibration data.

## 1. The three objections

After the new fallback, CANDOR adds 1.31 fewer SWAPs than SABRE and 2.45 fewer than t|ket⟩ on average, from the same
placement (`docs/FREEZE_v0.2.md`). Three objections stand against that number:

1. **Effort.** The fallback completes 100 candidate routes and keeps the best. SABRE ran 5 trials.
2. **Selection.** The fallback rule was chosen on the 212 circuits it is reported on.
3. **Placement.** When SABRE uses its own placement, the advantage is gone.

This document fixes how each one is tested. **If a test goes against CANDOR, that is the result.** No configuration is
searched for afterwards to repair it.

## 2. What is already known, so this is not blind

- All results on the 212 circuits, including `most-gates` (the same as k = 1): +0.06 SWAPs against SABRE, and k = 100: −1.31.
- On the 252 pairs where the search finishes, no fallback runs. **k and the hand-over rule cannot change those rows.**
- The β comparison with the old fallback (`docs/COST_FUNCTION_EXPERIMENT.md`).
- Nothing at all on the fresh test set of section 3.

## 3. Two sets of circuits

| | Development set | Fresh test set |
|---|---|---|
| Circuits | the existing 212 | 212 new ones, `results/fresh_set/seed_list.csv` |
| Families and widths | QAOA 8 and 10, QFT 5 and 6, random 6 to 10 qubits | the same, the same number of each |
| Circuit seeds | as published | never used in this project |
| Calibration samples | 0 and 1 | **2 and 3**, never used in this project |
| Pairs with a two-qubit gate | 418 | 420 |
| Role | everything was and is chosen on it | final numbers only, run once |

New calibration samples are used as well as new circuits, so that nothing in the test set was seen while the router was
being developed. It also makes the QFT rows new, because QFT circuits have no seed.

**One limit.** There are few cubic graphs on 8 and 10 vertices. No QAOA circuit is identical to an old one, but 53 of
the 60 have a graph that is a relabelling of a development graph. **The random circuits are the fully fresh part.** Results are
given by family, and for QAOA also on the 7 circuits with unseen graphs.

**The selection-bias gap** is the fresh mean minus the development mean of the same comparison, with a 95% interval from
resampling both sets. The change from the old to the new fallback is reported on both sets too, because it compares the same
circuits with themselves and shows the bias of the choice more directly.

**The fresh set is run once,** after all choices below are made and committed. Nothing is chosen from it. The run script
refuses to start if its output exists.

## 4. The effort grid

Same placement for all routers (CANDOR's), both sets.

| Router | Effort setting | Values |
|---|---|---|
| CANDOR | k, the candidate routes completed when the search runs out | 1, 5, 20, **100** (frozen) |
| SABRE, level 0, `decay` | `trials`. Qiskit keeps the one with the fewest SWAPs | 1, **5** (used so far), 20, 100 |
| t\|ket⟩ LexiRoute | `lookahead`, the depth it looks ahead. **It has no number of trials and no seed** | 1, 5, **10** (its default), 20, 100 |

**For every CANDOR cell against every SABRE cell and every t|ket⟩ cell:** mean and median SWAP difference with 95% intervals,
win / tie / loss, and routing time.

**Time.** Wall-clock time of the routing call, one process at a time, nothing else running, on every pair of the set.
Three passes, and the median of the three for each pair and setting: the repeat rule of
`docs/FALLBACK_EXPERIMENT.md` section 8.1, applied from the start. A cell's time is the median over pairs. The mean is
given too, because a few hard circuits take most of CANDOR's time.

- **One thread for everyone.** Qiskit runs trials on all cores by default, and CANDOR has no parallel version. SABRE is limited to
  one thread. With all cores SABRE would be faster still.
- CANDOR's four k values share one search, so the time of each k is read from the same run, at the moment its last
  candidate is complete. This is checked against separate runs on every tenth circuit.
- **CANDOR is Python and the other two are compiled.** Wall-clock time compares these programs, not the algorithms.
  It is still what a user pays.

## 5. Equal number of candidates

**CANDOR at k = 5 against SABRE at 5 trials.** Also k = 1 against 1 trial, and k = 1 against t|ket⟩, which makes one route.

This counts candidate routes only. CANDOR also expands up to 20,000 states first, so equal candidates is not equal work.

## 6. Equal time

- **(a) One budget for all circuits,** as the task asks: the median time CANDOR needs at k = 100 on the development set. SABRE
  gets as many trials as fit in it.
- **(b) The same time on every circuit.** SABRE gets, on each pair, the time CANDOR took on that pair.

**(b) is the stricter one.** CANDOR's own time exceeds the median on half of the pairs, so (a) still favours CANDOR there. Both
are reported together.

The number of trials that fits comes from that pair's own timing at 1 and 100 trials, is at least 1, and is written to the
results file, so the routes can be reproduced on any machine. t|ket⟩ has no trials. It gets as many different lookahead values as fit, in
the order 10, 1, 2, 3, … up to 100, and keeps the route with the fewest SWAPs.

**What will be said:**

| Result | Statement |
|---|---|
| CANDOR ahead at equal candidates and at equal time | The effort objection is closed |
| Ahead at only one of them | Both are reported, with the reason for the difference |
| Ahead at neither | The advantage needs N times the compute, and N is read from the grid |

"Ahead" means that the 95% interval of the mean SWAP difference lies below 0 over all pairs.

## 7. Placement: the two-by-two

{CANDOR's placement, SABRE's placement} × {CANDOR's routing, SABRE's routing}, all rows. SABRE's placement is its
reverse-traversal layout (5 layout trials, seed 42). SABRE routes with `decay` and 5 trials in both cells.

**One correction to the figure used so far.** The +0.90 [−0.03, +1.93] compares with SABRE's own placement routed with Qiskit's
weaker `basic` heuristic, which is what Qiskit does at level 0. The two-by-two uses `decay` on both sides, so the number will
differ. Both are reported.

| Explanation | What it predicts |
|---|---|
| SABRE's placement is simply better | Both routers add fewer SWAPs from it |
| Our routing only helps from weak placements | CANDOR's routing advantage is smaller from SABRE's placement: the interaction differs from 0 |

Both can be true. The answer is then compared with the earlier decomposition of the gap to default SABRE: layout about
65%, optimisation passes 25%, heuristic 10% (`results/sabre_matrix/SUMMARY.md`, 29 pairs).

## 8. Does error data help at placement?

**The claim under test.** Error rates help when choosing where qubits start, and hardly when choosing how they move.
The second half was measured here. The first half rests on t|ket⟩'s hardware result [R28] and on Murali et al. [R7]. **Scoring
placements by expected fidelity is their idea. Nothing in this section is new.**

**A fact that changes the design.** The current placement is not free of error data. It uses the mean coupler error of a
qubit to break ties. So "greedy against fidelity-scored" would mix two changes: more use of error rates, and more
candidate placements. The arms separate them:

| Arm | Placement | Uses error rates |
|---|---|---|
| G | the current greedy placement | to break ties |
| **F** | up to 69 candidates, ranked by expected success with the calibrated error of each coupler | yes |
| **U** | **the same candidates and the same score, with every coupler at the device's mean error** | no |
| T1 | t\|ket⟩'s own `NoiseAwarePlacement` | yes |
| T0 | t\|ket⟩'s own `GraphPlacement` | no |

Routing is the frozen configuration in every arm.

**Candidates:** the greedy construction started from each of the 68 device qubits, ties broken by qubit number, and arm G's
placement. **Score:** each two-qubit gate is charged the most reliable way to bring its qubits together and run it. With ℓ = −log(1 − ε), a
SWAP on a coupler costs 3ℓ and the gate itself 1ℓ or 2ℓ by its CX count. The sum over gates is −log of the expected success. The
smallest sum wins, and ties go to the first candidate. This is fixed now, and no other score or candidate list will be tried.

- **Primary:** F − G in estimated success probability (ESP), mean over all pairs.
- **What error data adds:** F − U, and T1 − T0. **This is the test of the claim**, because only the error rates differ.
- **The other half:** β = 10 minus β = 0 on the same rows (section 9), and the difference between the two effects.
- **Secondary:** SWAPs.

| Result | Reading |
|---|---|
| F − U above 0, and larger than the routing effect | Supports the claim: error data helps at placement more than at routing |
| F − U above 0, but not larger | Error data helps at both, or the difference cannot be resolved |
| F − U contains 0, or is below 0 | **Weakens the claim** |

If T1 − T0 disagrees with F − U, both are in the summary.

**The metric is on the side of the error data.** ESP is computed from the same rates that F and T1 see. This is a
gain in the model, not on hardware. It applies to both halves of the comparison equally.

**The frozen placement does not change, whatever the result.** The headline and the prepared hardware series are defined with G.
Adopting F would be the owner's decision. The time box is the end of 29 December.

## 9. β = 10 against β = 0, with the new fallback

The pre-registered primary test of 25 December (median ESP on QAOA rows where both searches finish) cannot come out
differently, because the fallback never runs on those rows. **So it cannot decide the default.** The rule for the default is fixed here:

- **Metric:** ESP, β = 10 minus β = 0, **mean over all 418 development pairs**. The default applies to every circuit, so every
  circuit counts. The mean is used because more than a quarter of the rows tie and the median would be 0.
- Interval above 0: β = 10 stays, and the effect size is reported.
- Interval below 0: **β = 0 is frozen**, and we say that we removed our own noise term because it did not earn its place.
- Interval contains 0: the two are indistinguishable. β = 10 stays for consistency with the published runs, and we say that the
  choice does not matter.

"As good as" and "indistinguishable" overlap in the task. The last line is how the overlap is read. **The decision is made on the
development set.** The fresh set then shows whether it holds, and is not used to change it.

Reported with it: row classes and families, SWAPs, depth, and the number of finished searches for each β.

## 10. Order, statistics and what we expect

1. This file and the seed list are committed.
2. Development set: β, then the effort grid, timing, equal time, the two-by-two and the placement arms.
3. Results and the β decision are committed.
4. Fresh set: everything at once, with the chosen β.

**Statistics** are those of the earlier experiments: cluster bootstrap by circuit and by distinct problem, 2,000 resamples, seed
20261222, the wider interval quoted. Every route passes the legality and equivalence checks, or the run stops.

**What we expect,** so that it can be checked:

- **Equal candidates:** CANDOR stays ahead, by about half of the 1.31.
- **Equal time:** SABRE catches up on random circuits. Over all pairs we expect no clear lead for CANDOR, and possibly a loss in (b).
- **QAOA** stays ahead everywhere, because SABRE does not use commutation.
- **Fresh set:** a gap below 0.5 SWAPs.
- **Placement:** SABRE's placement helps both routers, and our routing advantage shrinks from it.
- **β:** indistinguishable. **F − U:** above 0.

---

*Everything above was committed in `1169278` before any run and has not been changed. Everything below was added later.*

## 11. Changes made during the runs (26 December 2026)

Each was made before the result it affects was read.

1. **How SABRE's trials are fitted to the time budget (section 6).** The plan took the time per trial from the runs at 1 and 100
   trials. SABRE needs only about 2 ms for either, so the difference between them is timing noise. Checked on ten development
   circuits, the planned rule would have given SABRE between 0.01 s and 1.2 s where 0.3175 s was allowed. Now SABRE's trials are
   raised until the run itself takes at least 90% of the allowed time. It starts at 100 trials, which can slightly
   exceed very short budgets. This was found by looking at timings. No equal-time SWAP count had been written or read.
2. **The first equal-time run was stopped and its output never written.** The laptop had been in standby for 36 minutes, and another
   program was using the processor for part of the run. The three timing passes had finished before both.
3. **The routes of the equal-time runs are checked after the timed part**, by parallel workers, and not between the timings.
4. **The placement arms run only at k = 100 and with the old fallback.** The other values of k are needed only for the grid.
5. **T0 and T1:** t|ket⟩ may leave up to three qubits unplaced and place them while routing. The layout it ends up with is used.
6. **Checks on wide circuits:** a route can touch many device qubits even when the circuit has at most 10. The check now follows the
   logical qubits through the SWAPs and compares the full operators, for every route and every router.
