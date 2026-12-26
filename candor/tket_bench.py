"""t|ket> routing baseline (pytket), under the same protocol as the SABRE columns.

The configurations are fixed in docs/SABRE_COMPARISON_PLAN.md section 10. pytket is an
optional dependency: it is imported only when one of these methods is called, and it is
not in requirements.txt.

Every gate is handed to pytket with its position in the circuit as a tag, and the routed
circuit is rebuilt from the original gate objects. Anything untagged was added by t|ket>.
"""

from __future__ import annotations

import time
from math import pi
from typing import Any, Dict, List, Optional, Tuple

from qiskit import QuantumCircuit, QuantumRegister
from qiskit.circuit.library import CXGate, SwapGate
from qiskit.transpiler.layout import Layout, TranspileLayout

from .circuit import prepare_circuit
from .hardware import Hardware
from .problem import RouteResult
from .qiskit_bench import PROGRAM_SWAP, _metrics_from_transpiled

# LexiRoute's own default, stated so that a change of default cannot pass unnoticed.
LOOKAHEAD = 10

# GraphPlacement's documented constructor defaults, except the timeout. The default is
# 1,000 ms of wall clock, which makes the placement depend on machine load; 60,000 ms is
# never reached here, so the match limit is what stops the search.
PLACEMENT_MATCHES = 1000
PLACEMENT_TIMEOUT_MS = 60_000
PLACEMENT_PATTERN_GATES = 100
PLACEMENT_PATTERN_DEPTH = 100

# Qiskit gate name -> (pytket OpType name). Angles are in units of pi in pytket.
_FIXED = {"cx": "CX", "cz": "CZ", "swap": "SWAP", "h": "H", "x": "X", "sx": "SX",
          "s": "S", "sdg": "Sdg", "t": "T", "tdg": "Tdg"}
_ANGLED = {"rz": "Rz", "rx": "Rx", "ry": "Ry", "p": "U1", "u": "U3", "cp": "CU1",
           "rzz": "ZZPhase"}


def _to_pytket(circ: QuantumCircuit, *, allow_bridges: bool):
    """Tagged pytket copy of `circ`.

    t|ket> replaces only CX gates by BRIDGEs. With `allow_bridges=False` each CX is
    presented as a CZ, which routes identically but is never bridged; the CX is restored
    from its tag afterwards.
    """
    from pytket import Circuit
    from pytket.circuit import Op, OpType

    out = Circuit(circ.num_qubits)
    for i, inst in enumerate(circ.data):
        name = inst.operation.name
        if name == "barrier":
            continue
        if name in _ANGLED:
            op = Op.create(getattr(OpType, _ANGLED[name]),
                           [float(p) / pi for p in inst.operation.params])
        elif name in _FIXED:
            shown = "CZ" if name == "cx" and not allow_bridges else _FIXED[name]
            op = Op.create(getattr(OpType, shown))
        else:
            raise ValueError(f"no pytket equivalent registered for gate '{name}'")
        out.add_gate(op, [circ.find_bit(q).index for q in inst.qubits], opgroup=str(i))
    return out


def _layout_object(n: int, width: int, start: List[int], moved: Dict[int, int],
                   routed: QuantumCircuit) -> TranspileLayout:
    """Qiskit layout record of the routing permutation, idle qubits included."""
    idle = [p for p in range(width) if p not in set(start)]
    program, ancilla = QuantumRegister(n, "q"), QuantumRegister(width - n, "ancilla")
    bits = list(program) + list(ancilla)
    layout = TranspileLayout(
        initial_layout=Layout(dict(zip(bits, list(start) + idle))),
        input_qubit_mapping={bit: i for i, bit in enumerate(bits)},
        final_layout=Layout({routed.qubits[p]: moved.get(p, p) for p in range(width)}),
    )
    layout._input_qubit_count = n
    layout._output_qubit_list = routed.qubits
    return layout


def tket_route(
    circ: QuantumCircuit,
    hw: Hardware,
    *,
    beta: float = 10.0,
    initial_layout: Optional[List[int]] = None,
    allow_bridges: bool = False,
    display_name: str = "TKET-swap",
    lookahead: int = LOOKAHEAD,
    noise_aware_placement: bool = False,
) -> Tuple[RouteResult, Dict[str, Any]]:
    """Route with t|ket>'s LexiRoute and no optimisation pass.

    Args:
        circ: Input circuit.
        hw: Target hardware. t|ket> sees its coupling graph only, never its error rates.
        beta: Noise multiplier for the reported SWAP cost. It does not affect routing.
        initial_layout: Physical qubit of each logical qubit. None lets t|ket>'s
            GraphPlacement choose.
        allow_bridges: Whether t|ket> may use BRIDGE gates as well as SWAPs. A BRIDGE is
            four CXs in place of one, so it adds three, as a SWAP does.
        display_name: Method name to report.
        lookahead: How deep LexiRoute looks ahead, its only effort setting. It has no
            number of trials and no seed.
        noise_aware_placement: Let t|ket>'s NoiseAwarePlacement choose the layout, with the
            coupler errors of `hw`, instead of GraphPlacement. Only without `initial_layout`.

    Returns:
        (RouteResult, info), as `qiskit_route` does. `info["bridges"]` counts BRIDGEs,
        which `RouteResult.swaps` does not include.
    """
    from pytket import Qubit, __version__
    from pytket.architecture import Architecture
    from pytket.mapping import LexiLabellingMethod, LexiRouteRoutingMethod
    from pytket.passes import CustomRoutingPass, PlacementPass
    from pytket.placement import GraphPlacement, NoiseAwarePlacement, Placement
    from pytket.predicates import CompilationUnit
    from pytket.unit_id import Node

    prepared = prepare_circuit(circ)
    n = prepared.num_qubits
    tagged = _to_pytket(prepared, allow_bridges=allow_bridges)
    arc = Architecture([(int(u), int(v)) for u, v in hw.edges])

    t0 = time.perf_counter()
    if initial_layout is None:
        units = [Qubit(q) for q in range(n)]
        unit = CompilationUnit(tagged)
        limits = (PLACEMENT_MATCHES, PLACEMENT_TIMEOUT_MS, PLACEMENT_PATTERN_GATES, PLACEMENT_PATTERN_DEPTH)
        if noise_aware_placement:
            errors = {(Node(int(a)), Node(int(b))): float(hw.err(u, v)) for u, v in hw.edges for a, b in ((u, v), (v, u))}
            placer = NoiseAwarePlacement(arc, {}, errors, {}, *limits)
        else:
            placer = GraphPlacement(arc, *limits)
        PlacementPass(placer).apply(unit)
    else:
        units = [Node(int(p)) for p in initial_layout]
        Placement.place_with_map(tagged, {Qubit(q): node for q, node in enumerate(units)})
        unit = CompilationUnit(tagged)
    CustomRoutingPass(arc, [LexiLabellingMethod(), LexiRouteRoutingMethod(lookahead)]).apply(unit)
    runtime = time.perf_counter() - t0

    # Rebuild the routed circuit on device qubits from the original gates.
    if any(a != b for a, b in unit.circuit.implicit_qubit_permutation().items()):
        raise RuntimeError("t|ket> left an implicit wire permutation, which is not supported here")
    routed = QuantumCircuit(hw.n)
    bridges = 0
    for command in unit.circuit.get_commands():
        where = [q.index[0] for q in command.qubits]
        kind = command.op.type.name
        if command.opgroup is not None:
            gate = prepared.data[int(command.opgroup)].operation
            routed.append(SwapGate(label=PROGRAM_SWAP) if gate.name == "swap" else gate, where)
        elif kind == "SWAP":
            routed.swap(*where)
        elif kind == "BRIDGE":
            a, middle, b = where
            for pair in ((a, middle), (middle, b), (a, middle), (middle, b)):
                routed.append(CXGate(), pair)
            bridges += 1
        else:
            raise RuntimeError(f"unexpected gate added by t|ket>: {kind}")

    start = [unit.initial_map[u].index[0] for u in units]
    end = [unit.final_map[u].index[0] for u in units]
    moved = {unit.initial_map[u].index[0]: unit.final_map[u].index[0] for u in unit.initial_map}
    routed._layout = _layout_object(n, hw.n, start, moved, routed)

    swaps, noise_cost, esp, ops = _metrics_from_transpiled(routed, hw, beta)
    res = RouteResult(
        method=display_name,
        success=True,
        ops=ops,
        l2p_init=tuple(start),
        l2p_final=tuple(end),
        swaps=swaps,
        swap_cost=noise_cost,
        esp=esp,
        runtime=runtime,
        note=(
            f"pytket {__version__} LexiRoute (lookahead={lookahead}, bridges="
            f"{bridges if allow_bridges else 'disabled'}, layout="
            f"{'matched to CANDOR' if initial_layout is not None else type(placer).__name__})"
        ),
    )
    return res, {
        "routed_qc": routed,
        "depth": routed.depth(),
        "hw": hw,
        "method": display_name,
        "bridges": bridges,
        "initial_layout": None if initial_layout is None else tuple(initial_layout),
        "prepared": prepared,
    }
