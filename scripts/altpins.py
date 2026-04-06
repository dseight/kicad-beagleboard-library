#!/usr/bin/env python3

import argparse
import json
import re
import sys

from typing import Any, Dict, List, Union, NamedTuple


class AlternatePin(NamedTuple):
    name: str
    electrical_type: str


# Mapping for a single symbol (Pin Name -> List of Alternates)
SymbolPinMap = Dict[str, List[AlternatePin]]

# Global mapping for the whole file (Symbol Name -> SymbolPinMap)
PinMapping = Dict[str, SymbolPinMap]

# An S-expression node can be a string, int, float, Symbol, or a list of these nodes.
Node = Union[str, int, float, "Symbol", List[Any]]


class Symbol(str):
    """Represents an unquoted Lisp-like symbol in an S-expression."""

    ...


def _parse_sym(val: str) -> Union[int, float, str, Symbol]:
    c = val[0]
    # Numbers must start with a digit or '-'.
    # This pre-check saves some time on bigger files.
    if not (c.isdigit() or c == "-"):
        return Symbol(val)

    try:
        if "." in val:
            return float(val)
        return int(val)
    except ValueError:
        return Symbol(val)


def loads(sexp_string: str) -> Node:
    term_regex = r'(?mx)\s*(?:(?P<brackl>\()|(?P<brackr>\))|(?P<str>"(?:\\.|[^"\\])*")|(?P<sym>[^()"\s]+))'
    stack: List[List[Any]] = []  # actually List[List[Node]]
    out: List[Any] = []  # actually List[Node]

    for match in re.finditer(term_regex, sexp_string):
        kind = match.lastgroup

        if kind == "brackl":
            stack.append(out)
            out = []
        elif kind == "brackr":
            tmpout = out
            out = stack.pop()
            out.append(tmpout)
        elif kind == "str":
            # json.loads is used for decoding C-style escapes
            out.append(json.loads(match.group(kind)))
        elif kind == "sym":
            out.append(_parse_sym(match.group(kind)))

    if len(out) == 1:
        return out[0]

    return out


def dumps(obj: Node, indent: int = 0) -> str:
    """Serializes the AST back to a properly tab-indented KiCad string."""
    if not isinstance(obj, list):
        if isinstance(obj, Symbol):
            return obj
        if isinstance(obj, str):
            # Use json.dumps for proper escaping of newlines, tabs, quotes, etc.
            return json.dumps(obj, ensure_ascii=False)
        return str(obj)

    if not obj:
        return "()"

    has_sublists = False
    for x in obj:
        if isinstance(x, list):
            has_sublists = True
            break

    # If it's a flat list (like the new 'alternate' tags), keep it all on one line
    if not has_sublists:
        return "(" + " ".join(dumps(x) for x in obj) + ")"

    # "pts" arrays put all coordinates on a single indented line
    if len(obj) > 0 and obj[0] == Symbol("pts"):
        lines: List[str] = []
        lines.append("(" + dumps(obj[0]))

        # Group all the (xy ...) coordinates onto a single string separated by spaces
        if len(obj) > 1:
            points_str = " ".join(dumps(x) for x in obj[1:])
            lines.append("\t" * (indent + 1) + points_str)

        lines.append("\t" * indent + ")")
        return "\n".join(lines)

    # Standard multi-line formatting for everything else
    list_start_idx = len(obj)
    for i, item in enumerate(obj):
        if isinstance(item, list):
            list_start_idx = i
            break

    first_line_items = obj[:list_start_idx]
    rest_items = obj[list_start_idx:]

    # Construct the opening line
    first_line_str = "(" + " ".join(dumps(x) for x in first_line_items)
    lines = [first_line_str]

    # Append nested lists on indented new lines
    for item in rest_items:
        lines.append("\t" * (indent + 1) + dumps(item, indent + 1))

    lines.append("\t" * indent + ")")

    return "\n".join(lines)


def _inject_pins_for_symbol(node: Any, symbol_pinmap: SymbolPinMap) -> None:
    """Recursively finds (pin ...) definitions within a specific symbol's subtree."""
    if not isinstance(node, list):
        return

    # Check if this node is a (pin ...) definition
    if len(node) > 0 and node[0] == Symbol("pin"):
        pin_name = None
        # Search the pin's children to find (name "P1.02" ...)
        for child in node:
            if (
                isinstance(child, list)
                and len(child) > 1
                and child[0] == Symbol("name")
            ):
                pin_name = child[1]
                break

        # If the pin is in our table, add the alternates
        if pin_name and pin_name in symbol_pinmap:
            # Remove existing alternate nodes
            node[:] = [
                item
                for item in node
                if not (
                    isinstance(item, list)
                    and len(item) > 0
                    and item[0] == Symbol("alternate")
                )
            ]

            for alt_name, pin_type in symbol_pinmap[pin_name]:
                alt_node = [
                    Symbol("alternate"),
                    alt_name,
                    Symbol(pin_type),
                    Symbol("line"),
                ]
                node.append(alt_node)

    for item in node:
        _inject_pins_for_symbol(item, symbol_pinmap)


def apply_pinmap(node: Any, pinmap: PinMapping) -> None:
    """Searches for top-level symbols defined in the pinmap and applies it."""
    if not isinstance(node, list):
        return

    # Check if this node is a (symbol "Name" ...) definition
    if len(node) > 1 and node[0] == Symbol("symbol") and isinstance(node[1], str):
        sym_name = node[1]

        # If the symbol matches a key in JSON, process its entire subtree
        if sym_name in pinmap:
            _inject_pins_for_symbol(node, pinmap[sym_name])
            return

    for item in node:
        apply_pinmap(item, pinmap)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Inject alternate pins into a KiCad symbol S-expression file."
    )
    parser.add_argument(
        "input",
        type=argparse.FileType("r", encoding="utf-8"),
        help="Path to the input KiCad file",
    )
    parser.add_argument(
        "pinmap",
        type=argparse.FileType("r", encoding="utf-8"),
        help="Path to the JSON file containing the pin mapping",
    )
    parser.add_argument(
        "-o",
        "--out",
        type=argparse.FileType("w", encoding="utf-8"),
        default=sys.stdout,
        help="Path to the output file (defaults to stdout)",
    )

    args = parser.parse_args()

    raw_mapping = json.load(args.pinmap)

    pinmap: PinMapping = {}

    for sym_key, sym_data in raw_mapping.items():
        pinmap[sym_key] = {}
        # Do a bit of validation (e.g., each mapping should have 2 fields)
        for pin_key, pin_data in sym_data.items():
            pinmap[sym_key][pin_key] = [AlternatePin(*item) for item in pin_data]

    source = args.input.read()

    ast = loads(source)
    apply_pinmap(ast, pinmap)
    result = dumps(ast)

    args.out.write(result + "\n")
