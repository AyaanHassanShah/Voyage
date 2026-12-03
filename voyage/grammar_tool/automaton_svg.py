"""Draws an LR automaton as a standalone SVG picture, in plain Python (no Graphviz).

PDF phase: Phase 3 (LR item-set automata, for the report and the browser interface).
Concept: a layered drawing of a directed graph: states are placed in columns by their
breadth-first distance from I0 (the `column` of each node), then edges are drawn.

Layout: each column is as wide as its widest box; boxes in a column are stacked in state
order. Edges between the same two states are merged into one arrow with all symbols on
its label. A forward edge (to a later column) is a curve from the right side of one box
to the left side of the other; an edge back to an earlier column dips below both boxes;
an edge within a column bulges out to the right; a self-loop is an arc above the box.
Labels sit at the middle of their curve. Every size is a fixed constant, so the same
automaton always gives the same file.
"""

import html
from dataclasses import dataclass

from voyage.grammar_tool.automaton import Automaton

CHAR_WIDTH = 7.2      # width of one character of 12px monospace text
LINE_HEIGHT = 16
PADDING = 8
COLUMN_GAP = 110      # room for the edge labels between columns
ROW_GAP = 56          # room for a self-loop arc above each box
MARGIN = 24
TOP_SPACE = 48        # room for the self-loop of the first box in a column
ACCEPT_RADIUS = 26


@dataclass
class Box:
    key: str              # "I3", or "ACCEPT"
    lines: list[str]
    column: int
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    css: str = "lr-state"

    @property
    def center_x(self) -> float:
        return self.x + self.width / 2

    @property
    def center_y(self) -> float:
        return self.y + self.height / 2


def _make_boxes(automaton: Automaton) -> dict[str, Box]:
    boxes: dict[str, Box] = {}
    for node in automaton.nodes:
        css = "lr-state"
        if node.conflict:
            css = "lr-state lr-conflict"
        elif node.complete:
            css = "lr-state lr-complete"
        lines = [node.title] + node.items
        width = max(len(line) for line in lines) * CHAR_WIDTH + 2 * PADDING
        height = len(lines) * LINE_HEIGHT + 2 * PADDING
        boxes[f"I{node.number}"] = Box(f"I{node.number}", lines, node.column,
                                       width=width, height=height, css=css)
    if automaton.accept_state is not None:
        column = boxes[f"I{automaton.accept_state}"].column + 1
        size = 2 * ACCEPT_RADIUS
        boxes["ACCEPT"] = Box("ACCEPT", ["accept"], column, width=size, height=size,
                              css="lr-accept")
    return boxes


def _place(boxes: dict[str, Box]) -> tuple[float, float]:
    """Give every box its position; return the picture's width and height."""
    columns: dict[int, list[Box]] = {}
    for box in boxes.values():   # insertion order: states by number, then ACCEPT
        columns.setdefault(box.column, []).append(box)
    x = MARGIN
    bottom = 0.0
    for column in sorted(columns):
        stacked = columns[column]
        width = max(box.width for box in stacked)
        y = MARGIN + TOP_SPACE
        for box in stacked:
            box.x = x + (width - box.width) / 2
            box.y = y
            y += box.height + ROW_GAP
        bottom = max(bottom, y)
        x += width + COLUMN_GAP
    return x - COLUMN_GAP + MARGIN, bottom + MARGIN + 40


def _merged_edges(automaton: Automaton) -> list[tuple[str, str, str]]:
    """(source, target, label) with one entry per pair of states, in discovery order."""
    labels: dict[tuple[str, str], list[str]] = {}
    for source, symbol, target in automaton.edges:
        labels.setdefault((f"I{source}", f"I{target}"), []).append(symbol)
    if automaton.accept_state is not None:
        labels[(f"I{automaton.accept_state}", "ACCEPT")] = ["$"]
    return [(source, target, ", ".join(symbols))
            for (source, target), symbols in labels.items()]


def _curve(source: Box, target: Box) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    """The four Bezier control points of an edge and the point for its label."""
    if source is target:
        left, right, top = source.center_x - 14, source.center_x + 14, source.y
        points = [(left, top), (left - 26, top - 44), (right + 26, top - 44), (right, top)]
        return points, (source.center_x, top - 40)
    if target.column > source.column:
        start = (source.x + source.width, source.center_y)
        end = (target.x, target.center_y)
        middle = (end[0] - start[0]) / 2
        points = [start, (start[0] + middle, start[1]), (end[0] - middle, end[1]), end]
    elif target.column == source.column:
        start = (source.x + source.width, source.center_y)
        end = (target.x + target.width, target.center_y)
        bulge = max(start[0], end[0]) + 60
        points = [start, (bulge, start[1]), (bulge, end[1]), end]
    else:
        start = (source.center_x, source.y + source.height)
        end = (target.center_x, target.y + target.height)
        points = [start, (start[0], start[1] + 70), (end[0], end[1] + 70), end]
    # The point of a cubic Bezier curve at t = 1/2.
    label_x = (points[0][0] + 3 * points[1][0] + 3 * points[2][0] + points[3][0]) / 8
    label_y = (points[0][1] + 3 * points[1][1] + 3 * points[2][1] + points[3][1]) / 8
    return points, (label_x, label_y - 4)


def _number(value: float) -> str:
    return f"{value:.1f}"


def _edge_svg(source: Box, target: Box, label: str, marker: str) -> list[str]:
    points, (label_x, label_y) = _curve(source, target)
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = points
    path = (f"M {_number(x0)} {_number(y0)} C {_number(x1)} {_number(y1)} "
            f"{_number(x2)} {_number(y2)} {_number(x3)} {_number(y3)}")
    return [f'<path class="lr-edge" d="{path}" marker-end="url(#{marker})"/>',
            f'<text class="lr-label" x="{_number(label_x)}" y="{_number(label_y)}" '
            f'text-anchor="middle">{html.escape(label)}</text>']


def _box_svg(box: Box) -> list[str]:
    if box.key == "ACCEPT":
        return [f'<g class="{box.css}">',
                f'<circle cx="{_number(box.center_x)}" cy="{_number(box.center_y)}" '
                f'r="{ACCEPT_RADIUS}"/>',
                f'<text x="{_number(box.center_x)}" y="{_number(box.center_y + 4)}" '
                f'text-anchor="middle">accept</text>', "</g>"]
    parts = [f'<g class="{box.css}" data-state="{box.key}">',
             f'<rect x="{_number(box.x)}" y="{_number(box.y)}" width="{_number(box.width)}" '
             f'height="{_number(box.height)}" rx="4"/>']
    for index, line in enumerate(box.lines):
        y = box.y + PADDING + (index + 1) * LINE_HEIGHT - 4
        weight = ' font-weight="bold"' if index == 0 else ""
        parts.append(f'<text x="{_number(box.x + PADDING)}" y="{_number(y)}"{weight}>'
                     f"{html.escape(line)}</text>")
    parts.append("</g>")
    return parts


STYLE = """<style>
  .lr-state rect { fill: #ffffff; stroke: #555555; stroke-width: 1.2; }
  .lr-complete rect { fill: #e3f2fd; stroke: #1565c0; }
  .lr-conflict rect { fill: #ffcdd2; stroke: #c62828; stroke-width: 2.4; }
  .lr-accept circle { fill: #c8e6c9; stroke: #2e7d32; stroke-width: 2; }
  .lr-edge { fill: none; stroke: #444444; stroke-width: 1.2; }
  .lr-arrow { fill: #444444; }
  .lr-svg text { font-family: monospace; font-size: 12px; fill: #222222; }
  .lr-svg .lr-label { fill: #0d47a1; paint-order: stroke; stroke: #ffffff; stroke-width: 3px; }
</style>"""


def automaton_svg(automaton: Automaton) -> str:
    """The whole picture as SVG text."""
    boxes = _make_boxes(automaton)
    width, height = _place(boxes)
    method_key = "".join(ch for ch in automaton.method if ch.isalnum()).lower()
    grammar_key = "".join(ch for ch in automaton.grammar_name if ch.isalnum()).lower()
    marker = f"lr-arrow-{grammar_key}-{method_key}"
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" class="lr-svg" width="{_number(width)}" '
             f'height="{_number(height)}" viewBox="0 0 {_number(width)} {_number(height)}">',
             f"<title>{html.escape(automaton.grammar_name)} {html.escape(automaton.method)} "
             "automaton</title>", STYLE,
             "<defs>",
             f'<marker id="{marker}" viewBox="0 0 10 10" refX="10" refY="5" '
             'markerWidth="7" markerHeight="7" orient="auto">',
             '<path class="lr-arrow" d="M 0 0 L 10 5 L 0 10 z"/>', "</marker>", "</defs>",
             f'<rect width="{_number(width)}" height="{_number(height)}" fill="#ffffff"/>']
    for source, target, label in _merged_edges(automaton):
        lines += _edge_svg(boxes[source], boxes[target], label, marker)
    for box in boxes.values():
        lines += _box_svg(box)
    lines.append("</svg>")
    return "\n".join(lines) + "\n"
