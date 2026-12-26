"""Fidelity-scored placement (docs/FAIRNESS_EXPERIMENTS.md section 8) and the baselines' effort settings."""
import math

import networkx as nx
import pytest
from qiskit import QuantumCircuit

from candor.circuit import CX_COUNT, DependencyDAG, prepare_circuit
from candor.hardware import Hardware
from candor.placement import _gate_costs, greedy_placement, scored_placement
from candor.qiskit_bench import qiskit_sabre_decay_route


def line(errors):
    edges = [(i, i + 1) for i in range(len(errors))]
    graph = nx.Graph()
    graph.add_weighted_edges_from([(u, v, e) for (u, v), e in zip(edges, errors)], weight="error")
    return Hardware("line", graph)


def dag(*pairs, n=2):
    qc = QuantumCircuit(n)
    for a, b in pairs:
        qc.cx(a, b)
    return DependencyDAG(prepare_circuit(qc), commutative=True)


def test_uses_the_best_coupler_only_when_it_sees_errors():
    hw = line([0.05, 0.05, 0.05, 0.001, 0.05])
    assert set(scored_placement(dag((0, 1)), hw)) == {3, 4}
    assert set(scored_placement(dag((0, 1)), hw, use_errors=False)) == {0, 1}      # all couplers alike: the first candidate


def test_blind_score_ignores_a_change_of_errors_with_the_same_mean():
    a, b = line([0.01, 0.02, 0.03, 0.04]), line([0.04, 0.03, 0.02, 0.01])
    circuit = dag((0, 1), (1, 2), n=3)
    place = lambda hw: scored_placement(circuit, hw, use_errors=False)
    assert place(a) == place(b)


def test_gate_costs_are_the_cheapest_meeting_by_hand():
    hw = line([0.01, 0.02, 0.03])
    l1, l2, l3 = (-math.log1p(-e) for e in (0.01, 0.02, 0.03))
    cost = _gate_costs(hw, hw.err)
    assert cost[1][0, 1] == pytest.approx(l1)
    assert cost[2][0, 2] == pytest.approx(min(3 * l1 + 2 * l2, 3 * l2 + 2 * l1))
    assert cost[1][0, 3] == pytest.approx(min(3 * l1 + 3 * l2 + l3, 3 * l1 + 3 * l3 + l2, 3 * l2 + 3 * l3 + l1))


@pytest.mark.parametrize("use_errors", (True, False))
def test_every_qubit_gets_its_own_place(use_errors):
    hw = line([0.01] * 9)
    layout = scored_placement(dag((0, 1), (2, 3), (1, 4), n=6), hw, use_errors=use_errors)
    assert len(layout) == len(set(layout)) == 6 and all(0 <= p < hw.n for p in layout)


def test_the_greedy_placement_is_always_a_candidate():
    """So the scored placement can never score worse than it."""
    from scripts.expanded_set import expanded_set
    from scripts.week3_common import device
    hw = device(0)
    cost = _gate_costs(hw, hw.err)
    count = lambda g: CX_COUNT.get(g.name, 2)
    for entry in expanded_set()[:60:12]:
        d = DependencyDAG(prepare_circuit(entry["build"]()), commutative=True)
        score = lambda l2p: sum(cost[count(g)][tuple(l2p[q] for q in g.qubits)] for g in d.gates if len(g.qubits) == 2)
        assert score(scored_placement(d, hw)) <= score(greedy_placement(d, hw)) + 1e-9


def test_more_sabre_trials_never_add_swaps():
    from scripts.expanded_set import expanded_set
    from scripts.week3_common import device
    hw, circuit = device(0), prepare_circuit(expanded_set()[40]["build"]())
    layout = list(greedy_placement(DependencyDAG(circuit, commutative=True), hw))
    swaps = [qiskit_sabre_decay_route(circuit, hw, initial_layout=layout, trials=t)[0].swaps for t in (1, 5, 100)]
    assert swaps == sorted(swaps, reverse=True)


def test_tket_places_every_qubit_with_its_own_placements():
    pytest.importorskip("pytket")
    from candor.tket_bench import tket_route
    from scripts.expanded_set import expanded_set
    from scripts.week3_common import device
    hw, circuit = device(0), expanded_set()[40]["build"]()
    for aware, name in ((False, "GraphPlacement"), (True, "NoiseAwarePlacement")):
        res, _ = tket_route(circuit, hw, noise_aware_placement=aware)
        assert len(set(res.l2p_init)) == circuit.num_qubits and name in res.note
        again, _ = tket_route(circuit, hw, initial_layout=list(res.l2p_init))
        assert again.swaps <= res.swaps + 6                   # the completed layout is a sensible start, not a scattered one
