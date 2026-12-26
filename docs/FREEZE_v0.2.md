# Freeze v0.2: the configuration of the paper

**Status: prepared on 26 December 2026, NOT TAGGED.** The tag is the owner's decision. Section 6 has the exact command.

All numbers here are simulation on synthetic calibration data.

## 1. The configuration

These are the defaults of `candor.route()`. They are stored as `FROZEN_V0_2` in `candor/pipeline.py`, and
`tests/test_fallback_policies.py` fails if a default moves away from them.

| Setting | Value | Why |
|---|---|---|
| Method | `A*-noise+comm` | Noise-weighted SWAP cost, commutation-relaxed order |
| Heuristic (`heuristic`) | `"hop"`: largest (distance − 1) over the gates that are ready | The tighter bounds are valid but bring nothing on top of the new fallback |
| Fallback selection (`handover`) | `"best-finish"`: complete the 100 open states with the most two-qubit gates done, keep the cheapest route | Best of five pre-registered rules ([`FALLBACK_EXPERIMENT.md`](FALLBACK_EXPERIMENT.md)) |
| k for that rule (`BEST_FINISH_K`) | 100 | Fixed before the run, no other value tried |
| `beta` | 10 | Chosen by a rule written before the run: +0.0060 [+0.0038, +0.0085] in ESP on the development set. The fresh set agrees (+0.0203 [+0.0142, +0.0264]). It costs 0.28 SWAPs there |
| `weight` | 1.0 | Above 1 the search loses its guarantee |
| `restrict_swaps` | `True` | Only SWAPs that touch a waiting gate are considered |
| `max_nodes` | 20,000 | The only bound on the search. No time limit |
| `placement`, `region` | `"greedy"`, `False` | Full 68-qubit device |

**Seeds.** The 212 development circuits and their seeds are in `results/expanded_matrix/seed_list.csv`, routed on
calibration seeds 0 and 1 of `heavy_hex(3, 3)`. The 212 fresh circuits are in `results/fresh_set/seed_list.csv`, routed on calibration seeds 2 and 3.
The scripts refuse to run if a circuit no longer matches its hash in those lists. Bootstrap seed: 20261222, 2,000 resamples. SABRE seed 42, 5 trials.

**Environment.** `requirements.lock.txt` on Python 3.12. The t|ket⟩ rows also need `pytket` 2.18.6, which is not in
the lock file.

## 2. Final headline numbers

**Quote these together or not at all.** Added SWAPs per circuit, CANDOR minus SABRE, mean [95% CI]. Negative favours CANDOR. The configuration was
fixed on the development set and then run once on the fresh test set. **The fresh column is the headline.**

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

Both routers, all from CANDOR's placement, fresh test set:

| CANDOR's placement for all | Pairs | vs SABRE: W / T / L | mean [95% CI] | vs t\|ket⟩: W / T / L | mean [95% CI] |
|---|:---:|:---:|:---:|:---:|:---:|
| All pairs | 420 | 214 / 136 / 70 | −1.33 [−2.09, −0.45] | 253 / 123 / 44 | −2.37 [−3.06, −1.57] |
| Search finished | 243 | 124 / 113 / 6 | −1.67 [−2.33, −0.93] | 132 / 109 / 2 | −1.98 [−2.72, −1.15] |
| Fallback | 177 | 90 / 23 / 64 | −0.86 [−2.22, +0.65] | 121 / 14 / 42 | −2.90 [−4.05, −1.64] |
| QAOA | 120 | 118 / 2 / 0 | −5.41 [−6.62, −4.56] | 118 / 1 / 1 | −5.94 [−7.21, −5.00] |
| Random | 296 | 92 / 134 / 70 | +0.35 [−0.05, +0.78] | 131 / 122 / 43 | −0.90 [−1.31, −0.52] |
| Random, 10 qubits | 60 | 8 / 27 / 25 | +2.18 [+0.90, +3.67] | 17 / 24 / 19 | +0.05 [−1.17, +1.25] |

Predicted success probability (ESP, a model value), all fresh pairs, same placement: **+0.0440 [+0.0326, +0.0540]** against SABRE and
**+0.0517 [+0.0398, +0.0632]** against t|ket⟩.

**What each number means:**

1. **Selection bias: −0.02 SWAPs [−1.18, +1.18].** The fallback rule, k and β were chosen on the development set. The fresh set shows the same lead. A bias
   of about 1 SWAP cannot be excluded. The fresh set has new seeds and calibrations, but 53 of its 60 QAOA graphs repeat a structure and the two QFT
   circuits repeat.
2. **Compute budget.** The lead needs the search of up to 20,000 states and at least 20 completed routes. CANDOR takes a median of 0.52 s per circuit and SABRE at
   5 trials 2.1 ms: a factor of 244, and 485 for the means. CANDOR is Python and SABRE is compiled.
3. **Equal time, equal candidates.** CANDOR is ahead when SABRE gets the same time for trials from the same placement. At 5 candidates each
   the lead is not resolved. The full effort grid is in [`FAIRNESS_TABLES.md`](FAIRNESS_TABLES.md), sections 4 and 5, and as a curve in
   `results/fairness/fresh_effort_curve.png`.
4. **Placement. Each from its own placement, SABRE is ahead by 2.30 SWAPs.** Against SABRE's weaker level-0 heuristic, the figure used before
   (+0.90 [−0.03, +1.93], and +2.62 [+1.98, +3.32] on random circuits), the fresh set gives +1.21 [+0.46, +2.11]. CANDOR's predicted success
   is higher from own placements (+0.1348 [+0.1093, +0.1597]), because its placement looks at error rates.
5. **QAOA carries the lead over SABRE.** Random circuits show no detectable difference, and with 10 qubits CANDOR loses.
6. **The search does not finish on 177 of 420 pairs.** Those routes have no A\* guarantee.
7. The improved fallback is engineering and is not described as new. Scoring placements by fidelity is not part of this configuration.

**Development set,** from `results/freeze_v0.2/headline.csv` and equal to `results/fairness/development_comparisons.csv`:

| Development set | Pairs | vs SABRE: W / T / L | mean [95% CI] | vs t\|ket⟩: W / T / L | mean [95% CI] |
|---|:---:|:---:|:---:|:---:|:---:|
| All pairs | 418 | 212 / 150 / 56 | −1.31 [−2.08, −0.41] | 252 / 139 / 27 | −2.45 [−3.16, −1.67] |
| Search finished | 252 | 121 / 130 / 1 | −1.69 [−2.47, −0.83] | 126 / 123 / 3 | −2.02 [−2.91, −1.01] |
| Fallback | 166 | 91 / 20 / 55 | −0.72 [−2.00, +0.70] | 126 / 16 / 24 | −3.10 [−4.15, −1.93] |
| QAOA | 120 | 117 / 3 / 0 | −5.11 [−5.89, −4.46] | 118 / 2 / 0 | −6.02 [−6.93, −5.31] |
| Random | 294 | 91 / 147 / 56 | +0.26 [−0.16, +0.71] | 130 / 137 / 27 | −0.99 [−1.38, −0.63] |
| Random, 10 qubits | 60 | 14 / 11 / 35 | +2.58 [+1.12, +4.17] | 31 / 15 / 14 | −0.50 [−1.57, +0.65] |

## 3. What was made with the earlier configuration

These files were made before 26 December 2026 with `handover="lowest-h"`. They are records and were not re-run. Their
scripts pass `BEFORE_V0_2` explicitly, so they still reproduce.

- `results/sabre_matrix/`, `results/week3/`, `results/expanded_matrix/`, `results/fallback_analysis/`: **their fallback
  rows show the older, weaker fallback.** Finished rows are identical in both configurations.
- `results/cost_function/` and `results/c1/`: same remark. β = 10 against β = 0 was repeated with the new
  fallback on both sets (`COST_FUNCTION_EXPERIMENT.md`, sections 13 and 14).
- `results/hardware/`: no measurement is affected. All six circuits ever sent to a device were finished searches. The
  planning file `plan_candidates.csv` has 19 rows with the older fallback, and none of them was sent.
- `results/optimality_check/`, `results/restriction_gap.csv`: not affected, they hold no fallback row.
- `results/results.csv` **was** regenerated in the frozen configuration. Four of its 84 rows changed, all of them
  fallback rows of QAOA-10.

## 4. Reproduction

Checked on 26 December 2026 with a fresh clone from GitHub at `b014897`, installed from `requirements.lock.txt`:

| Check | Result |
|---|---|
| Environment | 76 of 76 packages match the lock file |
| Tests | 607 passed and 1 skipped, plain and under `python -O`. The skip is the t\|ket⟩ test file (9 tests), because `pytket` is not in the lock file |
| `results/results.csv` | 84 of 84 rows, **0 differing cells** outside `runtime_s` and `mem_kb` |
| `results/run-manifest.txt` | Same settings, versions and row count. Only the time, the commit fields and the list of uncommitted files differ |

`reproduce.sh` took 14.5 minutes. In the working environment, which has `pytket`, all 616 tests pass, plain and under `-O`.

**`reproduce.sh` does not cover section 2.** The comparisons need `pytket` (`requirements-dev.txt`) and several hours. The commands are in
[`FAIRNESS_EXPERIMENTS.md`](FAIRNESS_EXPERIMENTS.md), section 18. They were not run from the clean clone. The development set was routed again for the
fairness checks and gave the same numbers as `python scripts/freeze_comparison.py`, on every row of the five published configurations.

## 5. Open decisions for the owner, before tagging

1. **The placement.** A placement scored by expected fidelity raises predicted success by 0.1444 [+0.1268, +0.1610] and saves 0.46 SWAPs [−0.72, −0.21]
   (`FAIRNESS_EXPERIMENTS.md`, section 15). It is not in this freeze. Adopting it would change every number in section 2 and the prepared hardware
   series, and would need another fresh test set. The idea is t|ket⟩'s and Murali et al.'s.
2. **The date.** `docs/FUTURE_CHANGES.md` plans the freeze for 4 January 2027 under the name `v0.1-results`. This would
   be the first results tag, and it would use the name `v0.2-results`.

β is no longer open. The rule decided it.

## 6. The tag command

**Not run.** To freeze, the owner runs this on the tip of `experiments`:

```
git tag -a v0.2-results experiments -m "Frozen configuration v0.2: hop heuristic, best-finish hand-over (k=100), beta 10, 20000 states"
```

and then publishes it with:

```
git push origin v0.2-results
```

`scripts/hw3_run.py` refuses to submit a hardware job until this tag exists and while `candor/` differs from it.
