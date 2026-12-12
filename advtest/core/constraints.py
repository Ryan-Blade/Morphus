"""Problem loading, numeric constraint validation, and input serialization."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from numbers import Real
from pathlib import Path
from typing import Any

from .types import Constraint, Problem


_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::([^{}]+))?\}")
_LANGUAGE_ALIASES = {
    "py": "python",
    "python3": "python",
    "python": "python",
    "c++": "cpp",
    "cpp": "cpp",
    "cxx": "cpp",
    "cc": "cpp",
}


def _number(value: Any, label: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{label} must be a finite number")
    result = value.item() if hasattr(value, "item") else value
    if not math.isfinite(float(result)):
        raise ValueError(f"{label} must be a finite number")
    return result


def parse_problem(path_or_dict: str | Path | Mapping[str, Any]) -> Problem:
    """Load a problem from JSON or a mapping and validate its schema."""
    if isinstance(path_or_dict, Mapping):
        raw = dict(path_or_dict)
        base_dir = Path(raw.pop("base_dir", Path.cwd())).resolve()
    else:
        path = Path(path_or_dict).expanduser().resolve()
        raw = json.loads(path.read_text(encoding="utf-8"))
        base_dir = path.parent
    if not isinstance(raw, dict):
        raise ValueError("problem JSON root must be an object")
    title = raw.get("title")
    statement = raw.get("statement")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("problem title must be a non-empty string")
    if not isinstance(statement, str) or not statement.strip():
        raise ValueError("problem statement must be a non-empty string")
    raw_constraints = raw.get("constraints")
    if not isinstance(raw_constraints, dict) or not raw_constraints:
        raise ValueError("problem must define at least one numeric constraint")

    constraints: dict[str, Constraint] = {}
    for name, spec in raw_constraints.items():
        if not isinstance(name, str) or not name or not isinstance(spec, dict):
            raise ValueError("each constraint must be a named object")
        if "min" not in spec or "max" not in spec:
            raise ValueError(f"constraint {name!r} must define min and max")
        minimum = _number(spec["min"], f"{name}.min")
        maximum = _number(spec["max"], f"{name}.max")
        if minimum > maximum:
            raise ValueError(f"constraint {name!r} has min greater than max")
        kind = str(spec.get("kind", "int")).lower()
        if kind not in {"int", "float"}:
            raise ValueError(f"constraint {name!r} kind must be 'int' or 'float'")
        if kind == "int" and (int(minimum) != minimum or int(maximum) != maximum):
            raise ValueError(f"integer constraint {name!r} must have integer bounds")
        count = spec.get("count")
        if isinstance(count, bool) or not isinstance(count, (int, str, type(None))):
            raise ValueError(f"constraint {name!r} count must be a non-negative integer or variable name")
        if isinstance(count, int) and count < 0:
            raise ValueError(f"constraint {name!r} count cannot be negative")
        decimals = spec.get("decimals")
        if decimals is not None and (isinstance(decimals, bool) or not isinstance(decimals, int) or decimals < 0):
            raise ValueError(f"constraint {name!r} decimals must be a non-negative integer")
        constraints[name] = Constraint(name, minimum, maximum, count, kind, decimals)

    for constraint in constraints.values():
        if isinstance(constraint.count, str):
            dependency = constraints.get(constraint.count)
            if dependency is None or dependency.repeated:
                raise ValueError(
                    f"constraint {constraint.name!r} count refers to unknown or repeated variable {constraint.count!r}"
                )
            if dependency.kind != "int":
                raise ValueError(f"count variable {constraint.count!r} must be an integer scalar")

    input_format = raw.get("input_format")
    if isinstance(input_format, str):
        input_format = input_format.splitlines()
    if input_format is not None:
        if not isinstance(input_format, list) or not all(isinstance(line, str) for line in input_format):
            raise ValueError("input_format must be a string or a list of strings")

    limit = raw.get("time_limit_ms", 5000)
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("time_limit_ms must be a positive integer")
    overrides = raw.get("misconception_overrides", {})
    if not isinstance(overrides, dict) or any(not isinstance(value, dict) for value in overrides.values()):
        raise ValueError("misconception_overrides must map ids to value objects")
    for misconception_id, override in overrides.items():
        unknown = set(override) - set(constraints)
        if unknown:
            raise ValueError(
                f"misconception override {misconception_id!r} has unknown variable(s): "
                + ", ".join(sorted(unknown))
            )
    candidates = raw.get("candidates", [])
    if not isinstance(candidates, list):
        raise ValueError("candidates must be a list")

    return Problem(
        title=title.strip(),
        statement=statement.strip(),
        constraints=constraints,
        topic=raw.get("topic") if isinstance(raw.get("topic"), str) else None,
        input_format=input_format,
        time_limit_ms=limit,
        misconception_overrides=overrides,
        intended=raw.get("intended"),
        candidates=candidates,
        base_dir=base_dir,
    )


def resolve_count(problem: Problem, values: Mapping[str, Any]) -> dict[str, int]:
    """Resolve each variable's expected number of values from scalar counts."""
    counts: dict[str, int] = {}
    for name, constraint in problem.constraints.items():
        if constraint.count is None:
            counts[name] = 1
        elif isinstance(constraint.count, int):
            counts[name] = constraint.count
        else:
            raw_count = values.get(constraint.count)
            if isinstance(raw_count, bool) or not isinstance(raw_count, int):
                raise ValueError(f"count variable {constraint.count!r} must be an integer")
            if raw_count < 0:
                raise ValueError(f"count variable {constraint.count!r} cannot be negative")
            counts[name] = raw_count
    return counts


def _valid_scalar(value: Any, constraint: Constraint) -> bool:
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    number = float(value)
    if not math.isfinite(number) or number < constraint.minimum or number > constraint.maximum:
        return False
    if constraint.kind == "int" and int(value) != value:
        return False
    return True


def validate_values(problem: Problem, values: Mapping[str, Any]) -> list[str]:
    """Return readable violations; an empty list means the input is compliant."""
    errors: list[str] = []
    if not isinstance(values, Mapping):
        return ["values must be an object"]
    for unexpected in sorted(set(values) - set(problem.constraints)):
        errors.append(f"unexpected variable {unexpected!r}")
    try:
        counts = resolve_count(problem, values)
    except ValueError as exc:
        errors.append(str(exc))
        counts = {}

    for name, constraint in problem.constraints.items():
        if name not in values:
            errors.append(f"missing variable {name!r}")
            continue
        value = values[name]
        if constraint.repeated:
            if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
                errors.append(f"variable {name!r} must be a sequence")
                continue
            expected = counts.get(name)
            if expected is not None and len(value) != expected:
                errors.append(f"variable {name!r} has {len(value)} values; expected {expected}")
            for index, item in enumerate(value):
                if not _valid_scalar(item, constraint):
                    errors.append(
                        f"variable {name!r}[{index}] must be a {constraint.kind} in "
                        f"[{constraint.minimum}, {constraint.maximum}]"
                    )
        elif not _valid_scalar(value, constraint):
            errors.append(
                f"variable {name!r} must be a {constraint.kind} in "
                f"[{constraint.minimum}, {constraint.maximum}]"
            )
    return errors


def _separator(specifier: str | None) -> str:
    if specifier is None or specifier == "space":
        return " "
    if specifier == "newline":
        return "\n"
    return specifier


def render_input(problem: Problem, values: Mapping[str, Any]) -> str:
    """Render structured values using the problem's input template."""
    errors = validate_values(problem, values)
    if errors:
        raise ValueError("cannot render invalid values: " + "; ".join(errors))

    def render_variable(name: str, separator: str | None) -> str:
        if name not in values:
            raise ValueError(f"input format references unknown variable {name!r}")
        value = values[name]
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            return _separator(separator).join(_format_value(item, problem.constraints[name]) for item in value)
        return _format_value(value, problem.constraints[name])

    if problem.input_format is None:
        lines: list[str] = []
        for name, constraint in problem.constraints.items():
            lines.append(render_variable(name, "space" if constraint.repeated else None))
        return "\n".join(lines)

    lines = []
    for template in problem.input_format:
        lines.append(
            _PLACEHOLDER.sub(lambda match: render_variable(match.group(1), match.group(2)), template)
        )
    return "\n".join(lines)


def _format_value(value: Any, constraint: Constraint) -> str:
    if constraint.kind == "float" and constraint.decimals is not None:
        return f"{float(value):.{constraint.decimals}f}"
    return str(value)


def detect_language(solution_ref: str | Mapping[str, Any] | None) -> str:
    """Infer a source language from an inline reference or common file suffix."""
    if isinstance(solution_ref, Mapping):
        language = str(solution_ref.get("language", "")).lower()
        if language in _LANGUAGE_ALIASES:
            return _LANGUAGE_ALIASES[language]
        raise ValueError(f"unsupported solution language {language!r}")
    if isinstance(solution_ref, str):
        suffix = Path(solution_ref).suffix.lower()
        if suffix == ".py":
            return "python"
        if suffix in {".cpp", ".cc", ".cxx", ".c++"}:
            return "cpp"
    raise ValueError("cannot infer solution language; use a .py/.cpp path or inline language")


def read_solution_code(solution_ref: str | Mapping[str, Any] | None, base_dir: str | Path) -> str:
    """Read source code from an inline object or a path relative to the problem."""
    if isinstance(solution_ref, Mapping):
        code = solution_ref.get("code")
        if not isinstance(code, str):
            raise ValueError("inline solution must contain a code string")
        detect_language(solution_ref)
        return code
    if not isinstance(solution_ref, str) or not solution_ref.strip():
        raise ValueError("solution reference must be a non-empty path or inline object")
    path = Path(solution_ref).expanduser()
    if not path.is_absolute():
        path = Path(base_dir) / path
    return path.resolve().read_text(encoding="utf-8")
