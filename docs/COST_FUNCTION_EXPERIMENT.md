# Does a noise-weighted SWAP cost help? A pre-registered test

**Sections 1 to 6 were written and committed on 25 December 2026, before any run. Results are added below
them and do not change them.** Everything here is simulation on synthetic calibration data.

> **Update, 25 December 2026. Section 2 is out of date.** It was written before anyone here had read the t|ket⟩
> paper. Section 7 has since been read in full, and our understanding of it was right. What the paper says is in
> section 11 and in [R28] of `docs/REFERENCES.md`. Section 2 is left as it was, because it records what was known
> when the test was fixed.

## 1. The question

CANDOR prices a SWAP at 1 + β × (error of the coupler it uses), with β = 10. The alternative is to price every
SWAP at 1, which is β = 0 and simply minimises SWAPs. Does the noise-weighted cost give routes with a higher
estimated success probability?

## 2. The outside claim, and how we know it

We believe that Sivarajah et al. (the t|ket⟩ paper, Quantum Science and Technology 2020, section 7.2) report
trying a SWAP heuristic based on fidelity and finding that plain SWAP minimisation was generally better.

**This is second-hand. Nobody on this project has read that section.** We do not know which metric, devices or
circuits they used, and we do not quote them. Any comparison with their claim below is a comparison with our
understanding of it.

## 3. What is compared

| | Noise-weighted | SWAPs only |
|---|---|---|
| β | 10 | 0 |
| Registry entry | `A*-noise+comm` | `A*-hop+comm` |
| Data | `results/expanded_matrix/config_qroute.csv`, already run | `results/cost_function/config_beta0.csv`, new |

Everything else is the same: search, heuristic, restricted SWAP candidates, commutation-aware dependency
graph, 20,000-state budget, greedy fallback, starting placement, circuits and seeds. The placement does look at
error rates, so **both sides start from a noise-aware placement**. The test is about the routing cost only.

`A*-hop+comm` was checked to be β = 0 exactly: on 26 circuit-device pairs it returned the same route, gate by
gate, as `A*-noise+comm` run with β = 0, and the placement matched the β = 10 one every time.

**Sample.** The 212 circuits of `results/expanded_matrix/seed_list.csv` on two calibration samples: 424 rows,
418 with at least one two-qubit gate.

**Three-way comparison.** The same two configurations against t|ket⟩ (`TKET-swap`, configuration (t), from
CANDOR's placement, bridges off). The t|ket⟩ rows already exist, and their placement is identical to CANDOR's
on all 424 rows.

## 4. What we already know

This is not a blind test, and the reader should know what had been seen:

- The β = 10 and t|ket⟩ results on all 212 circuits (`docs/EXPANDED_SAMPLE.md`).
- β = 0 on the original 34 circuits. On the 29 pairs where both searches finished, the SWAP counts were equal on
  28. The success probabilities of the two had not been compared directly in any document.
- **β = 0 on the other 178 circuits has never been run.** 58 of the 60 QAOA circuits are among them.

One thing follows from the method and is not a finding: where both searches finish, β = 0 cannot use more SWAPs
than β = 10, because each search returns the cheapest route it can reach under its own cost.

The metric also leans towards β = 10. Predicted success is computed from the same error rates that β = 10 is
allowed to see. **A gain would therefore be a gain under the model, not evidence about hardware. No gain, even
here, would be strong evidence against the cost.**

## 5. Metrics and reporting

- **Primary metric:** estimated success probability (ESP), as β = 10 minus β = 0 on the same row.
- **Secondary:** SWAPs added, and depth.
- **For each:** median difference with a 95% interval, mean difference with a 95% interval, and win / tie / loss.
- **Intervals:** cluster bootstrap, 2,000 resamples, seed 20261222, once over circuits and once over distinct
  problems (QAOA has 16 distinct graphs). Where they disagree about zero, the wider one is quoted.
- **Row classes, always separate:** both searches finished; both fell back to greedy; only β = 10 finished; only
  β = 0 finished. In the three-way comparison, t|ket⟩ has no such class, so rows are split by whether that
  CANDOR configuration finished.
- **Families, always separate:** QAOA is the primary family. Random and QFT are reported beside it, then all
  together.

## 6. Criteria, fixed before the run

**The primary test is one number:** the median ESP difference on **QAOA rows where both searches finished**.

| Outcome | Rule | How it will be reported |
|---|---|---|
| **The noise-weighted cost helps** | Median above 0, and both intervals exclude 0 | Does not support the claim in section 2, under our metric |
| **It hurts** | Median below 0, and both intervals exclude 0 | Reproduces the claim |
| **No detectable benefit** | Anything else | Reproduces the claim, as "no benefit" and not as "worse" |

- Success means the first outcome. Failure means either of the other two.
- The result for the other families and row classes is reported beside the primary one, whatever it says. If
  they disagree with it, the headline has to say so.
- **A result in either direction is reportable.** If the cost does not help, that is an independent reproduction
  of the reported finding and is written up as one.
- Nothing is re-run with another β, budget, seed or metric after the result is seen.

---

# Results, 25 December 2026

The pre-registration is commit `29b5a12`. The β = 0 run started after it. 424 rows, no errors, every route
verified, same placement as the other two configurations on every row. All of it is simulation.

## 7. Verdict

**By the rule fixed in section 6, the noise-weighted cost helps. The gain is very small, and it does not carry
over to all circuits.**

- **Primary test** (QAOA, both searches finished, 77 pairs, 10 distinct graphs): median ESP difference
  **+0.0019** [+0.0007, +0.0039], 48 wins / 11 ties / 18 losses. Both intervals exclude 0. The median ESP is
  about 0.59, so this is about 0.2 percentage points.
- **All QAOA rows** (120 pairs): median +0.0003 [−0.0059, +0.0022], mean **−0.0057** [−0.0210, +0.0048]. No
  detectable benefit.
- **The price is completion.** β = 0 finished **21 more searches** (273 against 252 of 418) and lost none. On
  those 21 rows its ESP is higher by 0.110 on average [+0.047, +0.207].

So the cost improves a route slightly when the search can afford it, and makes the search fail more often.
Under a fixed budget the two effects cancel or worse.

## 8. β = 10 against β = 0

ESP difference, positive is better for β = 10. The wider of the two intervals is shown.

| Family | Rows | Pairs | Win / tie / loss | Median | Mean |
|---|---|---|---|---|---|
| **QAOA** | **Both finished** | 77 | 48 / 11 / 18 | **+0.0019 [+0.0007, +0.0039]** | +0.0065 [+0.0024, +0.0140] |
| QAOA | Both fell back | 29 | 8 / 0 / 21 | −0.0435 [−0.0777, −0.0179] | −0.0295 [−0.0640, +0.0038] |
| QAOA | Only β = 0 finished | 14 | 5 / 0 / 9 | −0.0200 [−0.0364, +0.0021] | −0.0233 [−0.0388, −0.0082] |
| QAOA | All | 120 | 61 / 11 / 48 | +0.0003 [−0.0059, +0.0022] | −0.0057 [−0.0210, +0.0048] |
| Random | Both finished | 171 | 62 / 100 / 9 | 0 [0, 0] | +0.0059 [+0.0035, +0.0089] |
| Random | Both fell back | 116 | 56 / 0 / 60 | −0.0004 [−0.0084, +0.0098] | −0.0046 [−0.0200, +0.0095] |
| Random | Only β = 0 finished | 7 | 0 / 0 / 7 | −0.3790 [−0.4447, −0.0832] | −0.2833 [−0.3975, −0.1482] |
| Random | All | 294 | 118 / 100 / 76 | 0 [0, 0] | −0.0052 [−0.0140, +0.0028] |
| QFT | Both finished | 4 | 3 / 1 / 0 | +0.0061 [+0.0033, +0.0100] | +0.0066 [+0.0033, +0.0100] |
| All | Both finished | 252 | 113 / 112 / 27 | 0 [0, +0.0007] | +0.0061 [+0.0038, +0.0089] |
| **All** | **All** | 418 | 182 / 112 / 124 | 0 [0, 0] | −0.0052 [−0.0122, +0.0014] |

There is no row where only β = 10 finished. No QFT search fell back.

SWAPs and depth, β = 10 minus β = 0. Positive is worse for β = 10.

| Family | Rows | SWAPs: win / tie / loss | mean | Depth: win / tie / loss | mean |
|---|---|---|---|---|---|
| QAOA | Both finished | 0 / 76 / 1 | +0.01 [0, +0.06] | 13 / 28 / 36 | +0.64 [+0.28, +0.96] |
| QAOA | All | 6 / 83 / 31 | +0.88 [+0.25, +1.84] | 24 / 36 / 60 | +1.11 [+0.64, +1.78] |
| Random | Both finished | 0 / 167 / 4 | +0.02 [+0.01, +0.05] | 23 / 123 / 25 | +0.02 [−0.29, +0.35] |
| Random | All | 52 / 173 / 69 | +0.72 [0.00, +1.50] | 79 / 130 / 85 | −0.11 [−0.98, +0.74] |
| All | All | 58 / 260 / 100 | **+0.76** [+0.22, +1.35] | 104 / 167 / 147 | +0.28 [−0.39, +0.91] |

- **Where both finish, the gain comes from choosing better couplers, not from fewer SWAPs.** The SWAP counts are
  equal on 247 of 252 rows. The cost breaks ties between routes of the same length.
- On QAOA those routes are slightly deeper. The ESP used here does not price depth or idle time.

## 9. Why the search fails more often

Finished searches, of 418:

| | β = 10 | β = 0 | Change |
|---|---|---|---|
| All | 252 | 273 | +5.0 points [+2.5, +7.9] |
| QAOA, 10 qubits | 17 of 60 | 31 of 60 | +23.3 points [+10.0, +36.7] |
| Random | 171 of 294 | 178 of 294 | +2.4 points [+0.7, +4.1] |

On QAOA rows where both finish, β = 0 expands a quarter as many states (median ratio 0.25). The likely reason is
the heuristic: it counts each remaining SWAP as 1, which is exact at β = 0 and an underestimate at β = 10, where
a typical SWAP costs about 1.11. Equal-length routes also stop being ties, so more of them have to be ruled out.
A tighter device-wide bound recovers only 3 of those 21 searches (`docs/C1_RESULT.md`).

## 10. Three-way comparison with t|ket⟩, same placement

Differences are CANDOR minus t|ket⟩, all rows of each family.

| Family | β | ESP: win / tie / loss | mean ESP difference | mean SWAP difference |
|---|---|---|---|---|
| QAOA | 10 | 111 / 0 / 9 | +0.085 [+0.066, +0.096] | −4.73 [−5.41, −3.68] |
| QAOA | **0** | 109 / 0 / 11 | **+0.091** [+0.075, +0.102] | **−5.61** [−6.55, −4.65] |
| Random | 10 | 96 / 78 / 120 | −0.030 [−0.041, −0.019] | +5.56 [+4.31, +6.82] |
| Random | **0** | 87 / 69 / 138 | **−0.025** [−0.035, −0.016] | **+4.84** [+3.61, +6.07] |
| All | 10 | 211 / 78 / 129 | +0.003 [−0.017, +0.022] | +2.53 [+0.87, +4.43] |
| All | **0** | 200 / 69 / 149 | **+0.009** [−0.011, +0.026] | **+1.77** [+0.13, +3.66] |

**CANDOR's advantage over t|ket⟩ on QAOA does not come from the noise-weighted cost.** With the cost switched
off it is the same size or slightly larger. The two configurations share everything else, so the advantage has
to come from the rest: the search, the commutation-aware dependency graph, or both. This experiment does not
separate those two.

## 11. What this says about the reported t|ket⟩ finding

- **On the primary test it does not reproduce the claim.** Where both searches finish, the noise-weighted cost
  gives a slightly higher predicted success.
- **Over all rows it corroborates the claim.** There is no detectable gain in predicted success, and SWAP
  minimisation adds 0.76 fewer SWAPs and finishes 21 more searches.
- Both statements belong in any summary. Quoting only the first would hide the cost, and quoting only the second
  would hide the pre-registered result.

**What they report (Sivarajah et al., section 7.2, [R28]).** They scored candidate SWAPs by the noise estimated to
accumulate while realising the interactions of the first slice. The score could not reliably tell when leaving the
minimum SWAP count would improve fidelity, and minimising SWAPs generally gave better results.

**What this experiment adds:**

- **An independent method.** Theirs is a heuristic that looks one SWAP ahead. Ours is an A\* search that, where it
  finishes, returns the cheapest route under the noise cost. The limited benefit is therefore not only a weakness
  of local scoring.
- **Numbers.** They give no data for the finding. Here the effect has a size and an interval: −0.0052
  [−0.0122, +0.0014] mean ESP over all rows, and +0.0019 [+0.0007, +0.0039] median ESP at best.
- **An explanation that fits both.** When the search can afford it, the noise cost mostly picks between routes of
  equal length. That gain is real under the model and very small.

The settings differ: their devices, circuits and metric for this finding are not stated, and ours is a simulation.

They also report that noise-aware **placement** did help on a real device (section 9.2.4). That does not conflict
with this result, because both of our configurations start from a noise-aware placement.

## 12. Limits

- The metric uses the same error rates that β = 10 sees. The primary gain is therefore a gain under the model.
  Section 4 said so before the run. The missing gain over all rows is the stronger evidence of the two.
- Both sides use a noise-aware placement. The result is about the routing cost, not about noise-awareness as a
  whole.
- One β, one budget and two synthetic calibration samples. β was not tuned and nothing was re-run.
- The primary test has 10 distinct QAOA graphs. Leaving out the circuits β = 0 had already seen changes little:
  +0.0013 [+0.0006, +0.0037] on 75 pairs.

Data: `results/cost_function/` (`config_beta0.csv`, `comparisons.csv`, `completion.csv`). Reproduce with
`python scripts/run_search_variants.py beta0` and `python scripts/analyse_cost_function.py`.

---

## 13. Second run, with the new fallback (26 December 2026)

*Added below the first run, which is unchanged. The rule for this run was committed in `1169278`, before it was made
(`docs/FAIRNESS_EXPERIMENTS.md`, section 9).*

**Why it was repeated.** The first run used the old fallback, which finished a route from one poor state. On those rows β = 10 lost
−0.0223 [−0.0381, −0.0068] in mean ESP, and that carried the verdict over all rows. The fallback was replaced on 26 December
(D-72), so the comparison had to be made again on the router that will be frozen.

**The rule.** The mean ESP difference, β = 10 minus β = 0, over all 418 pairs of the development set. Interval above 0: keep 10.
Below 0: freeze 0. Containing 0: keep 10 and call it immaterial.

**The result: +0.0060 [+0.0038, +0.0085]. β stays 10.** The sign over all rows changed from the first run (−0.0052
[−0.0122, +0.0014]). The fallback made the difference, not the cost: on rows where the search finishes, both runs are identical.
We had expected no detectable difference. That was wrong.

| Rows | Pairs | ESP, median difference | ESP, mean difference | ESP W / T / L | SWAPs, mean | Depth, mean |
|---|---:|---:|---:|---:|---:|---:|
| **All** | 418 | 0.0000 [0.0000, +0.0005] | **+0.0060 [+0.0038, +0.0085]** | 192 / 149 / 77 | +0.17 [+0.09, +0.28] | +0.49 [+0.08, +0.87] |
| Search finished | 252 | 0.0000 [0.0000, +0.0007] | +0.0061 [+0.0038, +0.0089] | 113 / 112 / 27 | +0.02 [0.00, +0.04] | +0.26 [−0.03, +0.51] |
| Fallback | 166 | 0.0000 [0.0000, +0.0026] | +0.0059 [+0.0017, +0.0106] | 79 / 37 / 50 | +0.40 [+0.21, +0.64] | +0.84 [−0.07, +1.74] |
| QAOA | 120 | +0.0008 [0.0000, +0.0024] | +0.0047 [+0.0001, +0.0109] | 66 / 17 / 37 | +0.19 [+0.06, +0.41] | +0.77 [+0.38, +1.12] |
| Random | 294 | 0.0000 [0.0000, 0.0000] | +0.0065 [+0.0040, +0.0090] | 123 / 131 / 40 | +0.16 [+0.06, +0.30] | +0.34 [−0.19, +0.89] |

Row classes are fixed by the search at β = 10. QFT has 4 pairs and is only in the total.

**Does β = 0 still finish more searches? Yes, exactly as before:** 273 of 418 against 252. It finishes 21 that β = 10 does not, and
β = 10 finishes none that β = 0 does not. The fallback runs after the search and cannot change this.

**How to read it.** The noise term gains 0.6 percentage points of predicted success and costs 0.17 SWAPs and half a layer of
depth. The median pair gains nothing. The metric uses the same error rates that β = 10 sees (section 12), so this is a gain under the
model, in simulation. Against SABRE, β = 0 gives a slightly larger SWAP lead (−1.48 [−2.23, −0.60] against −1.31 [−2.08, −0.41]) and
a smaller lead in predicted success (+0.0317 against +0.0377).

The choice was made on the development set. The fresh test set shows whether it holds, and cannot change it.

Data: `results/fairness/development_candor.csv` and `development_comparisons.csv`. Reproduce with
`python scripts/run_fairness.py routes --set development --arms beta` and `python scripts/analyse_fairness.py development`.

## 14. The same comparison on the fresh test set (26 December 2026)

*Added below section 13, which is unchanged. This run confirms or contradicts the choice and cannot change it.*

**It holds: +0.0203 [+0.0142, +0.0264]** in mean ESP over all 420 pairs of the fresh set (new seeds, calibrations 2 and 3).

| Rows | Pairs | ESP, median difference | ESP, mean difference | ESP W / T / L | SWAPs, mean | Depth, mean |
|---|---:|---:|---:|---:|---:|---:|
| **All** | 420 | +0.0010 [0.0000, +0.0031] | **+0.0203 [+0.0142, +0.0264]** | 234 / 113 / 73 | +0.28 [+0.17, +0.39] | +0.63 [+0.22, +1.04] |
| Search finished | 243 | +0.0003 [0.0000, +0.0031] | +0.0253 [+0.0179, +0.0323] | 128 / 91 / 24 | +0.05 [+0.02, +0.08] | +0.23 [−0.09, +0.57] |
| Fallback | 177 | +0.0020 [+0.0004, +0.0045] | +0.0135 [+0.0064, +0.0210] | 106 / 22 / 49 | +0.59 [+0.37, +0.84] | +1.19 [+0.40, +2.06] |
| QAOA | 120 | +0.0042 [0.0000, +0.0206] | +0.0266 [+0.0089, +0.0388] | 77 / 9 / 34 | +0.32 [+0.14, +0.59] | +0.49 [+0.13, +0.87] |
| Random | 296 | +0.0002 [0.0000, +0.0015] | +0.0179 [+0.0125, +0.0234] | 154 / 103 / 39 | +0.26 [+0.14, +0.40] | +0.66 [+0.14, +1.19] |

- **The effect is larger than on the development set** by 0.0143 [+0.0078, +0.0208]. Its size depends on the calibration, so neither number should be
  quoted as *the* gain.
- **It is paid for in SWAPs and depth,** and the median pair still gains almost nothing.
- **β = 0 again finishes more searches:** 266 against 243 of 420. Against SABRE it has the larger SWAP lead (−1.61 [−2.37, −0.72] against −1.33
  [−2.09, −0.45]) and the smaller lead in predicted success (+0.0237 against +0.0440).
- **Compared with placement** the effect is small: error data in a scored placement brings +0.1634
  ([`FAIRNESS_EXPERIMENTS.md`](FAIRNESS_EXPERIMENTS.md), section 15).

Data: `results/fairness/fresh_candor.csv` and `fresh_comparisons.csv`.
