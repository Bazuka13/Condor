"""Routing Legality and Unitary Operator Equivalence Verification.

Provides correctness checks for a routed schedule:

1. Legality (`check_routing`):
   - Every SWAP occurs along an existing physical hardware coupler.
   - Two-qubit gates execute only between currently adjacent physical qubits.
   - No gate executes before all its DAG predecessors have completed.
   - Every gate in the circuit is executed exactly once.

2. Unitary equivalence (`check_unitary`):
   - Reconstructs the 2^n x 2^n operator of the scheduled circuit and checks
     U_routed == U_original * exp(i * phi), i.e. that out-of-order execution
     permitted by the commutation rules preserved program semantics.

Both report failure by raising a `VerificationError` subclass, never with a bare
`assert`. Asserts are removed from the bytecode under `python -O`, which turned
every check in this module into a silent no-op at v0.1-baseline (KNOWN_ISSUES K-1).

`check_unitary` returns a `UnitaryCheckStatus` rather than a bool, so that a
circuit too large to check is reported as *skipped* and is never mistaken for a
circuit that passed (KNOWN_ISSUES K-6).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple, Union

from qiskit import QuantumCircuit
from qiskit.quantum_info import Operator, random_statevector

from .problem import RoutingProblem

if TYPE_CHECKING:  # pragma: no cover - imported for type checkers only
    from .hardware import Hardware

DEFAULT_MAX_UNITARY_QUBITS = 10

# Operations carrying no unitary. Both checks ignore them: `transpile` inserts
# barriers, and measurement is not part of the operator being compared.
_NON_UNITARY_OPS = frozenset({"barrier", "measure", "reset", "delay", "snapshot"})


class VerificationError(Exception):
    """Base class for every correctness-check failure raised by this module."""


class RoutingLegalityError(VerificationError):
    """A routed schedule violates a hardware, dependency, or completeness constraint."""


class UnitaryEquivalenceError(VerificationError):
    """A routed schedule does not preserve the original circuit's unitary."""


@dataclass(frozen=True)
class UnitaryCheckStatus:
    """Outcome of a unitary equivalence check.

    Attributes:
        checked: True only if the operators were actually constructed and compared.
        equivalent: True/False when checked; None when the check was skipped.
        reason: Human-readable explanation, used for reporting and CSV columns.
    """

    checked: bool
    equivalent: Optional[bool]
    reason: str = ""

    @property
    def skipped(self) -> bool:
        """True when the check did not run at all."""
        return not self.checked

    @property
    def verified(self) -> bool:
        """True only for a check that ran and passed. A skipped check is not verified."""
        return self.checked and self.equivalent is True

    @property
    def label(self) -> str:
        """Short status string for results tables: 'passed', 'failed' or 'skipped'."""
        if not self.checked:
            return "skipped"
        return "passed" if self.equivalent else "failed"

    def __bool__(self) -> bool:
        """Truthy only when the check ran and passed.

        A skipped check is falsey on purpose: `if check_unitary(...)` must not
        read as success for a circuit nobody checked.
        """
        return self.verified


def check_routing(
    problem: RoutingProblem,
    l2p0: Tuple[int, ...],
    ops: List[Tuple[Any, ...]],
) -> None:
    """Validate physical legality of a routed schedule.

    Raises:
        RoutingLegalityError: if any hardware constraint, dependency order, or
            execution completeness condition is violated.
    """
    hw, dag = problem.hw, problem.dag
    l2p = list(l2p0)
    p2l = {p: q for q, p in enumerate(l2p)}
    done = 0

    for op in ops:
        if op[0] == "swap":
            _, u, v = op
            if not hw.has_edge(u, v):
                raise RoutingLegalityError(
                    f"Illegal SWAP on non-existent hardware coupler {(u, v)}."
                )
            qu, qv = p2l.pop(u, None), p2l.pop(v, None)
            if qu is not None:
                p2l[v] = qu
                l2p[qu] = v
            if qv is not None:
                p2l[u] = qv
                l2p[qv] = u
        else:
            _, gi, phys = op
            g = dag.gates[gi]
            expected_phys = tuple(l2p[q] for q in g.qubits)
            if expected_phys != tuple(phys):
                raise RoutingLegalityError(
                    f"Gate {gi} ({g.name}) scheduled on physical qubits {tuple(phys)}, "
                    f"expected {expected_phys}."
                )
            if g.is2q and not hw.has_edge(*phys):
                raise RoutingLegalityError(
                    f"Gate {gi} ({g.name}) executed across non-adjacent physical "
                    f"qubits {tuple(phys)}."
                )
            if (dag.pred_mask[gi] & ~done) != 0:
                raise RoutingLegalityError(
                    f"Gate {gi} ({g.name}) scheduled before its DAG dependency "
                    "constraints were satisfied."
                )
            if (done >> gi) & 1:
                raise RoutingLegalityError(f"Gate {gi} scheduled multiple times.")
            done |= 1 << gi

    if done != (1 << dag.n_gates) - 1:
        missing = [gi for gi in range(dag.n_gates) if not ((done >> gi) & 1)]
        raise RoutingLegalityError(
            f"Incomplete schedule: {len(missing)} of {dag.n_gates} circuit gates were "
            f"never executed (first missing: gate {missing[0]})."
        )


def check_physical_circuit(
    qc: QuantumCircuit,
    hw: "Hardware",
    *,
    label: str = "circuit",
) -> None:
    """Validate that a materialized physical circuit respects the coupling map.

    This is the legality check for routers that emit a finished QuantumCircuit
    instead of a CANDOR op schedule -- anything routed through Qiskit's
    `transpile`. `check_routing` cannot be used on those results: their ops
    carry no DAG gate index, so there is nothing to look up (KNOWN_ISSUES K-7).

    Every two-qubit operation must act on a pair the hardware actually couples.
    SWAPs included: a SWAP is itself a two-qubit gate and needs a real coupler.

    Args:
        qc: Routed circuit defined on physical qubit indices.
        hw: Target Hardware, whose `has_edge` defines legality.
        label: Name used in the error message, typically the method name.

    Raises:
        RoutingLegalityError: if any two-qubit operation spans a non-coupled
            pair, or if the circuit is wider than the device.
    """
    if qc.num_qubits > hw.n:
        raise RoutingLegalityError(
            f"{label}: routed circuit has {qc.num_qubits} qubits but the device "
            f"has only {hw.n}."
        )

    for position, inst in enumerate(qc.data):
        name = inst.operation.name
        if name in _NON_UNITARY_OPS:
            continue
        qubits = [qc.find_bit(q).index for q in inst.qubits]
        if len(qubits) != 2:
            continue
        u, v = qubits
        if not hw.has_edge(u, v):
            raise RoutingLegalityError(
                f"{label}: two-qubit operation '{name}' at position {position} spans "
                f"physical qubits {(u, v)}, which the device does not couple."
            )


def _full_layout_permutation(transpiled: QuantumCircuit) -> Dict[int, int]:
    """Physical-qubit permutation induced by routing, across the whole device.

    Returns ``{start_physical: end_physical}`` covering every device qubit,
    ancillas included, or an empty dict when the circuit carries no layout -- in
    which case nothing was permuted.

    Read from `TranspileLayout` with ``filter_ancillas=False`` on purpose. The
    filtered form covers only the logical qubits, and a routing pass is free to
    swap two idle qubits (LookaheadSwap does), so the filtered map is not a
    bijection and cannot describe the permutation.
    """
    layout = getattr(transpiled, "layout", None)
    if layout is None:
        return {}
    try:
        initial = layout.initial_index_layout(filter_ancillas=False)
        final = layout.final_index_layout(filter_ancillas=False)
    except Exception:
        return {}
    if not initial or not final or len(initial) != len(final):
        return {}
    return {int(initial[v]): int(final[v]) for v in range(len(initial))}


def _permutation_circuit(width: int, destination: List[int]) -> QuantumCircuit:
    """Build a SWAP circuit realizing ``destination[a] = b``: content at a ends at b.

    Written with explicit SWAP gates rather than a PermutationGate so the
    convention is unambiguous and directly testable.
    """
    qc = QuantumCircuit(width)
    position = list(range(width))  # position[c] = where content c currently sits
    occupant = list(range(width))  # occupant[p] = which content sits at p
    for content in range(width):
        target = destination[content]
        current = position[content]
        if current == target:
            continue
        qc.swap(current, target)
        displaced = occupant[target]
        occupant[current], occupant[target] = displaced, content
        position[content], position[displaced] = target, current
    return qc


def _comparable_circuits(
    original: QuantumCircuit,
    transpiled: QuantumCircuit,
    l2p_init: Tuple[int, ...],
    l2p_final: Tuple[int, ...],
    max_qubits: int,
) -> Union[UnitaryCheckStatus, Tuple[QuantumCircuit, QuantumCircuit, List[int]]]:
    """Routed circuit, and original followed by the routing permutation, on the same qubits.

    Both are restricted to the physical qubits the routed circuit uses, which are returned
    too. Returns a skipped status instead when the two cannot be compared.
    """
    n_log = original.num_qubits
    if len(l2p_init) < n_log or len(l2p_final) < n_log:
        return UnitaryCheckStatus(
            checked=False,
            equivalent=None,
            reason=(
                f"skipped: layout incomplete (init has {len(l2p_init)}, final has "
                f"{len(l2p_final)} entries for {n_log} logical qubits)"
            ),
        )

    full_permutation = _full_layout_permutation(transpiled)

    support = set(l2p_init[:n_log]) | set(l2p_final[:n_log])
    for inst in transpiled.data:
        if inst.operation.name in _NON_UNITARY_OPS:
            continue
        for q in inst.qubits:
            support.add(transpiled.find_bit(q).index)

    # Close the support under the permutation: if a supported qubit's content
    # lands outside the set, that partner belongs in the comparison too.
    if full_permutation:
        for _ in range(len(full_permutation)):
            grown = support | {full_permutation.get(p, p) for p in support}
            if grown == support:
                break
            support = grown

    used = sorted(support)
    if len(used) > max_qubits:
        return UnitaryCheckStatus(
            checked=False,
            equivalent=None,
            reason=(
                f"skipped: routed circuit touches {len(used)} physical qubits, above "
                f"the {max_qubits}-qubit ceiling for the 2^n operator comparison"
            ),
        )

    compact = {phys: i for i, phys in enumerate(used)}
    width = len(used)

    routed = QuantumCircuit(width)
    for inst in transpiled.data:
        if inst.operation.name in _NON_UNITARY_OPS:
            continue
        routed.append(
            inst.operation,
            [compact[transpiled.find_bit(q).index] for q in inst.qubits],
        )

    expected = QuantumCircuit(width)
    for inst in original.data:
        if inst.operation.name in _NON_UNITARY_OPS:
            continue
        expected.append(
            inst.operation,
            [compact[l2p_init[original.find_bit(q).index]] for q in inst.qubits],
        )

    destination = list(range(width))
    if full_permutation:
        for phys in used:
            destination[compact[phys]] = compact[full_permutation.get(phys, phys)]
    else:
        for logical in range(n_log):
            destination[compact[l2p_init[logical]]] = compact[l2p_final[logical]]

    if sorted(destination) != list(range(width)):
        return UnitaryCheckStatus(
            checked=False,
            equivalent=None,
            reason=(
                "skipped: the routing permutation could not be reconstructed as a "
                f"bijection over the {width} supported qubits; refusing to report a "
                "pass or a failure from an unreliable comparison"
            ),
        )

    expected = expected.compose(_permutation_circuit(width, destination))
    return routed, expected, used


def check_unitary_transpiled(
    original: QuantumCircuit,
    transpiled: QuantumCircuit,
    l2p_init: Tuple[int, ...],
    l2p_final: Tuple[int, ...],
    max_qubits: int = DEFAULT_MAX_UNITARY_QUBITS,
) -> UnitaryCheckStatus:
    """Check that a Qiskit-transpiled circuit preserves the original unitary.

    The counterpart of `check_unitary` for the Qiskit path. At v0.1-baseline no
    Qiskit result was verified at all, so a results table placed a verified A*
    row beside an unverified SABRE row (KNOWN_ISSUES K-7, K-18).

    Two obstacles make this harder than the A* case; both are handled here.

    1. The transpiled circuit is defined on the whole device -- 68 qubits for
       the reference heavy-hex -- so its full operator is 2^68 and cannot be
       built. The comparison is therefore restricted to the physical qubits the
       routed circuit actually touches, closed under the routing permutation.
       With a fixed `initial_layout` at `optimization_level=0` that support
       equals the logical qubit count, so this check runs at the same ceiling as
       the A* path rather than being skipped more often on one side.

    2. Routing permutes where each qubit's content lives, so the routed circuit
       equals the original followed by that permutation: ``U_routed == P . U_orig``.
       P is rebuilt from the full-width layout and appended to the original
       before comparing.

    Args:
        original: The logical circuit before transpilation.
        transpiled: The routed circuit on physical qubits.
        l2p_init: Physical qubit holding each logical qubit before routing.
        l2p_final: Physical qubit holding each logical qubit after routing.
        max_qubits: Ceiling on support size for the 2^n comparison. Above it the
            check is reported as skipped, never as passing.

    Returns:
        UnitaryCheckStatus, with the same semantics as `check_unitary`.
    """
    compared = _comparable_circuits(original, transpiled, l2p_init, l2p_final, max_qubits)
    if isinstance(compared, UnitaryCheckStatus):
        return compared
    routed, expected, used = compared
    width = len(used)

    equivalent = bool(Operator(routed).equiv(Operator(expected)))
    return UnitaryCheckStatus(
        checked=True,
        equivalent=equivalent,
        reason=(
            f"compared {width}-qubit operators over physical qubits {used} with the "
            "routing permutation applied: "
            f"{'equivalent up to global phase' if equivalent else 'NOT equivalent'}"
        ),
    )


def check_states_transpiled(
    original: QuantumCircuit,
    transpiled: QuantumCircuit,
    l2p_init: Tuple[int, ...],
    l2p_final: Tuple[int, ...],
    max_qubits: int = 20,
    seeds: Tuple[int, ...] = (0, 1),
) -> UnitaryCheckStatus:
    """`check_unitary_transpiled` on random states, for circuits above its size ceiling.

    Runs both circuits on the same random states instead of comparing full operators. Two
    different unitaries agree on a random state with probability zero, so a pass is strong
    evidence rather than a proof; a failure is conclusive.
    """
    compared = _comparable_circuits(original, transpiled, l2p_init, l2p_final, max_qubits)
    if isinstance(compared, UnitaryCheckStatus):
        return compared
    routed, expected, used = compared
    overlaps = []
    for seed in seeds:
        state = random_statevector(2 ** len(used), seed=seed)
        overlaps.append(abs(state.evolve(routed).inner(state.evolve(expected))))
    equivalent = all(abs(x - 1.0) < 1e-8 for x in overlaps)
    return UnitaryCheckStatus(
        checked=True,
        equivalent=equivalent,
        reason=(f"compared {len(used)}-qubit circuits on {len(seeds)} random states: "
                f"{'same output up to global phase' if equivalent else 'NOT equivalent'}"),
    )


def circuit_operator(circuit: QuantumCircuit) -> Operator:
    """The circuit's operator, with barriers and measurements left out."""
    unitary = QuantumCircuit(circuit.num_qubits)
    for inst in circuit.data:
        if inst.operation.name not in _NON_UNITARY_OPS:
            unitary.append(inst.operation, [circuit.find_bit(q).index for q in inst.qubits])
    return Operator(unitary)


def check_unitary_tracked(
    original: QuantumCircuit,
    transpiled: QuantumCircuit,
    l2p_init: Tuple[int, ...],
    l2p_final: Tuple[int, ...],
    max_qubits: int = DEFAULT_MAX_UNITARY_QUBITS,
    expected: Optional[Operator] = None,
) -> UnitaryCheckStatus:
    """`check_unitary_transpiled` for routes that spread over many device qubits.

    A SWAP only moves contents, so every SWAP is followed instead of simulated. What is left
    is a circuit on the logical qubits, and its full operator is compared with the original's.
    The size that matters is the number of logical qubits, not of device qubits touched.
    A gate on a device qubit that holds no logical qubit fails the check. `expected` is the
    original's operator (`circuit_operator`), for callers that check many routes of one circuit.
    """
    n = original.num_qubits
    if n > max_qubits:
        return UnitaryCheckStatus(False, None, f"skipped: {n} logical qubits, above the {max_qubits}-qubit ceiling")
    if len(l2p_init) < n or len(l2p_final) < n:
        return UnitaryCheckStatus(False, None, "skipped: layout incomplete")
    failed = lambda why: UnitaryCheckStatus(True, False, f"followed the SWAPs: {why}")
    held = {p: q for q, p in enumerate(l2p_init[:n])}         # device qubit -> logical qubit it holds
    if len(held) < n or len(set(l2p_final[:n])) < n:
        return failed("two logical qubits share a device qubit")
    reduced = QuantumCircuit(n)
    for inst in transpiled.data:
        if inst.operation.name in _NON_UNITARY_OPS:
            continue
        where = [transpiled.find_bit(q).index for q in inst.qubits]
        if inst.operation.name == "swap":
            u, v = where
            moved = {b: held[a] for a, b in ((u, v), (v, u)) if a in held}
            held = {p: q for p, q in held.items() if p not in (u, v)} | moved
        elif all(p in held for p in where):
            reduced.append(inst.operation, [held[p] for p in where])
        else:
            return failed(f"{inst.operation.name} acts on a device qubit that holds no logical qubit")
    if any(p not in held for p in l2p_final[:n]):
        return failed("a final position holds no logical qubit")
    # A SWAP gate of the program itself was followed too, which leaves a permutation here.
    destination = [0] * n
    for q, p in enumerate(l2p_final[:n]):
        destination[held[p]] = q
    reduced = reduced.compose(_permutation_circuit(n, destination))
    equivalent = bool(Operator(reduced).equiv(circuit_operator(original) if expected is None else expected))
    return UnitaryCheckStatus(True, equivalent, f"followed the SWAPs and compared {n}-qubit operators: "
                              f"{'equivalent up to global phase' if equivalent else 'NOT equivalent'}")


def check_unitary(
    circ: QuantumCircuit,
    problem: RoutingProblem,
    ops: List[Tuple[Any, ...]],
    max_qubits: int = DEFAULT_MAX_UNITARY_QUBITS,
) -> UnitaryCheckStatus:
    """Check that the scheduled gate reordering preserves the circuit's unitary.

    Reconstructs the logical gate execution sequence and compares full operators.

    Args:
        circ: Original logical input circuit.
        problem: Active RoutingProblem containing the DAG.
        ops: Routed operation schedule.
        max_qubits: Qubit ceiling for the 2^n matrix comparison. Above this the
            check is *skipped* and reported as such; it is never reported as
            passing.

    Returns:
        UnitaryCheckStatus. Use `.verified` (or truthiness) to ask whether the
        schedule was actually proved equivalent, and `.skipped` to detect a
        circuit that was too large to check.
    """
    if circ.num_qubits > max_qubits:
        return UnitaryCheckStatus(
            checked=False,
            equivalent=None,
            reason=(
                f"skipped: circuit has {circ.num_qubits} qubits, above the "
                f"{max_qubits}-qubit ceiling for the 2^n operator comparison"
            ),
        )

    dag = problem.dag
    reconstructed = QuantumCircuit(circ.num_qubits)

    for op in ops:
        if op[0] == "gate":
            g = dag.gates[op[1]]
            reconstructed.append(g.op, list(g.qubits))

    equivalent = bool(Operator(circ).equiv(Operator(reconstructed)))
    return UnitaryCheckStatus(
        checked=True,
        equivalent=equivalent,
        reason=(
            f"compared {circ.num_qubits}-qubit operators: "
            f"{'equivalent up to global phase' if equivalent else 'NOT equivalent'}"
        ),
    )
