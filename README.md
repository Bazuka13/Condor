<div align="center">

# ⚛️ CANDOR: Noise-Adaptive & Commutativity-Aware A\* Qubit Routing Engine

**A high-performance quantum circuit compilation framework that resolves physical coupling constraints on NISQ superconducting quantum processors via calibration-weighted heuristic search and quantum gate commutation analysis.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://python.org)
[![Qiskit](https://img.shields.io/badge/Qiskit-2.6.1-6929C4?logo=ibm&logoColor=white)](https://qiskit.org)
[![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io)
[![Tests](https://img.shields.io/badge/Tests-663%20passing-10B981?logo=pytest&logoColor=white)](tests/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Author](https://img.shields.io/badge/Author-Samarth-8B5CF6)](https://github.com/Bazuka13)

</div>

---

## 📑 Table of Contents

1. [Overview & Motivation](#-overview--motivation)
2. [Mechanisms, and what is prior art](#-mechanisms-and-what-is-prior-art)
3. [Architecture Overview](#-architecture-overview)
4. [Theoretical Foundations & Mathematical Formulations](#-theoretical-foundations--mathematical-formulations)
   - [State-Space Formulation](#state-space-formulation)
   - [Noise-Weighted Step Cost Model](#noise-weighted-step-cost-model)
   - [Admissible & Consistent Heuristic](#admissible--consistent-heuristic)
   - [Commutativity-Aware Dependency DAG](#commutativity-aware-dependency-dag)
5. [Algorithms Implemented](#-algorithms-implemented)
6. [Supported Hardware Topologies](#-supported-hardware-topologies)
7. [**Headline Comparison: CANDOR vs SABRE**](#-headline-comparison-candor-vs-sabre-current-protocol) ← **the only current results**
   - [SWAPs inserted](#swaps-inserted-lower-is-better)
   - [Circuit depth and ESP](#circuit-depth-and-esp)
   - [What the numbers support, and what they do not](#what-the-numbers-support-and-what-they-do-not)
8. [Why the Two Mechanisms Might Help, and Where They Do Not](#-why-the-two-mechanisms-might-help-and-where-they-do-not)
   - [Where Commutativity Yields Better Depth](#where-commutativity-optimizations-yield-better-circuit-depth)
   - [Where Noise-Awareness Lowers Error Rates](#where-noise-aware-optimizations-yield-lower-error-rates-higher-esp)
   - [CANDOR's Randomized Trial Baseline](#candors-randomized-trial-baseline)
9. [Project Directory Structure](#-project-directory-structure)
10. [Quickstart & Usage Guide](#-quickstart--usage-guide)
    - [Installation](#installation)
    - [Reproducing the Results](#reproducing-the-results)
    - [Python API Usage](#python-api-usage)
    - [Running Batch Benchmarks](#running-batch-benchmarks)
    - [Launching the Dashboard](#launching-the-dashboard)
    - [Running the Test Suite](#running-the-test-suite)
11. [**Provenance: superseded pilot results**](#-provenance-superseded-pilot-results-do-not-cite) ← **withdrawn claims live here**
12. [Scientific Literature & References](#-scientific-literature--references)
13. [Use of AI development tools](#-use-of-ai-development-tools)
14. [Author & License](#-author--license)

---

## 🌌 Overview & Motivation

In modern **Noisy Intermediate-Scale Quantum (NISQ)** computing, physical superconducting processors (such as IBM Quantum Eagle and Heron devices) arrange transmon qubits in sparse, planar planar coupling graphs (e.g., heavy-hexagonal lattices). Two-qubit entangling gates (such as `CNOT` or `CZ`) can **only** execute between physical qubits connected by a direct physical coupler.

When an abstract quantum algorithm specifies an entangling operation between two distant logical qubits, a **quantum compiler** must insert a sequence of **SWAP gates** along a physical routing path to permute the qubit states until they reside on adjacent hardware vertices.

```
       Ideal Circuit                  Target Coupler Graph             Physical Routed Circuit
  q0: ──■───────────────         P0 ── P1 ── P2 ── P3         P0: ──X──■───────────────
        │                                                           │  │
  q1: ──┼───────────────     (No direct link P0 ⟷ P3)         P1: ──X──┼───────────────
        │                                                              │
  q2: ──■───────────────                                      P2: ─────■───────────────
```

### The Problem with Conventional Compilers

1. **Heavy Gate Overhead:** Each inserted SWAP gate decomposes into **three physical CNOT gates** ($SWAP(a, b) = CX(a, b) \cdot CX(b, a) \cdot CX(a, b)$).
2. **Calibration Blindness:** Couplers on real quantum processors have non-uniform error rates (below $0.5\%$ to above $5\%$ on the Brisbane snapshot). Distance-only routers frequently route through defective "hot" couplers, destroying coherence.
3. **Rigid Dependency Constraints:** Standard compilers treat circuits as strict sequential sequences, ignoring that quantum gates often commute algebraically ($[A, B] = 0$) and can be executed out-of-order whenever intermediate qubits become adjacent.

**CANDOR** combines three mechanisms against these three limitations: **calibration-aware cost modeling**, **algebraic commutation relaxation**, and **admissible A\* heuristic search**. None of the three is new; the next section says whose work each comes from. What this project contributes is a measurement of when the combination helps, under a protocol where the comparison is fair and every number traces to a committed file.

---

## 💡 Mechanisms, and what is prior art

- **🛡️ Noise-Adaptive Step Costs (prior art).** A log-fidelity routing cost is established prior art
  (Murali et al., ASPLOS 2019), and Sadlier & Humble (2019) route to minimise the error of data
  movement. QSteed places a product-of-fidelities cost inside SABRE's routing search and runs on
  hardware. Our cost is of the same family. It prices each
  SWAP by the two-qubit error rate of the coupler it uses, $c(u, v) = 1 + \beta \cdot \varepsilon(u, v)$, steering routes through higher-fidelity couplers. On the reference device $\varepsilon$ is **generated, not measured** (see [Supported Hardware Topologies](#-supported-hardware-topologies)); only the Brisbane snapshot carries measured calibration data, and no result in this README comes from hardware.
- **🔄 Commutativity-Aware Dependency DAG (prior art).** We adopt the search formulation of Itoko
  et al. (Integration, 2020), which searches over (layout, blocking-gate set) with a
  commutation-relaxed dependency graph, and extend it with a noise-weighted step cost. The
  implementation identifies commuting operators (Z-basis diagonal gates like $R_{ZZ}, CZ, CP$, X-basis flips, and CX control-target independence) to unlock early gate execution, expanding the search frontier. Measured effect on SWAP count is in [the headline comparison](#-headline-comparison-candor-vs-sabre-current-protocol).
- **📐 Admissible & Consistent Heuristic (prior art).** A lower bound on remaining SWAP distance.
  The same bound is prior art: Zulehner, Paler & Wille (2019) describe a discarded baseline layer
  heuristic of $\max(|p| - 1) \cdot 7$ over the layer, which is this bound scaled by their 7-operation
  SWAP cost, and TOQM (Zhang et al., ASPLOS 2021) publishes an admissible max-over-remaining-gates
  heuristic with an optimality proof, for circuit time in cycles rather than SWAP count. The argument that it is admissible here is written out in
  [`docs/ADMISSIBILITY.md`](docs/ADMISSIBILITY.md). In a check at 5 to 7 qubits, with noise weighting
  off (β = 0) and a fixed initial layout, the search matched an exact reference on 90 of 90 comparisons
  ([`docs/OPTIMALITY_CHECK.md`](docs/OPTIMALITY_CHECK.md)). The search is **admissible with respect to
  our cost model, over the SWAP-only action space, at weight 1.0 with unrestricted candidates**.
  **This does not establish cost-minimal routing.** A\* returns a least-cost solution only *within* the model it searches: a fixed initial placement, the relaxed commutation DAG, and the frontier-restricted SWAP action set. The restriction gap against unrestricted search is **measured on small devices only**: 0 extra SWAPs on 200 of 200 instances of 5 to 9 qubits (`results/restriction_gap.csv`). It remains **partially open for the 68-qubit device**, where the restriction prunes much harder and no exact comparison is tractable (`K-13`). Budget-exhausted runs fall back to greedy and carry no guarantee at all.
- **🧯 Bounded greedy fallback (not a contribution).** A bounded fallback is standard practice in this
  literature — FIDLS, HAIL, TANGO and Duostra use one, and TOQM ships an approximate mode. CANDOR's exists so the router
  terminates on instances its budget cannot search, not as a contribution. It completes the 100 most advanced
  open states greedily and keeps the cheapest route, a rule picked in a
  [pre-registered test](docs/FALLBACK_EXPERIMENT.md). Every fallback row is
  flagged and excluded from every claim about A\* behaviour.

---

## 🏛️ Architecture Overview

The CANDOR compilation pipeline operates in six decoupled phases:

<div align="center">

![CANDOR Architecture Flowchart](assets/architecture_flowchart.png)

</div>

### Compilation Workflow
1. **Input Specifications:** Ingests logical quantum circuits (OpenQASM 2.0/3.0 or algorithmic benchmark generators) and hardware processor profiles.
2. **Graph & DAG Modeling:** Decomposes multi-qubit gates, extracts commutativity groups, builds the dependency DAG, and extracts the lowest-noise connected sub-region.
3. **Initial Qubit Placement:** Embeds logical qubits onto physical hardware using interaction-graph greedy heuristic or direct trivial mapping.
4. **Core A\* Search Engine:** Navigates the discrete permutation state space using priority queues, frontier-restricted candidate pruning, and atomic settle phases.
5. **Verification & Output:** Assembles the physical gate schedule, mathematically verifies unitary matrix equivalence ($U_{\text{routed}} \equiv U_{\text{original}}$), and exports OpenQASM code.
6. **Interactive GUI & Analytics:** Renders step-by-step vector hardware playback, live convergence curves, and side-by-side benchmark comparisons.

---

## 📐 Theoretical Foundations & Mathematical Formulations

### State-Space Formulation

The qubit routing problem is formulated as a discrete state-space search:

- **State Representation:**
  $$s = (\pi, G_{\text{rem}})$$
  where $\pi: L \to V_P$ is an injective mapping assigning each logical qubit $q \in L$ to a unique physical qubit $p \in V_P$, and $G_{\text{rem}} \subseteq G$ is the set of unexecuted quantum gates in the dependency DAG.

- **Initial State:**
  $$s_0 = (\pi_0, G_{\text{all}})$$
  derived from greedy interaction-graph placement $\pi_0$ followed by an initial zero-cost gate settle pass.

- **Actions:**
  $$\text{Action} = \text{SWAP}(u, v) \quad \text{where } (u, v) \in E_P$$
  swaps the logical qubits resident at physical nodes $u$ and $v$.

- **Goal Condition:**
  $$\text{IsGoal}(s) \iff G_{\text{rem}} = \emptyset$$

---

### Noise-Weighted Step Cost Model

To route around noisy physical couplers, each inserted SWAP on coupler $(u, v)$ is assigned a calibration-dependent cost:

$$c(s, \text{SWAP}(u, v), s') = 1 + \beta \cdot \varepsilon(u, v)$$

- $\varepsilon(u, v) \in [0, 1)$ is the physical two-qubit CNOT calibration error rate of the coupler.
- $\beta \ge 0$ is the noise penalty factor. When $\beta = 0$, the router minimizes raw distance; when $\beta > 0$, the router actively penalizes noisy hardware links.

---

### Admissible & Consistent Heuristic

CANDOR guides A\* search using the heuristic evaluation function:

$$f(n) = g(n) + w \cdot h(n)$$

where $g(n)$ is the accumulated noise cost and $h(n)$ is defined as:

$$h(s) = \max_{g = (q_a, q_b) \in \text{Ready}(s)} \max\left( \text{dist}_H(\pi(q_a), \pi(q_b)) - 1, \; 0 \right)$$

where $\text{dist}_H(u, v)$ is the shortest path distance on the hardware coupling graph $H$.

#### Mathematical Proof of Admissibility ($h(n) \le h^*(n)$)
1. Any two-qubit gate $g$ can only execute when its operands are adjacent ($\text{dist}_H = 1$).
2. A single SWAP operation exchanges two physical qubits and can decrease the distance between any pair of logical qubits by at most $1$.
3. Therefore, bringing operands at distance $d$ into adjacency requires at least $d - 1$ physical SWAPs.
4. Since every SWAP costs $c \ge 1.0$ (because $\beta \ge 0$ and $\varepsilon \ge 0$), the true remaining cost satisfies $h^*(n) \ge d - 1$.
5. Taking the maximum across all ready gates establishes that $h(n) \le h^*(n)$. $\blacksquare$

#### Mathematical Proof of Consistency / Monotonicity ($h(n) \le c(n, a, n') + h(n')$)
1. For any transition from state $n$ to $n'$ via action $\text{SWAP}(u, v)$ with cost $c \ge 1$:
   - If the farthest gate's distance decreases by $1$, then $h(n') \ge h(n) - 1 \implies h(n) \le h(n') + 1 \le h(n') + c$.
   - If the farthest gate executes during the transition, its prior distance was $\le 2$, so $h(n) \le 1 \le c \le h(n') + c$.
   - If the farthest gate's distance is unchanged, $h(n) = h(n') \le h(n') + c$.
2. In all cases, the triangle inequality holds. Therefore, $h(n)$ is monotonic (consistent), guaranteeing that $A^*$ never reopens closed states. $\blacksquare$

---

### Commutativity-Aware Dependency DAG

We adopt the search formulation of Itoko et al. (Integration, 2020), which searches over (layout,
blocking-gate set) with a commutation-relaxed dependency graph, and extend it with a noise-weighted
step cost. Standard compilers enforce sequential dependencies based solely on qubit indices; CANDOR
relaxes these constraints using algebraic commutation theorems:

<div align="center">

| Commutation Rule | Mathematical Property | Algorithmic Benefit |
|---|---|---|
| **Z-Basis Diagonal** | $[R_{ZZ}(\gamma), CZ] = 0, \; [CZ, CZ] = 0, \; [P(\lambda), CZ] = 0$ | Entangling gates in QAOA and Phase Estimation can execute out-of-order. |
| **X-Basis Transverse** | $[R_X(\beta), X] = 0, \; [SX, X] = 0$ | Single-qubit mixer rotations commute across identical Pauli axes. |
| **Control-Target Independence** | $[CX(c, t), R_Z(c)] = 0, \; [CX(c, t), R_X(t)] = 0$ | Rotations on control/target qubits bypass CNOTs without conflict. |

</div>

<div align="center">

![Hardware Topology & Error Heatmap](assets/hardware_topology.png)

</div>

---

## 🔬 Algorithms Implemented

| Method Identifier | Search Paradigm | Noise-Aware? | Commutative? | Description |
|---|---|:---:|:---:|---|
| **`A*-noise+comm`** *(Proposed)* | Informed A\* | ✅ Yes | ✅ Yes | Full algorithm with calibration-weighted step costs and commutativity DAG relaxation. |
| **`A*-noise`** *(Ablation)* | Informed A\* | ✅ Yes | ❌ No | Noise-aware step costs under strict sequential program order. |
| **`A*-hop+comm`** *(Ablation)* | Informed A\* | ❌ No | ✅ Yes | Commutation only: unit-cost SWAPs with the relaxed dependency DAG. |
| **`A*-hop`** *(Ablation)* | Informed A\* | ❌ No | ❌ No | Classic unit-cost A\* minimizing raw SWAP distance under strict order. |
| **`Greedy`** *(Baseline)* | Heuristic Local | ❌ No | ❌ No | Fast $O(n)$ router moving nearest ready gates; susceptible to topological thrashing. |
| **`BFS`** *(Baseline)* | Uninformed | ❌ No | ❌ No | Exhaustive layer-by-layer exploration; optimal for tiny circuits but scales exponentially. |

---

## 🖥️ Supported Hardware Topologies

### Reference device and region setting

This study uses **one device and one region setting** for every method and every
circuit, so that all results are directly comparable:

- **Device:** `load_backend("synthetic")` — a heavy-hexagonal lattice of
  **68 physical qubits** (`heavy_hex(3, 3)`).
- **Region:** `region=False`. Every circuit is routed on the full 68-qubit device.

Earlier versions of this README stated 24 qubits. That was wrong: the loader has
always returned 68. Earlier versions also used `region=True` in the batch runner,
which extracts a sub-region sized from the circuit — so each circuit was routed on a
differently sized device (7 to 12 qubits across the suite) and cross-circuit
comparison was not meaningful. See `docs/DECISIONS.md` (D-6) for the reasoning and
`docs/KNOWN_ISSUES.md` (K-4, K-11) for what this replaces.

### Available topologies

1. **Synthetic Heavy-Hex Processor (68 physical qubits)** — the reference device.
   Coupler error rates are **generated**, not measured: a log-normal distribution
   with hotspots, giving coupler errors from 0.3% to 16.6%, median 1.1%, over the two
   calibration samples used. Every result on this device is simulation.
2. **IBM Quantum Brisbane (127 physical qubits)** — offline snapshot of IBM's Eagle
   r3 processor. Carries **measured** coupler calibration errors
   (`synthetic_noise=False`).
3. **IBM Quantum Kyoto (127 physical qubits)** — real topology, but its offline
   snapshot carries placeholder error rates on **all 144 couplers**. CANDOR detects
   this and substitutes a synthetic noise model, setting `synthetic_noise=True` and
   logging a warning. **Kyoto results are simulation on a real topology, not
   hardware calibration**, and must be labelled as such.
4. **Live IBM Quantum Cloud Backends** — direct execution and live calibration
   retrieval via `QiskitRuntimeService`.

Check `hw.synthetic_noise` before describing any error rates as calibration data.

---

## 🎯 Headline Comparison: CANDOR vs SABRE (current protocol)

Every number in this section comes from **`results/results.csv`, which is committed to this
repository**, so each figure below can be checked without running anything. The exceptions are the
[larger comparison](#larger-comparison-212-circuits-sabre-and-tket) and the
[original 68-row comparison](#fallback-rate-and-the-original-68-row-comparison), which name their own files. The run that
produced it is described in **`results/run-manifest.txt`** (also committed): commit hash,
Python and Qiskit versions, backend, β, w, node budget (`time_limit_s` is recorded as `inert`), and row count.

**All figures are simulation. No hardware was used.**

To check a number yourself:

```bash
# e.g. every row for QAOA-8
awk -F, 'NR==1 || $1=="qaoa_8"' results/results.csv | column -t -s,
```

To regenerate the file from scratch and confirm it still matches:

```bash
./reproduce.sh            # environment, tests, results, figures
git diff results/        # NOT empty: timing and memory columns change on every run (see below)
```

A rerun does **not** leave `git diff` empty. Two columns of `results/results.csv` are
machine measurements and change on every run: **`runtime_s`** (wall-clock timing) and
**`mem_kb`** (peak memory). In `results/run-manifest.txt`, `generated_utc`, `git_commit` and
`git_describe` change too. Every other column is deterministic: a clean-clone rerun on
19 December 2026 reproduced all 70 rows with zero differing cells outside `runtime_s` and
`mem_kb`, and one on 26 December 2026 did the same for all 84 current rows. The file has had 84 rows since two SABRE configurations were added (`docs/DECISIONS.md` D-51). On
26 December 2026 the improved fallback changed the four A\* rows of QAOA-10, which are fallback rows, and no other row
(D-72). Compare those columns, not the raw diff.

The figures (`results/*.png`) are **not** committed — `reproduce.sh` rebuilds them from the
CSV. The `results.csv` at the repository **root** is the old superseded pilot file and is a
different thing; see
[Provenance](#-provenance-superseded-pilot-results-do-not-cite).

**Protocol.** Device: `heavy_hex(3,3)`, **68 physical qubits**, `region=False` — one
device for every circuit. Both routers receive the **identical initial layout** (CANDOR's
greedy interaction-graph placement). SABRE runs at `optimization_level=0` so the measured
result comes from the routing pass alone. β = 10.0, w = 1.0, node budget 20,000.
No search has a time limit: the node budget is the only bound (`K-24`, `K-29`, both closed).

**The Qiskit comparison is SABRE only.** This is forced, not a scoping choice:

| Qiskit router | Fair protocol | Why |
|---|:---:|---|
| **SabreSwap** | ✅ | — |
| StochasticSwap | ❌ | Removed in Qiskit 2.x; the pass does not exist (`K-8`) |
| LookaheadSwap | ❌ | Run at **level 1 only** (`Qiskit-Lookahead-L1`; 7 of 7 rows completed in `results/results.csv`). At level 0 with CANDOR's layout it was tried on one circuit, qaoa_8, in two runs. Neither had a time limit configured. One run was stopped by hand after 90 s and the other, inside a full benchmark run, after more than 20 minutes; neither produced a result. The stopping point is a recorded condition of the measurement, not a crash. Neither run is in `results/` (`K-21`). |

`Qiskit-Sabre-L1` below is SABRE as Qiskit runs it by **default** (level 1, Qiskit picks
its own layout). It is shown because `optimization_level=0` fixes the layout *and*
disables Qiskit's optimization passes, so the fair column alone cannot be read as "SABRE
routing quality". **Quote both columns** (`K-20`).

### Larger comparison: 212 circuits, SABRE and t|ket⟩

The tables further down cover seven circuits. This is the largest comparison: **a fresh test set of 212 circuits, with two
new calibration samples each**, on the 68-qubit reference device. **Simulation only.** 210 of the circuits come from new random seeds, and the two QFT
circuits have no seed and repeat. The configuration was fixed first and then run once on this set. Each number is CANDOR minus the baseline in added SWAPs, so
negative favours CANDOR. t|ket⟩ is `pytket` 2.18.6, routing only, with bridges disabled.

**1. All routers start from CANDOR's placement:**

| CANDOR's placement for all | Pairs | vs SABRE: W / T / L | mean [95% CI] | vs t\|ket⟩: W / T / L | mean [95% CI] |
|---|:---:|:---:|:---:|:---:|:---:|
| **All pairs** | 420 | 214 / 136 / 70 | −1.33 [−2.09, −0.45] | 253 / 123 / 44 | −2.37 [−3.06, −1.57] |
| Search finished | 243 | 124 / 113 / 6 | −1.67 [−2.33, −0.93] | 132 / 109 / 2 | −1.98 [−2.72, −1.15] |
| Fallback | 177 | 90 / 23 / 64 | −0.86 [−2.22, +0.65] | 121 / 14 / 42 | −2.90 [−4.05, −1.64] |
| QAOA | 120 | 118 / 2 / 0 | −5.41 [−6.62, −4.56] | 118 / 1 / 1 | −5.94 [−7.21, −5.00] |
| Random | 296 | 92 / 134 / 70 | +0.35 [−0.05, +0.78] | 131 / 122 / 43 | −0.90 [−1.31, −0.52] |
| Random, 10 qubits | 60 | 8 / 27 / 25 | +2.18 [+0.90, +3.67] | 17 / 24 / 19 | +0.05 [−1.17, +1.25] |

The search has a budget of 20,000 states. When it runs out, a greedy routine finishes the route and the row carries no A\*
guarantee. That happens on 177 of the 420 pairs.

**2. The same comparison with SABRE under other conditions.** The first table alone would flatter CANDOR:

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

- **From the same placement CANDOR adds fewer SWAPs than both routers.** Against SABRE the gain comes from QAOA. On random
  circuits no difference is detectable, and at 10 qubits CANDOR loses to SABRE.
- **When each router chooses its own placement, SABRE wins on SWAPs,** by 2.30 on average. SABRE's placement is better for both routers, and most
  of CANDOR's routing advantage disappears when it starts from there. CANDOR's predicted success is still 0.135 higher
  [+0.1093, +0.1597], because its placement looks at error rates and SABRE's does not.
- **CANDOR is far slower.** It needs a median of 0.52 s per circuit and SABRE 2.1 ms, a factor of 244. SABRE does not catch up when it gets the
  same time for more trials from the same placement. With 5 candidates each, CANDOR's lead is no longer resolved.
- **The choice of configuration did not inflate the result.** It was made on another 212 circuits (168 distinct problems), the development set. The
  gap between the two sets is −0.02 SWAPs [−1.18, +1.18]. Most QAOA graphs of the fresh set (53 of 60) repeat a structure from there; the others agree with the rest.
- **The noise-weighted cost does not save SWAPs.** Switched off (β = 0), CANDOR's lead over SABRE is larger: −1.61 against −1.33. The
  cost raises predicted success by 0.0203 [+0.0142, +0.0264], and by 0.0060 [+0.0038, +0.0085] on the development set
  ([experiment](docs/COST_FUNCTION_EXPERIMENT.md)).
- **Error rates help more when choosing the placement than in the routing:** +0.1634 [+0.1498, +0.1768] in predicted success. Scoring
  placements this way is the idea of t|ket⟩'s authors and of Murali et al., not ours, and it is not part of the frozen configuration.
- **Depth improves on QAOA only:** 5.4 fewer layers than SABRE on average [−6.25, −4.63]. On random circuits CANDOR
  needs 2.8 more [+1.92, +3.78].

![Added SWAPs against routing time for the three routers](results/fairness/fresh_effort_curve.png)

Rules, committed before the runs, and results: [`docs/FAIRNESS_EXPERIMENTS.md`](docs/FAIRNESS_EXPERIMENTS.md). Every table:
[`docs/FAIRNESS_TABLES.md`](docs/FAIRNESS_TABLES.md). Data: `results/fairness/`. The configuration:
[`docs/FREEZE_v0.2.md`](docs/FREEZE_v0.2.md).

**Earlier numbers.** Until 26 December 2026 a weaker fallback was used. With it CANDOR averaged 3.67 more SWAPs than SABRE and 2.53
more than t|ket⟩ on the development set, all of it on fallback rows ([analysis](docs/FALLBACK_ANALYSIS.md)).

SABRE is `Qiskit-Sabre-L0-decay`. The first comparison on the development set, the interval method and every sign change since the
smaller sample are in [`docs/EXPANDED_SAMPLE.md`](docs/EXPANDED_SAMPLE.md), with data in `results/expanded_matrix/`.
CANDOR's numbers there use the earlier fallback.

### Fallback rate and the original 68-row comparison

This is the first 34 circuits of the development set, kept because the pre-set success rule was applied to them. **It was run with
the earlier fallback, so its fallback rows are worse than what the current code gives.**

The A\* search has a budget of 20,000 states. When it runs out, a greedy routine finishes the route and
the row carries no A\* guarantee. **On this set (34 circuits, two calibration samples
each, 68 qubits) that happens on 37 of 68 rows, or 54.4%:**

| | QAOA | QFT | GHZ | Random | **Overall** |
|---|:---:|:---:|:---:|:---:|:---:|
| Original 68 rows | 2/4 | 0/4 | - | 35/60 | **37/68 (54.4%)** |
| The tables below | 1/3 | 0/2 | 0/1 | 0/1 | **1/7 (14.3%)** |

It decides the result. SWAPs inserted, CANDOR minus SABRE, both from CANDOR's placement
(`Qiskit-Sabre-L0-decay`; negative favours CANDOR):

| Rows | Pairs (circuits) | Win / tie / loss | Median [95% CI] | Mean [95% CI] |
|---|:---:|:---:|:---:|:---:|
| Search finished | 29 (15) | 13 / 16 / 0 | 0.00 [−2.00, 0.00] | −1.31 [−2.41, −0.48] |
| Greedy fallback | 37 (19) | 0 / 3 / 34 | +17.00 [+14.00, +20.00] | +16.35 [+13.35, +19.37] |
| All | 66 (33) | 13 / 19 / 34 | +4.50 [0.00, +14.00] | +8.59 [+5.26, +12.18] |

Two of the 68 rows have no two-qubit gates and are not compared. **On this set CANDOR's advantage exists
only where its search finishes**; the larger sample adds an exception for QAOA. It also disappears when SABRE picks its own placement: 10 / 10 / 9 on the finished
rows. Details are in [`docs/FALLBACK_ANALYSIS.md`](docs/FALLBACK_ANALYSIS.md), and data in
`results/fallback_analysis/`.

### SWAPs inserted (lower is better)

| Circuit | Qubits | CANDOR status | **CANDOR** `A*-noise+comm` | SABRE (fair: L0, matched) | SABRE (default: L1, free) |
|---|:---:|:---|:---:|:---:|:---:|
| QAOA | 6 | completed A\* | **5** | 9 | 5 |
| QFT | 6 | completed A\* | **9** | 13 | 9 |
| GHZ | 8 | completed A\* | **0** | **0** | 3 |
| QAOA | 8 | completed A\* | **6** | 11 | 8 |
| Random 2Q | 8 | completed A\* | 5 | 6 | **3** |
| QAOA | 10 | ⚠️ **greedy fallback** | 12 ⚠️ | 20 | **11** |
| *QFT (below scope)* | *5* | *completed A\** | *5* | *8* | *5* |

⚠️ **The QAOA-10 CANDOR row is a budget-exhausted greedy fallback** (`fallback=true` in the
CSV), not a completed A\* result. The A\* search exhausted its 20,000-node budget and the
greedy fail-safe produced the route. It carries no admissibility or cost guarantee and must
not be cited as an A\* result. With the fallback used before 26 December 2026 this row had 15 SWAPs, depth 17 and
ESP 0.490. The new one is deeper on this circuit, although it reduces depth on average over the larger sample. It is the **only** fallback row among the CANDOR entries
above; the other five (six including QFT-5) are completed A\* searches. No SABRE row can be
a fallback — the flag applies only to the A\* methods.

### Circuit depth and ESP

All depths below are measured by **one ASAP layering applied to every method**
(`candor/depth.py`), not by each side's own convention (`K-10`, fixed).

| Circuit | Qubits | CANDOR depth | SABRE L0 | SABRE L1 | CANDOR ESP | SABRE L0 | SABRE L1 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| QAOA | 6 | **14** | 16 | 15 | **0.662** | 0.590 | 0.651 |
| QFT | 6 | 72 | 61 | **51** | **0.472** | 0.400 | 0.214 |
| GHZ | 8 | **8** | **8** | 10 | **0.928** | **0.928** | 0.708 |
| QAOA | 8 | **16** | 21 | 18 | **0.588** | 0.436 | 0.296 |
| Random 2Q | 8 | 29 | 32 | **12** | **0.620** | 0.543 | 0.304 |
| QAOA | 10 | 22 ⚠️ | 28 | **21** | **0.529** ⚠️ | 0.377 | 0.250 |

#### Two-qubit depth

Total depth counts single-qubit rotations alongside two-qubit gates. On superconducting
hardware the two-qubit gates dominate the error, so `results.csv` also records
`depth_2q` (two-qubit layers, SWAP = 1) and `depth_2q_cx` (SWAP = 3 layers, which is what
the hardware executes). CANDOR against SABRE L0:

| Circuit | CANDOR `depth_2q` | SABRE L0 | CANDOR `depth_2q_cx` | SABRE L0 |
|---|:---:|:---:|:---:|:---:|
| QAOA-6 | **10** | 13 | **17** | 25 |
| QFT-6 | **33** | **33** | **48** | 51 |
| GHZ-8 | **7** | **7** | **7** | **7** |
| QAOA-8 | **12** | 16 | **22** | 32 |
| Random-8 | **11** | 13 | **20** | 23 |
| QAOA-10 ⚠️ | **18** | 22 | **36** | 47 |

QFT-6 is the row that changes reading. On **total** depth CANDOR is clearly worse (72
against 61); on **two-qubit** depth the two are **tied at 33**, so the entire gap is
single-qubit rotations. The commutation-only cell `A*-hop+comm` is actually ahead of
SABRE there (31 against 33). This does not make QFT-6 a CANDOR win — it means the total
depth figure on that row is driven by gates that cost comparatively little, **and** that
CANDOR emits many more of them, which is itself worth understanding rather than
explaining away.

### What the numbers support, and what they do not

**Supported:**

- **Against SABRE under the fair protocol, on the five completed A\* rows** (QAOA-6,
  QFT-6, GHZ-8, QAOA-8, Random-8), CANDOR inserts fewer or equal SWAPs on all five — four
  strictly fewer, GHZ-8 equal at zero — and has higher or equal ESP on all five, with
  GHZ-8 equal.

  **Including QAOA-10 the direction is unchanged** (12 vs 20 SWAPs, ESP 0.529 vs 0.377),
  **but that row is a greedy fallback, so the six-circuit version of this claim is not a
  claim about A\*.** State it as five completed rows plus one fallback, never as "all six".

  Either way this is a **6-row, single-seed comparison against one router at one setting on
  one synthetic device**. It is a direction, not an effect size.
- On **QAOA-8**, CANDOR beats SABRE under **both** protocols: 6 SWAPs against 11 (fair)
  and 8 (default), at lower depth. This is the clearest positive case, and it is the one
  structure where commutation freedom is greatest.
- **Verification is now symmetric.** Every row in the headline reads
  `unitary_check=passed` for both routers. Before this release every Qiskit row read
  `not-run`, so the table compared a verified result against an unverified one (`K-7`,
  `K-18`).

**Not supported — read these before quoting anything:**

- **CANDOR does not beat SABRE at Qiskit's default settings.** Against `SABRE-L1` it ties
  on QAOA-6 and QFT-6, wins on QAOA-8 and GHZ-8, and **loses on Random-8 (5 vs 3) and
  QAOA-10 (12 vs 11)**. Any claim of the form "beats SABRE" is unqualified and wrong.
- **Depth is not a CANDOR win.** SABRE-L1 produces shallower circuits on QFT-6 (51 vs 72),
  Random-8 (12 vs 29) and QAOA-10 (21 vs 22, a fallback row). Note that L1 has had Qiskit's cancellation and commutation
  passes applied before measurement, so this is not a routing-quality comparison — the
  circuits differ, not the ruler.

  Depth is **no longer measured inconsistently** between the two sides (`K-10`, fixed):
  one ASAP layering is applied to every method. That fix changed no number here, because
  the fair column already ran at `optimization_level=0`, which applies no optimization
  passes; the two code paths it replaced agreed exactly. What it added is the two-qubit
  measure, under which the QFT-6 gap disappears (33 vs 33).
- **QAOA-10 is a fallback row** and carries no A\* guarantee.
- **ESP and the noise model use two different conventions for `hw.err`** (`K-15`), so ESP
  and `sim_fidelity` are not the same quantity and must not be mixed in one claim.
- ~~The 30-second time limit makes BFS non-deterministic (`K-24`).~~ ~~A\* still carries a
  30 s clock bound (`K-29`).~~ **Both fixed.** No search is bounded by the clock any more;
  `max_nodes` is the only budget, and it is a property of the instance rather than of the
  machine. Every non-timing column was verified identical across three consecutive runs of
  `reproduce.sh` (`runtime_s` and `mem_kb` vary by design). Removing the A\* clock bound changed no routing result — it never fired
  — only the four QAOA-10 fallback notes, which now name the limit that stopped the search.
- **Every `runtime_s` published before this release overstates the search cost by 4-8x**
  (`K-12`, fixed). `tracemalloc` was running during every timed row. Timing and memory now
  come from two separate passes, and each row records `timing_source`. The SWAP, depth and
  ESP figures are unaffected: tracing changes allocation accounting, not the search, and a
  test asserts the traced and untraced runs agree on both `swaps` and `nodes_expanded`.
- One instance and one seed per circuit family. **No confidence intervals, no
  significance tests.** Week 3 work.

---

## ⚔️ Why the Two Mechanisms Might Help, and Where They Do Not

This section explains **why** the two mechanisms in CANDOR might help, and where they do
not. It carries no numbers of its own: the measured comparison lives in
[the headline comparison](#-headline-comparison-candor-vs-sabre-current-protocol), which
is the only table in this README produced under the current protocol.

The Qiskit routing passes considered:
- **`Qiskit SabreSwap` (`routing_method="sabre"`):** Qiskit's flagship heuristic lookahead algorithm (Li et al., ASPLOS 2019), widely considered the gold standard for NISQ quantum circuit routing.
- **`CANDOR-Randomized`:** CANDOR's **own** randomized trial baseline, written in this repository. It is **not** Qiskit's `StochasticSwap` and was never validated against it; Qiskit 2.x removed that pass entirely. See `docs/KNOWN_ISSUES.md` (K-8).
- **`Qiskit LookaheadSwap` (`routing_method="lookahead"`):** Multi-step lookahead greedy router.

### Where the comparative benchmark table went

The pilot head-to-head table that used to sit here — the one with the "CANDOR Advantage"
column of depth and ESP percentages — was produced under the superseded protocol:
mismatched layouts, `region=True`, two depth definitions, fallback rows unmarked, and a
"Qiskit Stoch" column that was never Qiskit's pass. It has been moved to
[Provenance](#-provenance-superseded-pilot-results-do-not-cite) and must not be cited.

**Use [the headline comparison](#-headline-comparison-candor-vs-sabre-current-protocol)
instead.**

---

### Where Commutativity Optimizations Yield Better Circuit Depth

The fundamental limitation of Qiskit's `SabreSwap` (and traditional DAG routers) is **strict per-qubit sequential ordering**. In standard Qiskit transpilation:
- If gate $G_2$ follows gate $G_1$ on logical qubit $q$, $G_2$ cannot be scheduled until $G_1$ has fully settled, even if $G_1$ and $G_2$ commute mathematically ($[G_1, G_2] = 0$).

#### Mathematical Origin of Advantage
In variational quantum algorithms like **QAOA Max-Cut**, the cost Hamiltonian is a sum of commuting two-qubit diagonal interactions:
$$H_C = \sum_{(i,j) \in E} J_{ij} Z_i Z_j \implies [R_{ZZ}^{(i,j)}(\gamma), R_{ZZ}^{(k,l)}(\gamma)] = 0 \quad \forall (i,j), (k,l)$$

Because all $R_{ZZ}$ gates commute with one another, **any pair of qubits that become physically adjacent through intermediate SWAP motion can execute their interaction immediately**, with zero need to wait for other unrelated couplers to finish!

By relaxing dependency barriers upfront during state-space expansion rather than as a post-hoc peep-hole pass, CANDOR packs independent entangling gates into tighter physical time slices.

#### What is actually measured

This is the *mechanism*; it is not by itself a result. For measured SWAP and depth figures
see [the headline comparison](#-headline-comparison-candor-vs-sabre-current-protocol).
Two cautions apply to any depth claim drawn from it:

- **Depth is measured the same way for both sides** (`K-10`, fixed): one ASAP layering
  (`candor/depth.py`) is applied to every method. Before the fix, SABRE's depth was read after
  Qiskit's own passes and CANDOR's on the raw emitted order.
- Under the fair protocol CANDOR is **not** uniformly shallower: SABRE-L1 is shallower on
  QFT-6, Random-8 and QAOA-10. The depth percentages previously quoted here came from the
  superseded pilot protocol and are now in
  [Provenance](#-provenance-superseded-pilot-results-do-not-cite).

---

### Where Noise-Aware Optimizations Yield Lower Error Rates (Higher ESP)

Standard Qiskit `SabreSwap` evaluates candidate SWAPs using a **topological distance lookahead heuristic**:
$$\text{Cost}_{\text{SABRE}}(SWAP) = \frac{1}{|F|} \sum_{g \in F} \text{dist}(\pi'(g.q_1), \pi'(g.q_2)) + W \cdot \frac{1}{|E|} \sum_{g \in E} \text{dist}(\pi'(g.q_1), \pi'(g.q_2))$$

Notice that $\text{Cost}_{\text{SABRE}}$ is **completely blind to physical coupler calibration errors** $\varepsilon(u, v)$. On real superconducting quantum processors, coupler calibration errors vary significantly (the spread below is from the Brisbane snapshot, which carries measured errors; the Kyoto snapshot does not — see Supported Hardware Topologies):
- Typical couplers: half of the 144 couplers lie between 0.6% and 1.4%
- Degraded couplers: 11 exceed 3%, and one reports 99.9%, which marks it as unusable

Because `SabreSwap` optimizes purely for graph distance, it frequently routes qubits across defective or noisy couplers if doing so saves a single graph hop.

A log-fidelity routing cost is established prior art (Murali et al., ASPLOS 2019), and Sadlier &
Humble (2019) route to minimise the error of data movement. QSteed places a product-of-fidelities cost
inside SABRE's routing search and runs on hardware. Our cost is of the same family. In contrast to SABRE's distance-only score, CANDOR's step
cost explicitly penalizes physical coupler noise:
$$c(s, \text{SWAP}(u, v), s') = 1 + \beta \cdot \varepsilon(u, v)$$

When $\beta > 0$, CANDOR may take a longer path along cleaner couplers to avoid a bad one. In practice it mostly
chooses between routes of equal length: on 247 of 252 pairs where the search finishes with and without the noise
term, the SWAP count is the same ([experiment](docs/COST_FUNCTION_EXPERIMENT.md)).

SWAPs executed on noisy couplers carry a compounding $3 \times$ error penalty from the
3-CNOT decomposition ($1 - (1 - \varepsilon)^3 \approx 3\varepsilon$), so steering SWAPs away
from bad couplers is worth more than the hop it costs.

#### What is actually measured

Again, this is the mechanism and not the result. Measured ESP is in
[the headline comparison](#-headline-comparison-candor-vs-sabre-current-protocol). Before
quoting any of it:

- **All coupler error rates on the reference device are generated, not measured.** The
  synthetic heavy-hex device draws $\varepsilon$ from a log-normal distribution with
  hotspots. A noise-aware router is being rewarded here for avoiding *synthetic* hotspots.
  Whether that transfers to measured calibration data is an open question, and is what the
  Brisbane snapshot and the Week 3 hardware runs are for.
- **ESP is a product of per-gate error terms, not a simulated fidelity.** ESP and
  `sim_fidelity` use two different conventions for `hw.err` (`K-15`) and must never be
  mixed in one claim.
- **The two ESP percentages previously quoted here are withdrawn.** One of them never had
  a results file behind it at all; `PROJECT_BRIEF.md` §9 lists it as unsupported. Both are
  recorded, with the reason each fails, in
  [Provenance](#-provenance-superseded-pilot-results-do-not-cite).

---

### CANDOR's Randomized Trial Baseline

> **Correction.** Earlier versions of this section described this baseline as "a
> faithful implementation of Qiskit's `StochasticSwap`" and reported CANDOR's
> margin over "StochasticSwap". That was wrong on both counts. The router is
> written in this repository, was never validated against Qiskit's pass, and
> Qiskit 2.x has removed `StochasticSwap` altogether, so no comparison against the
> real pass is possible on the pinned environment. The figures below therefore
> compared CANDOR against another CANDOR baseline, not against Qiskit. They are
> retained for provenance only and must not be cited. See `docs/KNOWN_ISSUES.md`
> (K-8) and `docs/DECISIONS.md` (D-10).

`CANDOR-Randomized` is a trial-based randomized router included as an uninformed
baseline. Its pilot figures have been moved to
[Provenance](#-provenance-superseded-pilot-results-do-not-cite).

Beating an uninformed baseline written in this same repository is weak evidence about
informed search in general, and none at all about Qiskit. It is reported because an
uninformed reference is useful for sanity-checking the search, not because it supports a
claim.

<div align="center">

![Live CANDOR Dashboard Interface](assets/dashboard_live.png)

*Figure: Real dashboard interface featuring compiler configuration presets, physical processor target, and key executive performance KPI cards.*

</div>

<div align="center">

![Live Interactive SWAP Replay](assets/swap_replay_live.png)

*Figure: Real-time step-by-step vector hardware coupler replay. Displays physical qubits, assigned logical qubits, calibration error-weighted couplers (Green $\to$ Red), and active SWAP permutations.*

</div>

<div align="center">

![Live A* Frontier Convergence](assets/frontier_live.png)

*Figure: Real-time A* search convergence trajectory monitoring accumulated cost $g(n)$, remaining heuristic $h(n)$, and total evaluation $f(n)$ alongside frontier priority queue size.*

</div>

### Functional Tabs
1. **🔄 Interactive SWAP Replay:** Step through circuit compilation step-by-step with First/Previous/Next/Last controls. Highlights active SWAP couplers in glowing cyan and color-codes coupler error rates (Green $\to$ Red).
2. **📊 Compilation Overview & Topology:** Inspect physical processor metrics, sub-region extraction, and coupler calibration error histograms.
3. **🧠 A\* Search Frontier & Heuristics:** View live convergence curves of $g(n)$, $h(n)$, and $f(n)$ with interactive search node inspection.
4. **🔬 Benchmark All Methods:** Execute side-by-side benchmark comparisons on the current circuit with one click. The registry currently holds **twelve** methods (`candor.pipeline.METHODS`): BFS, Greedy, the four A\* variants, `CANDOR-Randomized`, and five Qiskit routers. Earlier text said five, then nine.
5. **📜 Routed Circuit & OpenQASM:** Foldable ASCII circuit diagrams and one-click `.qasm` file download.
6. **📖 Quantum Architecture Guide:** Educational guide explaining heavy-hex coupling, NISQ calibration noise, and commutativity reordering.

---

## 📁 Project Directory Structure

```
candor/
├── assets/                             # High-resolution benchmark plots and live UI screenshots
│   ├── architecture_flowchart.png      # End-to-end system architecture flowchart
│   ├── comparison.png                  # Multi-algorithm benchmark comparison chart
│   ├── convergence_trace.png           # A* search convergence (g, h, f) and queue size
│   ├── dashboard_live.png              # Live Streamlit dashboard interface
│   ├── frontier_live.png               # Live A* search frontier convergence analytics
│   ├── hardware_topology.png           # Hardware coupling graph and error heatmap
│   ├── qiskit_comparison.png           # CANDOR vs Qiskit Transpiler head-to-head comparison chart
│   ├── runtime_memory_comparison.png   # Execution runtime and memory consumption chart
│   ├── swap_replay_live.png            # Live step-by-step vector hardware coupler replay
│   └── topology_live.png               # Live hardware processor topology view
│
├── candor/                             # Core Python package
│   ├── __init__.py                     # Package entry point and public API exports
│   ├── astar.py                        # Noise-weighted, commutativity-aware A* search
│   ├── baselines.py                    # Classical baselines (Greedy and BFS routers)
│   ├── benchmarks.py                   # Algorithmic benchmark circuits (QAOA, QFT, GHZ, etc.)
│   ├── circuit.py                      # Qiskit circuit parsing and commutativity DAG
│   ├── depth.py                        # One ASAP depth scheme for every method (K-10)
│   ├── hardware.py                     # Hardware coupling graph, calibration errors, IBM loaders
│   ├── pipeline.py                     # High-level route() API and circuit builder
│   ├── placement.py                    # Initial logical-to-physical placement strategies
│   ├── problem.py                      # Search state space, transition mechanics, heuristic h(n)
│   ├── qiskit_bench.py                 # Qiskit benchmarking (Sabre, Lookahead, Basic) + randomized baseline
│   ├── quantum_eval.py                 # Aer noisy simulation and Hellinger fidelity evaluation
│   ├── verify.py                       # Routing legality and unitary matrix equivalence verification
│   └── visualizer.py                   # SVG coupler graph visualizer and replay sequencer
│
├── tests/                              # 663 tests
│   ├── test_ablation_matrix.py         # The 2x2 over (noise-aware, commutation-aware) (fix item 14)
│   ├── test_astar_determinism.py       # A* is bounded by states, not the clock (K-29)
│   ├── test_baseline_naming.py         # Method registry and baseline labelling (K-8)
│   ├── test_bfs_determinism.py         # BFS is bounded by states, not the clock (K-24)
│   ├── test_core.py                    # Correctness, admissibility, consistency
│   ├── test_corrected_files.py         # Corrected companions differ from the originals only where they should
│   ├── test_depth_uniform.py           # One ASAP depth scheme for all methods (K-10)
│   ├── test_device_and_region.py       # Device size and region setting (K-4, K-11)
│   ├── test_fallback.py                # Budget-exhausted runs are flagged, not reported as A* (K-2)
│   ├── test_fallback_policies.py       # Hand-over rules; the defaults equal the frozen configuration
│   ├── test_claim_audit.py             # Numeric statements of README and report are rebuilt from the files
│   ├── test_fairness_analysis.py       # Statistics of the fairness experiments, on data with known answers
│   ├── test_fairness_tables.py         # The fairness tables, and their copies in the documents, equal the files
│   ├── test_fidelity.py                # Noisy simulation and Hellinger fidelity (K-9)
│   ├── test_hardware_v3.py             # Preparation and analysis of the third hardware series
│   ├── test_noise_convention.py        # Depolarizing error convention (fix item 12)
│   ├── test_noise_heuristic.py         # The noise-weighted heuristic stays a lower bound (C1)
│   ├── test_profile_separation.py      # Timing and memory measured in separate passes (K-12)
│   ├── test_program_swaps.py           # A circuit's own swaps are not counted as routing (K-32)
│   ├── test_properties_vs_exhaustive.py # Heuristic properties vs exhaustive search, 200 instances
│   ├── test_qiskit.py                  # Qiskit Transpiler integration
│   ├── test_qiskit_verification.py     # Qiskit path verification and layout matching (K-7, K-18, K-21)
│   ├── test_readme_numbers.py          # This README's result tables equal the committed files
│   ├── test_references.py              # One status per bibliography entry, counts that add up
│   ├── test_requirements.py            # requirements.txt agrees with the lock file (E-2)
│   ├── test_scored_placement.py        # Fidelity-scored placement (measured, not the default)
│   ├── test_tket_baseline.py           # t|ket⟩ routing and its verification; skipped without pytket
│   ├── test_verification.py            # Legality and unitary equivalence, incl. skip status (K-1, K-3)
│   └── test_verify_tracked.py          # The same check for circuits spread over many device qubits
│
├── scripts/
│   ├── run_fairness.py                 # Equal effort, equal time, fresh test set, placements
│   ├── audit_claims.py                 # Rebuilds the numeric statements of this README and of the report
│   └── measure_restriction_gap.py      # Frontier-restriction gap measurement (K-13, fix item 17)
│
├── docs/
│   ├── FAIRNESS_EXPERIMENTS.md         # Pre-registered fairness checks, with the current headline
│   ├── FAIRNESS_TABLES.md              # Their tables, generated from the result files
│   ├── CLAIM_AUDIT.md                  # What the claim audit checked and corrected
│   ├── DECISIONS.md                    # Decision log: what changed and why
│   ├── EXPANDED_SAMPLE.md              # t|ket⟩ baseline and the 212-circuit comparison
│   ├── FREEZE_v0.2.md                  # The frozen configuration and its final numbers
│   ├── FALLBACK_ANALYSIS.md            # How often the search finishes, and where the overall loss came from
│   ├── FALLBACK_EXPERIMENT.md          # Pre-registered test of five hand-over rules, every result
│   ├── HARDWARE_PREREG_V3.md           # Pre-registration of the third hardware series (nothing sent)
│   ├── COST_FUNCTION_EXPERIMENT.md     # Pre-registered test of the noise-weighted cost, with results
│   ├── C1_RESULT.md                    # A tighter admissible heuristic: does it finish more searches?
│   └── KNOWN_ISSUES.md                 # Open and closed issues (K-*, E-*)
│
├── results/                            # Output of reproduce.sh
│   ├── results.csv                     # ✅ COMMITTED — source of every number in the headline table
│   ├── run-manifest.txt                # ✅ COMMITTED — commit, versions, parameters, row count
│   ├── restriction_gap.csv             # ✅ COMMITTED — frontier-restriction gap, 200 instances
│   └── *.png                           # Not committed; reproduce.sh rebuilds them
│
├── reproduce.sh                        # Environment, tests, results, figures — run from a clean clone
├── app.py                              # Streamlit web application
├── run_benchmarks.py                   # CLI batch benchmark runner
├── requirements.txt                    # Direct dependencies, pinned to the lock file
├── requirements.lock.txt               # Fully resolved environment lock
├── requirements-dev.txt                # Extra packages for the t|ket⟩ columns and the exact layouts
├── results.csv                         # ⚠️ SUPERSEDED pilot file — not the headline numbers
├── .gitignore                          # Git ignore specification
└── README.md                           # Official project documentation
```

> **Two files are named `results.csv`.** `results/results.csv` is the current, committed
> result set behind the headline comparison. The `results.csv` at the repository root is
> the old pilot file, kept for provenance and superseded. `reproduce.sh` writes only the
> former and never modifies the latter.

---

## 🚀 Quickstart & Usage Guide

### Installation

Clone the repository and install dependencies. The Python package inside is `candor`:

```bash
git clone https://github.com/Bazuka13/CANDOR.git
cd CANDOR
pip install -r requirements.txt
```

`requirements.txt` holds the direct dependencies, each pinned to an exact version matching
`requirements.lock.txt`. To build the exact environment the committed results were produced
in, install the lock instead:

```bash
python -m venv .venv-pinned
.venv-pinned/Scripts/activate      # Windows; use bin/activate on Linux/macOS
pip install -r requirements.lock.txt
```

The t|ket⟩ columns need `pytket`, which `reproduce.sh` does not use. Add it with:

```bash
pip install -r requirements.lock.txt -r requirements-dev.txt
```

Qiskit is pinned to **2.x**. The comparison depends on it: Qiskit 1.x still ships
`StochasticSwap`, 2.x has removed it, and the README's claim that no randomized Qiskit
router is available is only true on 2.x.

---

### Reproducing the Results

`reproduce.sh` is the single entry point. From a clean clone it builds the pinned
environment, verifies it matches the lock exactly, runs the tests twice (once under
`python -O`, which guards against `K-1`), regenerates `results/results.csv`, and rebuilds
the figures:

```bash
./reproduce.sh
```

Individual stages:

```bash
./reproduce.sh env        # build and verify the pinned environment
./reproduce.sh tests      # pytest, then pytest under python -O
./reproduce.sh results    # regenerate results/results.csv and run-manifest.txt
./reproduce.sh figures    # verify the figures match the current CSV
```

**Runtime: about 6.5 minutes end to end** on a current laptop (environment ~10 s, tests
~90 s, results ~5.5 min, figures a few seconds). The results stage dominates because it
runs 84 routing problems, Aer noisy simulation for most of them, and a **second routing
pass for memory** (see below). `CANDOR_PROFILE=timing ./reproduce.sh` skips the second
pass and takes roughly two minutes off.

**What should and should not reproduce.** Every result column reproduces exactly. This
was checked rather than assumed: `reproduce.sh` was run three times in succession and all
17 result columns across all 70 rows were identical each time, BFS included. The file has since
grown to 84 rows, with those 70 unchanged (D-51).

`runtime_s` and `mem_kb` do vary — they measure the machine, not the routing. The three
runs differed by seconds on the slowest rows. Neither column feeds any claim in this README.

**Timing and memory come from separate passes** (`K-12`). `tracemalloc` inflated the
runtime of search-heavy rows by **4–8x** when it was measured (`docs/DECISIONS.md` D-26), so one pass cannot report an honest runtime and
an honest peak memory at once. `--profile both` (the default) runs the suite twice:
`runtime_s` comes from an untraced pass, `mem_kb` from a traced one, and every row records
`timing_source`. Every `runtime_s` published before this change is a traced number and
overstates the search cost several-fold.

**No search is bounded by the clock** (`K-24`, `K-29`, both fixed). `max_nodes` is the only
budget, and unlike a wall clock it is a property of the instance, so the same instance
stops at the same state on every machine. `CANDOR_TIME_LIMIT` and `--time-limit` are
accepted but inert, and the manifest records that. Removing the A\* clock bound changed no
routing result — it never fired — only the four QAOA-10 fallback notes, which now name the
limit that stopped the search.

---

### Python API Usage

```python
from candor import load_backend, route
from candor.benchmarks import SUITE

# 1. Load a target quantum processor (synthetic or IBM Eagle)
hw = load_backend("synthetic")  # Or "fake_brisbane", "fake_kyoto"

# 2. Select an input quantum circuit
circ = SUITE["qaoa_6"]()

# 3. Route using the proposed noise-adaptive & commutativity-aware A* algorithm
result, info = route(
    circ,
    hw,
    method="A*-noise+comm",
    beta=10.0,    # Noise penalty multiplier
    weight=1.0,   # w=1.0 keeps the search admissible (see the heuristic section;
                  # this is least-cost within the searched model, not globally)
)

# 4. Inspect compilation results
print(f"Compilation Status    : {result.success}")
print(f"Inserted SWAP Gates   : {result.swaps}")
print(f"Noise-Weighted Cost   : {result.swap_cost:.3f}")
print(f"Success Probability   : {result.esp * 100:.1f}%")
print(f"Search States Visited : {result.nodes_expanded}")
print(f"Execution Runtime     : {result.runtime * 1000:.2f} ms")
```

#### Uploading a Custom OpenQASM Circuit

```python
from candor import load_backend, route, load_qasm

hw = load_backend("fake_brisbane")

with open("my_circuit.qasm", "r") as f:
    qasm_str = f.read()

circ = load_qasm(qasm_str)
result, info = route(circ, hw, method="A*-noise+comm", beta=15.0)
```

#### Direct Benchmark Against Qiskit Transpiler

```python
from candor import load_backend, compare_with_qiskit
from candor.benchmarks import qaoa_maxcut

hw = load_backend("synthetic")
circ = qaoa_maxcut(8)

# Run head-to-head comparison
cmp = compare_with_qiskit(circ, hw, beta=10.0)

print(f"Fidelity (ESP) Gain Over Qiskit Sabre : {cmp['esp_gain_pct']:+.1f}%")
print(f"Circuit Depth Reduction Over Sabre    : {cmp['depth_reduction_pct']:+.1f}%")
print(f"Net SWAP Reduction Over Sabre         : {cmp['swap_reduction']:+d} SWAPs")
```

---

### Running Batch Benchmarks

Run all algorithms (including Qiskit Sabre and Lookahead, plus CANDOR-Randomized) across the complete benchmark suite:

```bash
python run_benchmarks.py --backend synthetic --beta 10.0 --out results
```

Benchmark specific algorithms:

```bash
python run_benchmarks.py --methods A*-noise+comm Qiskit-Sabre CANDOR-Randomized
```

Add `--fidelity` to execute noisy Monte Carlo simulations in Qiskit Aer:

```bash
python run_benchmarks.py --backend fake_brisbane --fidelity
```

---

### Launching the Dashboard

Start the high-performance interactive Streamlit application:

```bash
streamlit run app.py
```

Open your browser to `http://localhost:8501`.

---

### Running the Test Suite

Execute the automated test suite verifying correctness, heuristic admissibility, and triangle consistency:

```bash
python -m pytest tests/
```

---

## 📜 Provenance: superseded pilot results (do not cite)

> **Nothing in this section is a current result.** Every number below was produced before
> the December 2026 fairness fixes, under a protocol now known to be invalid for
> comparison. The section exists so that the project's history is auditable: anyone who
> has seen an earlier version of this README, or an earlier CV bullet, can find the number
> here and read why it was withdrawn.
>
> **Do not cite, quote, or reuse any figure in this section** — not in the report, not in a
> CV, not in an application. Current numbers are in
> [the headline comparison](#-headline-comparison-candor-vs-sabre-current-protocol).

### Why the pilot protocol was invalid

| Defect | Effect on the numbers | Issue |
|---|---|---|
| **Mismatched initial layouts** | SABRE chose its own layout while CANDOR was given a greedy placement. The two routers were solving different problems. | `K-7` |
| **`region=True`** | Each circuit was routed on a sub-region sized from that circuit (7–12 qubits), so no two rows shared a device. | `K-4`, `K-11` |
| **Two depth definitions** | SABRE depth was read after Qiskit's optimization passes; CANDOR depth on the raw emitted order. | `K-10` |
| **Fallback rows unmarked** | Budget-exhausted greedy fallbacks were reported with `success=True` and no flag, indistinguishable from completed A\* results. | `K-2` |
| **"Qiskit Stoch" was not Qiskit** | The column labelled StochasticSwap was a randomized router written in this repository, never validated against Qiskit's pass. Qiskit 2.x has since removed that pass entirely. | `K-8` |
| **Qiskit rows were unverified** | Every Qiskit row read `unitary_check=not-run`, so verified CANDOR results were tabulated against unverified Qiskit results. | `K-7`, `K-18` |
| **Asserts stripped under `-O`** | Verification could silently no-op depending on how Python was invoked. | `K-1` |

### Withdrawn claims

Each of these appeared in an earlier README, CV bullet, or both. All are withdrawn.

| Withdrawn claim | Why it does not hold |
|---|---|
| **54.5% SWAP reduction** | Compares CANDOR against *Greedy*, not SABRE, and the Greedy figure (22 SWAPs on QAOA-8) is itself from a budget-exhausted run. Listed in `PROJECT_BRIEF.md` §9. |
| **−23.5% depth** (QAOA-8, 17 → 13 layers) | Mismatched layouts, and the two depths were measured by different definitions (`K-10`). Listed in `PROJECT_BRIEF.md` §9. |
| **−18.2% depth** (QAOA-10, 22 → 18 layers) | Same two defects, and the CANDOR row is a budget-exhausted fallback. |
| **−14.3% depth** (QAOA-6, 14 → 12 layers) | Same two defects. |
| **+12.7% ESP** (QAOA-8, 56.9% → 64.2%) | Mismatched layouts; the two ESP values were computed on differently sized devices under `region=True`. |
| **+98% ESP** | **No results file ever contained this figure.** It was not reproducible from any CSV in the repository. Listed in `PROJECT_BRIEF.md` §9. |
| **97.0% search pruning** | Compares the expansion count of BFS against that of A\*-noise+comm. That measures two different algorithms, not pruning within one. Listed in `PROJECT_BRIEF.md` §9. |
| **"Beat SabreSwap"** | Unqualified, and produced under mismatched layouts. Under the current fair protocol CANDOR does *not* beat SABRE at Qiskit's default settings. Listed in `PROJECT_BRIEF.md` §9. |
| **"127Q IBM Eagle" hardware results** | **No hardware was ever used.** All figures are simulation on a synthetic heavy-hex device with generated coupler errors. Listed in `PROJECT_BRIEF.md` §9. |
| **"Guarantees cost-minimal routing"** | A\* is least-cost only within the searched model (fixed placement, relaxed DAG, frontier-restricted action set). The restriction gap is measured on small devices only (0 extra SWAPs on 200 of 200 instances of 5 to 9 qubits) and partially open for the 68-qubit device (`K-13`); fallback runs carry no guarantee. |
| **"Sub-millisecond interactive visualization ... zero UI latency"** | No latency was ever measured. There is no benchmark, no results file, and no test for dashboard render time. The dashboard is also outside the research question (ground rule 4), so this will not be measured rather than measured later. |

### Pilot benchmark table (superseded)

Seven algorithms, one instance and one seed each
($\beta = 10.0, w = 1.0, \text{node budget} = 20{,}000$, `region=True`, mismatched layouts):

| Circuit | Logical Qubits | 2Q Gates | BFS SWAPs | Greedy SWAPs | A\*-hop SWAPs | A\*-noise SWAPs | A\*-noise+comm SWAPs | Greedy ESP | A\*-noise+comm ESP |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| QAOA Max-Cut | 6 | 15 | 6 | 9 | 6 | 6 | 5 | 69.7% | 76.6% |
| QAOA Max-Cut | 8 | 28 | — *(timeout)* | 22 | 21 | 27 | 10 | 47.0% | 64.2% |
| QAOA Max-Cut | 10 | 45 | — *(timeout)* | 19 | 25 | 24 | 13 | 44.4% | 53.4% |
| QFT | 5 | 10 | 10 | 20 | 10 | 10 | 8 | 59.3% | 75.5% |
| QFT | 6 | 15 | — *(timeout)* | 40 | 12 | 12 | 12 | 33.0% | 62.9% |
| GHZ State | 8 | 7 | 0 | 0 | 0 | 0 | 0 | 94.1% | 94.1% |
| Random 2Q | 8 | 20 | 7 | 11 | 7 | 7 | 7 | 71.7% | 77.6% |

*(— indicates the search node budget was exhausted. Several QAOA-8 and QAOA-10 entries are
budget-exhausted greedy fallbacks that were not marked as such at the time.)*

### Pilot head-to-head table (superseded)

The "CANDOR Advantage" column below is the source of the withdrawn depth and ESP
percentages. The "Qiskit Stoch" column is not Qiskit (`K-8`).

| Circuit | CANDOR SWAPs | Qiskit Sabre SWAPs | Qiskit Stoch SWAPs | CANDOR Depth | Qiskit Sabre Depth | CANDOR ESP | Qiskit Sabre ESP | Qiskit Stoch ESP | Claimed "CANDOR Advantage" |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---|
| QAOA-6 | 5 | 5 | 8 | 12 | 14 | 76.6% | 76.0% | 71.1% | −14.3% Depth, +0.8% ESP |
| QAOA-8 | 10 | 13 | 24 | 13 | 17 | 64.2% | 56.9% | 44.6% | 3 fewer SWAPs, −23.5% Depth, +12.7% ESP |
| QAOA-10 | 13 | 12 | 18 | 18 | 22 | 53.4% | 54.9% | 43.9% | −18.2% Depth, −2.7% ESP |
| QFT-5 | 8 | 6 | 12 | 56 | 34 | 75.5% | 78.3% | 69.6% | +8.5% ESP vs CANDOR-Randomized |
| QFT-6 | 12 | 8 | 18 | 69 | 54 | 62.9% | 62.7% | 54.8% | +0.3% ESP vs Sabre, +14.6% ESP vs Stoch |
| GHZ-8 | 0 | 0 | 0 | 8 | 8 | 94.1% | 94.1% | 94.1% | Parity (zero SWAPs required) |
| Random-8 | 7 | 3 | 7 | 27 | 12 | 77.6% | 80.0% | 76.4% | Parity with CANDOR-Randomized |

### Pilot randomized-baseline figures (superseded)

`CANDOR-Randomized` against `A*-noise+comm`, pilot protocol:

- QAOA-8: 10 SWAPs vs 24, depth 13 vs 23, ESP 64.2% vs 44.6%.
- QFT-6: 12 SWAPs vs 18, ESP 62.9% vs 54.8%.

Both comparisons are CANDOR against another CANDOR baseline. Neither says anything about
Qiskit.

### Pilot figures

These plots were rendered from the pilot data above and are kept for the same reason.

<div align="center">

![Benchmark Comparison](assets/comparison.png)

*Figure (superseded): multi-algorithm SWAP and ESP comparison, pilot protocol.*

</div>

<div align="center">

![CANDOR vs Qiskit Transpiler Comparison](assets/qiskit_comparison.png)

*Figure (superseded): head-to-head against Qiskit SabreSwap and CANDOR's own randomized
baseline, pilot protocol with mismatched layouts.*

</div>

<div align="center">

![A* Convergence Trajectory](assets/convergence_trace.png)

*Figure: convergence of $g(n)$, $h(n)$ and $f(n)$ with frontier size on QAOA-6. This one
illustrates search behaviour rather than a comparison, but it was rendered under the pilot
protocol.*

</div>

<div align="center">

![Runtime & Memory Scaling](assets/runtime_memory_comparison.png)

*Figure (superseded): runtime (log scale) and peak memory across algorithms on QAOA-8.
Timing here was taken with `tracemalloc` active for every row, which biases it (`K-12`);
timing and memory runs are not yet separated.*

</div>

---

## 📚 Scientific Literature & References

**[docs/REFERENCES.md](docs/REFERENCES.md) is this project's single bibliography.** It carries every
work cited anywhere in the repository, each with one status saying whether its record was matched to a publisher or arXiv listing, and
whether the figures quoted from it were confirmed. Where any document here disagrees with that file, that file is correct.

The works below are the ones this README refers to directly. Entry numbers in brackets are the
reference IDs in that file.

1. **Cowtan, A., Dilkes, S., Duncan, R., Krajenbrink, A., Simmons, W., & Sivarajah, S. (2019).** *On the Qubit Routing Problem.* 14th Conference on the Theory of Quantum Computation, Communication and Cryptography (TQC 2019). [arXiv:1902.08091](https://arxiv.org/abs/1902.08091). [R29]
2. **Li, G., Ding, Y., & Xie, Y. (2019).** *Tackling the Qubit Mapping Problem for NISQ-Era Quantum Devices.* In *Proceedings of the Twenty-Fourth International Conference on Architectural Support for Programming Languages and Operating Systems (ASPLOS '19)*, 1001–1014. [DOI: 10.1145/3297858.3304023](https://doi.org/10.1145/3297858.3304023). [R4]
3. **Zulehner, A., Paler, A., & Wille, R. (2019).** *An Efficient Methodology for Mapping Quantum Circuits to the IBM QX Architectures.* *IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems*, 38(7), 1226–1236, July 2019. [DOI: 10.1109/TCAD.2018.2846658](https://doi.org/10.1109/TCAD.2018.2846658). Preprint [arXiv:1712.04722](https://arxiv.org/abs/1712.04722) (2017). [R1]
4. **Siraichi, M. Y., Santos, V. F. dos, Collange, C., & Pereira, F. M. Q. (2018).** *Qubit Allocation.* In *Proceedings of the 2018 International Symposium on Code Generation and Optimization (CGO 2018)*, 113–125. [DOI: 10.1145/3168822](https://doi.org/10.1145/3168822). [R24]
5. **Wille, R., Burgholzer, L., & Zulehner, A. (2019).** *Mapping Quantum Circuits to IBM QX Architectures Using the Minimal Number of SWAP and H Operations.* In *Proceedings of the 56th Annual Design Automation Conference (DAC '19)*, 1–6. [DOI: 10.1145/3316781.3317859](https://doi.org/10.1145/3316781.3317859). [R16]
6. **Botea, A., Kishimoto, A., & Marinescu, R. (2018).** *On the Complexity of Quantum Circuit Compilation.* *Proceedings of the International Symposium on Combinatorial Search (SoCS)*, 9(1), 138–142. [DOI: 10.1609/socs.v9i1.18463](https://doi.org/10.1609/socs.v9i1.18463). [R26]
7. **Itoko, T., Raymond, R., Imamichi, T., & Matsuo, A. (2020).** *Optimization of quantum circuit mapping using gate transformation and commutation.* *Integration*, 70, 43–50. [DOI: 10.1016/j.vlsi.2019.10.004](https://doi.org/10.1016/j.vlsi.2019.10.004). The formulation this project adopts. [R3]
8. **Murali, P., Baker, J. M., Javadi-Abhari, A., Chong, F. T., & Martonosi, M. (2019).** *Noise-Adaptive Compiler Mappings for Noisy Intermediate-Scale Quantum Computers.* ASPLOS '19, 1015–1029. [DOI: 10.1145/3297858.3304075](https://doi.org/10.1145/3297858.3304075). Preprint [arXiv:1901.11054](https://arxiv.org/abs/1901.11054). The log-fidelity mapping and routing objective. [R7]
9. **Zhang, C., Hayes, A. B., Qiu, L., Jin, Y., Chen, Y., & Zhang, E. Z. (2021).** *Time-optimal Qubit mapping.* ASPLOS '21, 360–374. [DOI: 10.1145/3445814.3446706](https://doi.org/10.1145/3445814.3446706). TOQM: an exact A* router with an admissible max-over-remaining-gates heuristic and an optimality proof. It minimises circuit time in cycles, not SWAP count. [R6]
10. **Wille, R., & Burgholzer, L. (2023).** *MQT QMAP: Efficient Quantum Circuit Mapping.* [arXiv:2301.11935](https://arxiv.org/abs/2301.11935). The independent exact solver used in [docs/OPTIMALITY_CHECK.md](docs/OPTIMALITY_CHECK.md). [R15]
11. **Tan, B., & Cong, J. (2021).** *Optimality Study of Existing Quantum Computing Layout Synthesis Tools.* *IEEE Transactions on Computers*, 70(9), 1363–1373. [DOI: 10.1109/TC.2020.3009140](https://doi.org/10.1109/TC.2020.3009140). Preprint [arXiv:2002.09783](https://arxiv.org/abs/2002.09783) (2020). [R17]
12. **Xu, H.-Z., et al. (2025).** *QSteed: A Resource-Virtualized and Hardware-Aware Quantum Compilation Framework.* [arXiv:2501.06993](https://arxiv.org/abs/2501.06993). The closest prior art to this project's cost function. [R10]
13. **Sadlier, R. J., & Humble, T. S. (2019).** *Near-optimal routing of noisy quantum states.* Quantum Communications and Quantum Imaging XVII, Proc. SPIE. [DOI: 10.1117/12.2526670](https://doi.org/10.1117/12.2526670). [R9]

---

## 🤖 Use of AI development tools

The research question, the router design, the experimental design and the claims in this work
are the author's own. Claude Code was used as a development tool for implementing and
refactoring the routing package, authoring the test suite, writing the benchmark, scaling,
structure and comparison harnesses, scheduling and scoring the IBM Quantum hardware runs,
building the reproduction pipeline, and drafting the documentation — including the project
report, the issue and decision logs, and this README. All generated output was reviewed,
tested and verified by the author, who takes full responsibility for the correctness and
originality of this work.

The list above is not an estimate. It comes from an audit of the repository's own history —
`docs/AI_USE_AUDIT.md` — which classifies every commit by the files it touched and names the
commits behind each category. At the time of the audit, 57 of the
repository's 70 commits carried a `Co-Authored-By` trailer. Those trailers remain in history and were deliberately **not** rewritten: doing so
would change every subsequent commit hash and break the hashes cited in
`docs/HARDWARE_LOG.md` and `results/run-manifest.txt`, which are the reproducibility record.
New commits carry no trailer. The policy is recorded as `docs/DECISIONS.md` D-43, and the
paper's version of this paragraph is `docs/DISCLOSURE.md`.

---

## 👤 Author & License

Developed with passion by **Samarth** ([@Bazuka13](https://github.com/Bazuka13)).

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
