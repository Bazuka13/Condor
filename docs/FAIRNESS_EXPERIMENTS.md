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

---

# Results

Development set routed on 26 December 2026, fresh set routed once on the same day, after the β decision was committed
(`ac6634a`). All tables: [`FAIRNESS_TABLES.md`](FAIRNESS_TABLES.md), generated from `results/fairness/`. **Everything is simulation on
synthetic calibrations.** Differences are CANDOR minus the baseline in added SWAPs, so negative favours CANDOR. Unless a
sentence says otherwise, numbers are from the fresh set.

| CANDOR minus SABRE, added SWAPs per circuit | Fresh test set, 420 pairs | Development set, 418 pairs |
|---|---:|---:|
| Same placement, SABRE at its 5 trials (**headline**) | −1.33 [−2.09, −0.45] | −1.31 [−2.08, −0.41] |
| Same placement, same time per circuit | −1.03 [−1.80, −0.15] | −1.05 [−1.85, −0.12] |
| Same placement, 5 candidates each | −0.68 [−1.55, +0.34] | −0.72 [−1.59, +0.28] |
| **Each from its own placement** | +2.30 [+1.56, +3.19] | +2.01 [+1.21, +2.95] |
| Each from its own placement, SABRE with Qiskit's level-0 heuristic | +1.21 [+0.46, +2.11] | +0.90 [−0.03, +1.93] |
| Both from SABRE's placement | +0.21 [−0.26, +0.76] | +0.21 [−0.21, +0.70] |
| Random circuits, same placement | +0.35 [−0.05, +0.78] | +0.26 [−0.16, +0.71] |
| Random circuits with 10 qubits, same placement | +2.18 [+0.90, +3.67] | +2.58 [+1.12, +4.17] |

## 12. Effort: ahead at equal time, not at equal candidates

By the rule of section 6 this is the middle case: **CANDOR is ahead of SABRE at equal time and not at equal candidates. The effort
objection is answered, not closed.** Both sets agree.

**Why the two tests differ.** They limit different things, and the grid shows which one matters to each router.

- **CANDOR's time goes into the search, not into the candidates.** Its median time is 0.52 s for every k from 1 to 100, and its
  mean time rises from 1.110 to 1.116 s. Going from k = 100 to k = 5 saves almost nothing and costs 0.65 SWAPs. Equal candidates
  therefore takes away work that was nearly free.
- **SABRE gains almost nothing from more trials.** From this placement, 5 to 100 trials bring 0.27 SWAPs. Filling CANDOR's time brings
  about 119,000 trials (median) and only 0.02 more.

**What the advantage costs.** At its frozen setting CANDOR needs 244 times SABRE's median time per circuit (0.52 s against 2.1 ms) and
485 times its mean time. On the development set the factors are 146 and 494. The lead over SABRE at 5 trials is resolved from
k = 20 on. CANDOR is Python and SABRE is compiled Rust, so part of the factor is the language. We have not measured how much.

**One limit of the equal-time test.** SABRE could only spend its time on routing from CANDOR's placement. Its best use of time is to look for
a better placement, and with only 5 layout trials that already puts it ahead (section 14).

**t|ket⟩** has no trials and no seed. Its only effort setting is the lookahead, which changes nothing from 10 to 100. CANDOR is ahead of
it at every k, at one candidate each (−1.12 [−1.96, −0.14]) and at equal time (−2.10 [−2.81, −1.27]).

![SWAPs against routing time on the fresh test set](../results/fairness/fresh_effort_curve.png)

## 13. The fresh test set: no detectable selection bias

| | Development | Fresh | Gap |
|---|---:|---:|---:|
| Against SABRE | −1.31 [−2.08, −0.41] | **−1.33 [−2.09, −0.45]** | −0.02 [−1.18, +1.18] |
| Against t\|ket⟩ | −2.45 [−3.16, −1.67] | **−2.37 [−3.06, −1.57]** | +0.08 [−0.98, +1.18] |

**The fresh number is the headline from now on.** The estimated selection bias is 0.02 SWAPs, in the unexpected direction. Its interval
is wide: a bias of up to about 1.2 SWAPs cannot be excluded.

**How fresh the set is.** Random circuits and calibrations are all new. The QAOA seeds are new too, but there are few 3-regular graphs of this size, so
53 of the 60 graphs have the same structure as one in the development set. The 14 pairs with an unseen structure agree with the
rest: −6.07 [−8.58, −4.00]. The four QFT pairs are the same circuits on new calibrations.

The picture by family is also the same. QAOA carries the lead over SABRE (−5.41 [−6.62, −4.56]), random circuits show no
detectable difference, and random circuits with 10 qubits lose by 2.18 [+0.90, +3.67].

## 14. Placement: SABRE's is better in SWAPs, and most of our routing advantage goes with it

**Both explanations of section 7 are true.**

1. **SABRE's placement is better for both routers.** It saves CANDOR 2.09 SWAPs [−2.62, −1.65] and SABRE 3.63 [−4.10, −3.18].
2. **Our routing advantage shrinks from it:** from −1.33 to +0.21 [−0.26, +0.76]. The interaction is +1.54 [+0.96, +2.11].

What is left from SABRE's placement depends on the family. On QAOA CANDOR still adds 1.26 fewer SWAPs [−1.70, −0.64]. On random
circuits it adds 0.80 more [+0.37, +1.26].

**So the honest form of the result is:** each from its own placement, SABRE adds 2.30 fewer SWAPs [+1.56, +3.19]. The figure used
until now, +0.90 [−0.03, +1.93], was read as "no detectable difference". It compared with SABRE's weaker `basic` heuristic, and on the
fresh set even that comparison favours SABRE (+1.21 [+0.46, +2.11]).

**Predicted success says the opposite.** Each from its own placement, CANDOR's is 0.135 higher [+0.1093, +0.1597], because SABRE does not look
at error rates when it places qubits. Starting from SABRE's placement costs CANDOR 0.124 [−0.1492, −0.0984]. This is a model value, computed from the same
error rates that CANDOR sees.

**Against the earlier decomposition** (layout about 65%, passes 25%, heuristic 10%, on 29 finished pairs): the order is confirmed and the shares are
not. Placement is again the largest part by far: it moves the comparison by 3.63 SWAPs. SABRE's heuristic is worth 1.09 here
against 0.21 there, because these sets include the larger circuits. The passes were not tested again. The "10%" stood for
SABRE's heuristic and not for routing in general.

## 15. Error data helps at placement much more than in the routing

**The claim is supported, in simulation.** Scoring placements by expected fidelity is the idea of Sivarajah et al. (t|ket⟩, [R28]) and, before them, of
Murali et al. [R7]. We only measure it here.

| Predicted success (ESP) | Development | Fresh |
|---|---:|---:|
| Error data in a scored placement, F − U | +0.1733 [+0.1549, +0.1892] | **+0.1634 [+0.1498, +0.1768]** |
| Error data in t\|ket⟩'s placement, T1 − T0 | +0.0331 [+0.0189, +0.0499] | +0.0685 [+0.0530, +0.0874] |
| Error data in the routing, β = 10 minus β = 0 | +0.0060 [+0.0038, +0.0085] | +0.0203 [+0.0142, +0.0264] |
| First minus third | +0.1673 [+0.1488, +0.1836] | +0.1431 [+0.1309, +0.1551] |
| Second minus third | +0.0272 [+0.0127, +0.0439] | +0.0481 [+0.0302, +0.0700] |

- **The scored placement beats the frozen one** by 0.144 in ESP [+0.1268, +0.1610] and 0.46 SWAPs [−0.72, −0.21]. The gain comes from the
  error data: the same candidates without it do no better than the frozen placement (−0.0190 [−0.0403, +0.0049]).
- **It would not close the gap to SABRE's placement in SWAPs,** which is 2.09.
- **t|ket⟩'s own placement points the same way,** with a smaller effect. On QAOA alone its lead over the routing effect is not resolved
  (+0.0040 [−0.0211, +0.0308]).
- **"Hardly helps in the routing" is too strong.** The routing effect is small but clearly above 0, and larger on the fresh calibrations.
- **What this does not show:** ESP uses the same error rates that the placement was scored with. Whether the gain exists on hardware is open.

**The frozen placement stays as it is.** This was fixed before the run. Adopting the scored placement is the owner's decision.

## 16. β = 10 holds on the fresh set

+0.0203 [+0.0142, +0.0264] in mean ESP over all 420 pairs, 234 / 113 / 73. The effect is 0.014 larger than on the development set
[+0.0078, +0.0208], so its size depends on the calibration. It costs 0.28 SWAPs [+0.17, +0.39], and β = 0 again finishes more
searches (266 against 243). Details: [`COST_FUNCTION_EXPERIMENT.md`](COST_FUNCTION_EXPERIMENT.md), section 14.

## 17. The expectations of section 10

| Expected | Found |
|---|---|
| Ahead at equal candidates, by about half of 1.31 | **Half right.** The size is as expected (0.72 and 0.68), but the interval contains 0 |
| No clear lead at equal time, possibly a loss | **Wrong.** CANDOR stays ahead. More trials bring SABRE almost nothing |
| QAOA ahead everywhere | Right, in every comparison of the summary |
| Gap between the sets below 0.5 SWAPs | Right: 0.02 |
| SABRE's placement helps both, our advantage shrinks | Right |
| β indistinguishable | **Wrong.** β = 10 is ahead in ESP on both sets |
| F − U above 0 | Right |

## 18. Reproduce

```
python scripts/fresh_set.py          # rewrites the seed list; git must show no change
python scripts/run_fairness.py routes --set development --workers 6
python scripts/run_fairness.py timing --set development          # three times, on an idle machine
python scripts/run_fairness.py equal-time --set development --workers 6
python scripts/analyse_fairness.py development fresh
python scripts/fairness_tables.py
python scripts/plot_fairness.py development fresh
```

The same run commands with `--set fresh` made the fresh results. `routes --set fresh` refuses to run while those exist. Times depend on the machine,
and with them the number of trials in the equal-time runs. That number is stored for every circuit. The laptop slept from 18:50 to 22:28 during the
routing of the fresh set. Routes do not depend on time, and the timing passes began afterwards and were not interrupted.
