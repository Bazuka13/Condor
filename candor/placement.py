"""Initial Logical-to-Physical Qubit Placement Strategies.

Provides strategies for embedding logical program qubits (q in L) into
physical hardware vertices (p in V_P) before routing begins:
1. Trivial Placement: Direct 1-to-1 index matching (q_i -> P_i).
2. Greedy Interaction-Graph Placement: Analyzes the circuit's two-qubit interaction
   frequency graph and embeds heavily interacting logical qubits into well-connected,
   low-noise hardware clusters.
3. Scored Placement: ranks many greedy placements by expected success probability. The idea is
   not ours: t|ket>'s noise-aware graph placement (Sivarajah et al., 2020) and Murali et al.
   (ASPLOS 2019) score initial placements by fidelity. Off by default; used only by the
   placement test of docs/FAIRNESS_EXPERIMENTS.md section 8.
"""

from __future__ import annotations
import math
from typing import Callable, Dict, List, Optional, Set, Tuple

import numpy as np

from .circuit import CX_COUNT, DependencyDAG
from .hardware import Hardware


def trivial_placement(dag: DependencyDAG, hw: Hardware) -> Tuple[int, ...]:
    """Map logical qubit q_i directly to physical qubit P_i.

    Args:
        dag: Circuit DependencyDAG.
        hw: Target Hardware topology.

    Returns:
        Tuple where index q corresponds to physical qubit p.
    """
    return tuple(range(dag.n_qubits))


def greedy_placement(dag: DependencyDAG, hw: Hardware) -> Tuple[int, ...]:
    """Greedy Interaction-Graph Placement.

    Analyzes two-qubit gate interaction frequencies:
    1. Computes the weighted degree of each logical qubit.
    2. Places the most heavily interacting logical qubit onto the hardware node with
       highest physical degree and lowest average coupler noise.
    3. Greedily places each subsequent logical qubit onto the available hardware node
       that minimizes weighted hardware distance to already placed interacting qubits.

    Args:
        dag: Circuit DependencyDAG.
        hw: Target Hardware topology.

    Returns:
        Tuple where index q corresponds to physical qubit p.
    """
    # Calculate mean coupler error per physical qubit
    node_noise: List[float] = [
        sum(hw.err(u, v) for v in hw.adj[u]) / max(1, len(hw.adj[u]))
        for u in range(hw.n)
    ]
    return _construct(dag, hw, None, lambda p: node_noise[p])


def _construct(dag: DependencyDAG, hw: Hardware, start: Optional[int], tie_break: Callable[[int], float]) -> Tuple[int, ...]:
    """The greedy construction. The most interacting logical qubit goes to `start`, or, when
    that is None, to the best-connected device qubit. `tie_break` settles equal distances."""
    n = dag.n_qubits
    weights = dag.interaction_counts()
    degrees = [0] * n
    for (a, b), w in weights.items():
        degrees[a] += w
        degrees[b] += w

    l2p: Dict[int, int] = {}
    free: Set[int] = set(range(hw.n))

    # Order logical qubits by interaction volume
    order = sorted(range(n), key=lambda q: -degrees[q])
    first = order[0]

    # Best initial seed: highest degree, then the tie-break (lowest noise for greedy placement)
    l2p[first] = min(free, key=lambda p: (-len(hw.adj[p]), tie_break(p))) if start is None else start
    free.discard(l2p[first])

    remaining = set(order[1:])
    while remaining:
        # Choose remaining logical qubit with highest connection to placed qubits
        q = max(
            remaining,
            key=lambda x: (
                sum(
                    w for (a, b), w in weights.items()
                    if (a == x and b in l2p) or (b == x and a in l2p)
                ),
                degrees[x],
            ),
        )

        def score_node(p: int) -> Tuple[float, float]:
            weighted_dist = sum(
                w * hw.dist[p][l2p[o]]
                for (a, b), w in weights.items()
                for o in ((b,) if a == q and b in l2p else (a,) if b == q and a in l2p else ())
            )
            return (weighted_dist, tie_break(p))

        best_phys = min(free, key=score_node)
        l2p[q] = best_phys
        free.discard(best_phys)
        remaining.discard(q)

    return tuple(l2p[q] for q in range(n))


def _gate_costs(hw: Hardware, errors: Callable[[int, int], float]) -> Dict[int, np.ndarray]:
    """cost[m][p, q]: -log of the best probability of bringing qubits on p and q together and
    running a gate of m CNOTs. A SWAP is three CNOTs on its coupler."""
    loss = np.full((hw.n, hw.n), np.inf)
    for u, v in hw.edges:
        loss[u, v] = loss[v, u] = -math.log1p(-errors(u, v))
    move = 3 * loss
    np.fill_diagonal(move, 0.0)
    for k in range(hw.n):                                   # all-pairs cheapest chain of SWAPs
        move = np.minimum(move, move[:, k, None] + move[None, k, :])
    out = {}
    for m in (1, 2, 3):                                     # cx and cz, rzz and cp, swap
        meet = np.full((hw.n, hw.n), np.inf)
        for u, v in hw.edges:
            for a, b in ((u, v), (v, u)):                   # p travels to a, q to b, the gate runs on (a, b)
                meet = np.minimum(meet, move[:, a, None] + m * loss[a, b] + move[None, b, :])
        out[m] = meet
    return out


def scored_placement(dag: DependencyDAG, hw: Hardware, *, use_errors: bool = True) -> Tuple[int, ...]:
    """The candidate placement with the highest expected success probability.

    Candidates: the greedy construction started from every device qubit, ties broken by qubit
    number, then `greedy_placement`. Every two-qubit gate is charged its cheapest way to meet
    and run, as if the qubits started from the placement each time.

    Args:
        dag: Circuit DependencyDAG.
        hw: Target Hardware topology.
        use_errors: Score with the calibrated error of every coupler. False scores the same
            candidates as if every coupler had the device's mean error, which is the control.
    """
    average = hw.mean_error()
    cost = _gate_costs(hw, hw.err if use_errors else (lambda u, v: average))
    pairs = [(*g.qubits, CX_COUNT.get(g.name, 2)) for g in dag.gates if len(g.qubits) == 2]
    candidates = [_construct(dag, hw, p, lambda q: q) for p in range(hw.n)] + [greedy_placement(dag, hw)]
    score = lambda l2p: round(sum(cost[m][l2p[a], l2p[b]] for a, b, m in pairs), 9)   # equal sums are ties
    return min(candidates, key=score)
