"""Qiskit Transpiler Benchmarking and Integration Module.

Provides direct, side-by-side benchmarking against Qiskit's built-in transpiler
routing passes:
1. 'Qiskit-Sabre' (SabreSwap: Qiskit's flagship heuristic lookahead router)
2. 'Qiskit-Basic' (BasicSwap: naive greedy shortest-path router)

It also provides CANDOR's own randomized trial baseline, `randomized_route`. That
router is NOT Qiskit's StochasticSwap: it is written in this module. Qiskit 2.x
removed the StochasticSwap routing plugin, so the real pass cannot be called on the
pinned environment at all. It is named 'CANDOR-Randomized' so that no results table
can present it as a Qiskit result (KNOWN_ISSUES K-8).
3. 'Qiskit-Lookahead-L1' (LookaheadSwap: multi-step lookahead heuristic). Run at
   optimization level 1 only; at level 0 with a fixed layout its search does not
   terminate in usable time on a 68-qubit device (KNOWN_ISSUES K-21).
4. 'Qiskit-Sabre-L0-decay' (SabreSwap with heuristic='decay' at optimization
   level 0, matched layout). Qiskit's own level-0 preset pins heuristic='basic',
   so the fair-protocol column differs from level 1 in the routing heuristic as
   well as the layout and the optimization passes. This configuration holds the
   heuristic at 'decay' so those factors can be separated
   (docs/SABRE_COMPARISON_PLAN.md).

Computes identical, rigorous evaluation metrics on the target hardware:
- SWAP gate overhead
- Final circuit depth
- Cumulative noise-weighted SWAP cost (1 + beta * eps)
- Estimated Success Probability (ESP = prod(1 - gate_error))
- Wall-clock compilation runtime
"""

from __future__ import annotations
import math
import random
import time
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx
from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import SwapGate
from qiskit.transpiler import CouplingMap, PassManager
from qiskit.transpiler.passes import CheckMap, SabreLayout, SabreSwap
from qiskit.transpiler.preset_passmanagers import generate_preset_pass_manager

from .circuit import CX_COUNT, DependencyDAG, prepare_circuit
from .hardware import Hardware
from .placement import greedy_placement, trivial_placement
from .problem import RouteResult, evaluate


def _build_coupling_map(hw: Hardware) -> CouplingMap:
    """Build a bidirectional Qiskit CouplingMap from Hardware graph edges."""
    edges: List[List[int]] = []
    for u, v in hw.edges:
        edges.append([u, v])
        edges.append([v, u])
    return CouplingMap(edges)


def _extract_layouts(
    transpiled: QuantumCircuit,
    n_logical: int,
) -> Tuple[Tuple[int, ...], Tuple[int, ...]]:
    """Recover initial and final logical-to-physical mappings from a transpiled circuit.

    `l2p_final[l]` is the physical qubit holding logical qubit `l` after every
    routing permutation has been applied. At v0.1-baseline this was left empty
    for all Qiskit results, which made `noisy_fidelity` raise IndexError on every
    one of them (KNOWN_ISSUES K-2).

    Falls back to the identity mapping when the transpiler reports no layout,
    which is the correct interpretation: no layout means no permutation.
    """
    identity = tuple(range(n_logical))
    layout = getattr(transpiled, "layout", None)
    if layout is None:
        return identity, identity

    def _read(fn_name: str) -> Tuple[int, ...]:
        fn = getattr(layout, fn_name, None)
        if fn is None:
            return ()
        try:
            indices = fn(filter_ancillas=True)
        except TypeError:
            indices = fn()
        except Exception:
            return ()
        if indices is None:
            return ()
        return tuple(int(p) for p in indices)[:n_logical]

    l2p_init = _read("initial_index_layout") or identity
    l2p_final = _read("final_index_layout") or l2p_init
    return l2p_init, l2p_final


def randomized_route(
    circ: QuantumCircuit,
    hw: Hardware,
    *,
    trials: int = 25,
    seed: int = 42,
    beta: float = 10.0,
    placement: str = "greedy",
) -> RouteResult:
    """Randomized trial-based swap routing. A CANDOR baseline, NOT a Qiskit pass.

    This is written in this repository. It resembles the general idea of a
    trial-based randomized router, but it is not Qiskit's StochasticSwap and was
    never validated against it. Qiskit 2.x removed that plugin entirely, so no
    comparison against the real pass is possible on the pinned environment.
    Do not describe its results as Qiskit results (KNOWN_ISSUES K-8).

    At each non-adjacent frontier barrier:
    1. Samples a random ready gate.
    2. Explores random candidate SWAPs along the shortest physical coupler path.
    3. Evaluates total frontier distance after candidate SWAPs across `trials` randomized attempts.
    4. Commits the swap minimizing total distance.

    Args:
        circ: Input Qiskit QuantumCircuit.
        hw: Hardware architecture.
        trials: Number of randomized candidate swap trials per decision step.
        seed: Random seed for deterministic reproducibility.
        beta: Coupler error penalty multiplier.
        placement: Initial placement ('greedy' or 'trivial').

    Returns:
        RouteResult populated with schedule metrics.
    """
    t0 = time.perf_counter()
    prepared = prepare_circuit(circ)
    dag = DependencyDAG(prepared, commutative=False)

    l2p0 = (
        greedy_placement(dag, hw)
        if placement == "greedy"
        else trivial_placement(dag, hw)
    )
    l2p = list(l2p0)
    done_mask = 0
    all_done = (1 << dag.n_gates) - 1
    ops: List[Tuple[Any, ...]] = []
    rng = random.Random(seed)

    while done_mask != all_done:
        # Settle phase: execute all ready gates that are physically adjacent
        progressed = True
        while progressed:
            progressed = False
            for gi in range(dag.n_gates):
                if done_mask & (1 << gi):
                    continue
                if (dag.pred_mask[gi] & ~done_mask) != 0:
                    continue

                g = dag.gates[gi]
                if len(g.qubits) == 1:
                    done_mask |= 1 << gi
                    ops.append(("gate", gi, (l2p[g.qubits[0]],)))
                    progressed = True
                    break
                elif len(g.qubits) == 2:
                    u, v = l2p[g.qubits[0]], l2p[g.qubits[1]]
                    if hw.has_edge(u, v):
                        done_mask |= 1 << gi
                        ops.append(("gate", gi, (u, v)))
                        progressed = True
                        break

        if done_mask == all_done:
            break

        # Frontier: uncompleted gates with satisfied dependencies
        frontier = [
            gi
            for gi in range(dag.n_gates)
            if not (done_mask & (1 << gi)) and (dag.pred_mask[gi] & ~done_mask) == 0
        ]
        if not frontier:
            break

        best_swap: Optional[Tuple[int, int]] = None
        best_score = math.inf

        for _ in range(trials):
            gi = rng.choice(frontier)
            g = dag.gates[gi]
            if len(g.qubits) < 2:
                continue

            pu, pv = l2p[g.qubits[0]], l2p[g.qubits[1]]
            path = nx.shortest_path(hw.graph, pu, pv)
            if len(path) < 2:
                continue

            idx = rng.randint(0, len(path) - 2)
            su, sv = path[idx], path[idx + 1]

            # Tentative swap score
            test_l2p = list(l2p)
            for q, p in enumerate(test_l2p):
                if p == su:
                    test_l2p[q] = sv
                elif p == sv:
                    test_l2p[q] = su

            score = sum(
                hw.dist[
                    test_l2p[dag.gates[fgi].qubits[0]],
                    test_l2p[dag.gates[fgi].qubits[1]],
                ]
                for fgi in frontier
                if len(dag.gates[fgi].qubits) == 2
            )
            if score < best_score:
                best_score = score
                best_swap = (su, sv)

        if best_swap is None:
            # Deterministic fallback to first hop along shortest path of first frontier gate
            gi = frontier[0]
            g = dag.gates[gi]
            pu, pv = l2p[g.qubits[0]], l2p[g.qubits[1]]
            path = nx.shortest_path(hw.graph, pu, pv)
            best_swap = (path[0], path[1])

        su, sv = best_swap
        for q, p in enumerate(l2p):
            if p == su:
                l2p[q] = sv
            elif p == sv:
                l2p[q] = su
        ops.append(("swap", su, sv))

    runtime = time.perf_counter() - t0
    metrics = evaluate(hw, dag, l2p0, ops, beta=beta)

    return RouteResult(
        method="CANDOR-Randomized",
        success=(done_mask == all_done),
        ops=ops,
        l2p_init=tuple(l2p0),
        l2p_final=metrics["l2p_final"],
        swaps=metrics["swaps"],
        swap_cost=metrics["swap_cost"],
        esp=metrics["esp"],
        runtime=runtime,
        note="CANDOR randomized trial baseline (not a Qiskit pass)",
    )


# Label put on SWAP gates that were already in the circuit, so that the scorer can tell them
# from the ones the router inserted (KNOWN_ISSUES K-32). Labels do not affect routing.
PROGRAM_SWAP = "program_swap"


def _mark_program_swaps(circ: QuantumCircuit) -> QuantumCircuit:
    """Copy of `circ` with its own SWAP gates labelled, everything else unchanged."""
    marked = circ.copy_empty_like()
    for inst in circ.data:
        if inst.operation.name == "swap":
            inst = inst.replace(operation=SwapGate(label=PROGRAM_SWAP))
        marked.append(inst)
    return marked


def _metrics_from_transpiled(
    transpiled: QuantumCircuit,
    hw: Hardware,
    beta: float,
) -> Tuple[int, float, float, List[Tuple[Any, ...]]]:
    """Read SWAP count, noise-weighted cost, ESP and the op sequence off a transpiled circuit.

    Counts only the SWAPs the router inserted: one that was already in the circuit carries
    the PROGRAM_SWAP label and is scored as an ordinary two-qubit gate, as CANDOR scores it.

    Shared by every Qiskit-routed baseline so that each one is scored by exactly the
    same accounting. ESP here is a MODEL PREDICTION -- a product of reported per-gate
    error rates -- and is never a measured fidelity.

    Args:
        transpiled: Circuit produced by Qiskit, already mapped to physical qubits.
        hw: Hardware whose calibration supplies the per-coupler error rates.
        beta: Noise penalty multiplier used for the noise-weighted SWAP cost.

    Returns:
        Tuple of (swaps, noise_cost, esp, ops).
    """
    swaps = 0
    noise_cost = 0.0
    logesp = 0.0
    ops: List[Tuple[Any, ...]] = []

    for inst in transpiled.data:
        op = inst.operation
        qs = inst.qubits
        if op.name == "swap" and op.label != PROGRAM_SWAP:
            u = transpiled.find_bit(qs[0]).index
            v = transpiled.find_bit(qs[1]).index
            e = hw.err(u, v)
            swaps += 1
            noise_cost += 1.0 + beta * e
            logesp += 3 * math.log1p(-e)
            ops.append(("swap", u, v))
        elif len(qs) == 2:
            u = transpiled.find_bit(qs[0]).index
            v = transpiled.find_bit(qs[1]).index
            e = hw.err(u, v)
            cnot_mult = CX_COUNT.get(op.name, 1)
            logesp += cnot_mult * math.log1p(-e)
            ops.append(("gate", -1, (u, v)))
        elif len(qs) == 1:
            u = transpiled.find_bit(qs[0]).index
            ops.append(("gate", -1, (u,)))

    return swaps, noise_cost, math.exp(logesp), ops


def qiskit_route(
    circ: QuantumCircuit,
    hw: Hardware,
    routing_method: str = "sabre",
    *,
    beta: float = 10.0,
    initial_layout: Optional[List[int]] = None,
    optimization_level: int = 0,
    seed: int = 42,
    display_name: Optional[str] = None,
) -> Tuple[RouteResult, Dict[str, Any]]:
    """Compile and route a circuit using Qiskit's built-in transpiler passes.

    Supports routing_method:
    - 'sabre': Qiskit SabreSwap pass
    - 'lookahead': Qiskit LookaheadSwap pass
    - 'basic': Qiskit BasicSwap pass

    Args:
        circ: Input QuantumCircuit.
        hw: Target Hardware architecture.
        routing_method: Routing pass name ('sabre', 'lookahead', 'basic').
        beta: Coupler error penalty multiplier.
        initial_layout: Initial logical-to-physical qubit mapping. Pass the same
            placement CANDOR was given so that the two routers are compared on
            identical layouts. Leaving this None lets Qiskit choose its own
            layout, which is the confound recorded as KNOWN_ISSUES K-9.
        optimization_level: Qiskit transpiler optimization level. Defaults to 0,
            the fair-protocol setting: level 0 applies no layout selection and no
            optimization passes, so the measured SWAPs and depth come from the
            routing pass alone. Level 1 and above re-optimize the circuit and
            may override the requested layout; report those as a separately
            labelled column, never as the headline comparison.
        seed: Random seed for deterministic compilation.
        display_name: Override for the reported method name. Used to label a
            non-default optimization level distinctly, e.g. 'Qiskit-Sabre-L1'.

    Returns:
        Tuple of (RouteResult, info_dict).
        info_dict contains:
            - 'routed_qc': Materialized transpiled QuantumCircuit.
            - 'depth': Final circuit depth.
            - 'hw': Hardware instance.
            - 'method': Routing method name.
    """
    method_key = routing_method.lower().strip()
    if display_name is None:
        display_name = f"Qiskit-{routing_method.capitalize()}"

    if method_key == "stochastic":
        raise ValueError(
            "'stochastic' is not a Qiskit routing method here. Qiskit 2.x removed the "
            "StochasticSwap routing plugin, and this repository's randomized router is "
            "its own baseline, not Qiskit's pass. Call randomized_route() directly, or "
            "use the 'CANDOR-Randomized' method, and do not report it as a Qiskit "
            "result (KNOWN_ISSUES K-8)."
        )

    if method_key not in ("sabre", "lookahead", "basic"):
        raise ValueError(
            f"Unsupported Qiskit routing method '{routing_method}'. "
            "Supported: 'sabre', 'lookahead', 'basic'."
        )

    cm = _build_coupling_map(hw)
    prepared = prepare_circuit(circ)

    t0 = time.perf_counter()
    transpiled = transpile(
        _mark_program_swaps(prepared),
        coupling_map=cm,
        initial_layout=initial_layout,
        routing_method=method_key,
        optimization_level=optimization_level,
        seed_transpiler=seed,
    )
    runtime = time.perf_counter() - t0

    swaps, noise_cost, esp, ops = _metrics_from_transpiled(transpiled, hw, beta)
    depth = transpiled.depth()

    l2p_init, l2p_final = _extract_layouts(transpiled, prepared.num_qubits)

    res = RouteResult(
        method=display_name,
        success=True,
        ops=ops,
        l2p_init=l2p_init,
        l2p_final=l2p_final,
        swaps=swaps,
        swap_cost=noise_cost,
        esp=esp,
        runtime=runtime,
        note=(
            f"Qiskit {method_key} (depth={depth}, optimization_level={optimization_level}, "
            f"layout={'matched to CANDOR' if initial_layout is not None else 'chosen by Qiskit'})"
        ),
    )

    return res, {
        "routed_qc": transpiled,
        "depth": depth,
        "hw": hw,
        "method": display_name,
        "optimization_level": optimization_level,
        "initial_layout": None if initial_layout is None else tuple(initial_layout),
        "prepared": prepared,
    }


# Configuration (b-decay) of docs/SABRE_COMPARISON_PLAN.md.
#
# Qiskit's level-0 preset instantiates SabreSwap with heuristic="basic" and the
# level-1 preset with heuristic="decay" (verified by pass-manager introspection;
# see results/sabre_matrix/pass_config_check.txt). So 'Qiskit-Sabre' and
# 'Qiskit-Sabre-L1' differ in three ways at once: the initial layout, Qiskit's
# optimization passes, and the routing heuristic. Only the first was an intended
# part of the fairness design. This configuration fixes the heuristic at "decay"
# while keeping level 0 and the matched layout, so the heuristic's contribution
# can be measured on its own.
SABRE_DECAY_HEURISTIC = "decay"
SABRE_DECAY_TRIALS = 5


def build_sabre_decay_pass_manager(
    cm: CouplingMap,
    *,
    seed: int = 42,
    initial_layout: Optional[List[int]] = None,
    trials: int = SABRE_DECAY_TRIALS,
) -> PassManager:
    """Build the level-0 pass manager whose routing heuristic is pinned to "decay".

    Starts from Qiskit's own optimization-level-0 preset, so the layout and
    translation stages are exactly the ones the fair protocol already uses, then
    replaces only the routing stage. The replacement keeps `CheckMap` ahead of the
    router, as the preset does. The preset's barrier passes are omitted because the
    benchmark circuits carry no final measurements, which makes them no-ops.

    Args:
        cm: Coupling map of the target device.
        seed: Transpiler seed, forwarded to SabreSwap for determinism.
        initial_layout: Logical-to-physical placement to pin. Pass CANDOR's
            placement to hold the layout constant across routers.
        trials: SabreSwap's own effort setting. It keeps the trial with the fewest SWAPs.

    Returns:
        A PassManager whose routing stage is a single SabreSwap with
        heuristic="decay" and the given number of trials.
    """
    pm = generate_preset_pass_manager(
        optimization_level=0,
        coupling_map=cm,
        initial_layout=initial_layout,
        routing_method="sabre",
        seed_transpiler=seed,
    )
    pm.routing = PassManager(
        [
            CheckMap(cm),
            SabreSwap(
                cm,
                heuristic=SABRE_DECAY_HEURISTIC,
                seed=seed,
                trials=trials,
            ),
        ]
    )
    return pm


def qiskit_sabre_decay_route(
    circ: QuantumCircuit,
    hw: Hardware,
    beta: float = 10.0,
    seed: int = 42,
    initial_layout: Optional[List[int]] = None,
    display_name: str = "Qiskit-Sabre-L0-decay",
    trials: int = SABRE_DECAY_TRIALS,
) -> Tuple[RouteResult, Dict[str, Any]]:
    """Route with SabreSwap at optimization level 0 and heuristic="decay".

    Configuration (b-decay). Identical to the 'Qiskit-Sabre' column in every
    respect except the routing heuristic, which Qiskit's level-0 preset would
    otherwise pin to "basic". Scored through the same accounting as every other
    Qiskit baseline, so the two columns are directly comparable.

    Args:
        circ: Input circuit.
        hw: Target hardware.
        beta: Noise penalty multiplier for the noise-weighted SWAP cost.
        seed: Transpiler seed. A fixed seed gives a deterministic circuit.
        initial_layout: Placement to pin, normally CANDOR's greedy placement.
        display_name: Column name reported in results.
        trials: Number of SabreSwap trials.

    Returns:
        Tuple of (RouteResult, info dict). The info dict records the heuristic and
        trial count actually used, so a results row can be traced to its
        configuration.
    """
    cm = _build_coupling_map(hw)
    prepared = prepare_circuit(circ)
    pm = build_sabre_decay_pass_manager(cm, seed=seed, initial_layout=initial_layout, trials=trials)

    t0 = time.perf_counter()
    transpiled = pm.run(_mark_program_swaps(prepared))
    runtime = time.perf_counter() - t0

    swaps, noise_cost, esp, ops = _metrics_from_transpiled(transpiled, hw, beta)
    depth = transpiled.depth()
    l2p_init, l2p_final = _extract_layouts(transpiled, prepared.num_qubits)

    res = RouteResult(
        method=display_name,
        success=True,
        ops=ops,
        l2p_init=l2p_init,
        l2p_final=l2p_final,
        swaps=swaps,
        swap_cost=noise_cost,
        esp=esp,
        runtime=runtime,
        note=(
            f"Qiskit sabre (depth={depth}, optimization_level=0, "
            f"heuristic={SABRE_DECAY_HEURISTIC}, trials={trials}, "
            f"layout={'matched to CANDOR' if initial_layout is not None else 'chosen by Qiskit'})"
        ),
    )

    return res, {
        "routed_qc": transpiled,
        "depth": depth,
        "hw": hw,
        "method": display_name,
        "optimization_level": 0,
        "initial_layout": None if initial_layout is None else tuple(initial_layout),
        "sabre_heuristic": SABRE_DECAY_HEURISTIC,
        "sabre_trials": trials,
        "prepared": prepared,
    }


# Configuration (c) of docs/SABRE_COMPARISON_PLAN.md.
#
# SABRE's published method chooses its own initial layout by reverse traversal:
# SabreLayout routes the circuit forwards and backwards, using the final mapping of
# one pass as the initial mapping of the next. The fair protocol replaces that with
# CANDOR's placement, which is the intended fairness change but also means SABRE
# never runs the layout its own paper proposes. This configuration gives it back,
# while keeping optimization level 0, so that "lost layout" and "lost optimization
# passes" can be separated.
SABRE_LAYOUT_TRIALS = 5


def sabre_reverse_traversal_layout(
    circ: QuantumCircuit,
    hw: Hardware,
    *,
    seed: int = 42,
) -> Tuple[int, ...]:
    """Compute SabreLayout's reverse-traversal placement, without routing.

    `skip_routing=True` makes the pass set a layout and stop, so the layout can be
    handed to another router unchanged. The circuit is NOT routed here.

    Args:
        circ: Input circuit, prepared or not.
        hw: Target hardware.
        seed: Seed for the layout trials.

    Returns:
        Tuple where index q is the physical qubit that logical qubit q starts on,
        in the same convention as `trivial_placement` and `greedy_placement`.
    """
    cm = _build_coupling_map(hw)
    prepared = prepare_circuit(circ)

    pm = PassManager(
        [
            SabreLayout(
                cm,
                seed=seed,
                swap_trials=SABRE_LAYOUT_TRIALS,
                layout_trials=SABRE_LAYOUT_TRIALS,
                skip_routing=True,
            )
        ]
    )
    pm.run(prepared)

    layout = pm.property_set["layout"]
    if layout is None:
        raise RuntimeError("SabreLayout produced no layout")

    # Layout maps virtual bits to physical indices; invert it into CANDOR's order.
    virtual = layout.get_virtual_bits()
    placement = [0] * prepared.num_qubits
    for bit, phys in virtual.items():
        try:
            q = prepared.find_bit(bit).index
        except Exception:
            continue
        if q < prepared.num_qubits:
            placement[q] = phys
    return tuple(placement)


def qiskit_sabre_own_layout_route(
    circ: QuantumCircuit,
    hw: Hardware,
    beta: float = 10.0,
    seed: int = 42,
    display_name: str = "Qiskit-Sabre-L0-ownlayout",
) -> Tuple[RouteResult, Dict[str, Any]]:
    """Configuration (c): SABRE at level 0 with its own reverse-traversal layout.

    Routes with the stock level-0 preset -- so the heuristic is Qiskit's own
    "basic", exactly as configuration (b) gets it -- but with SabreLayout's placement
    pinned instead of CANDOR's. (b) against this isolates the layout; this against
    (a) isolates the optimization passes.

    Args:
        circ: Input circuit.
        hw: Target hardware.
        beta: Noise penalty multiplier for the noise-weighted SWAP cost.
        seed: Seed for both the layout trials and the router.
        display_name: Column name reported in results.

    Returns:
        Tuple of (RouteResult, info dict), including the layout under
        "sabre_own_layout" so a row can be traced to the placement it used.
    """
    placement = sabre_reverse_traversal_layout(circ, hw, seed=seed)
    res, info = qiskit_route(
        circ,
        hw,
        routing_method="sabre",
        beta=beta,
        seed=seed,
        initial_layout=list(placement),
        optimization_level=0,
        display_name=display_name,
    )
    info["sabre_own_layout"] = placement
    info["layout_source"] = "SabreLayout reverse traversal"
    return res, info


def compare_with_qiskit(
    circ: QuantumCircuit,
    hw: Hardware,
    beta: float = 10.0,
    candor_method: str = "A*-noise+comm",
) -> Dict[str, Any]:
    """Execute a head-to-head comparison between CANDOR and Qiskit Transpiler.

    Returns a structured summary containing:
    - 'candor': RouteResult and circuit depth for CANDOR.
    - 'qiskit_sabre': RouteResult and circuit depth for Qiskit Sabre.
    - 'candor_randomized': RouteResult for CANDOR's own randomized baseline.
      Not a Qiskit pass; see randomized_route (KNOWN_ISSUES K-8).
    - 'esp_gain_pct': Percentage gain in Estimated Success Probability over Sabre.
    - 'depth_reduction_pct': Percentage reduction in circuit depth over Sabre.
    - 'swap_reduction': Net reduction in inserted SWAPs over Sabre.
    - 'cost_reduction_pct': Percentage reduction in noise-weighted cost over Sabre.
    """
    from .pipeline import build_routed_circuit, route

    # Run CANDOR
    r_qr, info_qr = route(circ, hw, method=candor_method, beta=beta)
    qc_qr = build_routed_circuit(r_qr, info_qr)
    depth_qr = qc_qr.depth()

    # Run Qiskit Sabre
    r_sabre, info_sabre = qiskit_route(circ, hw, routing_method="sabre", beta=beta)
    depth_sabre = info_sabre["depth"]

    # Run CANDOR's own randomized baseline (not a Qiskit pass)
    r_rand = randomized_route(circ, hw, beta=beta)

    esp_gain = (
        ((r_qr.esp - r_sabre.esp) / r_sabre.esp * 100.0)
        if r_sabre.esp > 0
        else 0.0
    )
    depth_red = (
        ((depth_sabre - depth_qr) / depth_sabre * 100.0)
        if depth_sabre > 0
        else 0.0
    )
    cost_red = (
        ((r_sabre.swap_cost - r_qr.swap_cost) / r_sabre.swap_cost * 100.0)
        if r_sabre.swap_cost > 0
        else 0.0
    )

    return {
        "candor": {"result": r_qr, "depth": depth_qr},
        "qiskit_sabre": {"result": r_sabre, "depth": depth_sabre},
        "candor_randomized": {"result": r_rand, "depth": 0},
        "esp_gain_pct": esp_gain,
        "depth_reduction_pct": depth_red,
        "swap_reduction": r_sabre.swaps - r_qr.swaps,
        "cost_reduction_pct": cost_red,
    }

