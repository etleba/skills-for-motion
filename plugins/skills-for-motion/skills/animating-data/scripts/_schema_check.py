"""Private stdlib-only JSON Schema check for this skill's assets/*.schema.json.

The same file sits in every motion skill's scripts/ folder, so each skill stays self-contained.
It implements a fixed subset of JSON Schema 2020-12. Any other keyword, type name or $ref form
raises SchemaKeywordError when a schema is loaded (fail closed), so a check never passes silently.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

__all__ = ["SchemaKeywordError", "validate", "require_valid"]

ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"
SCHEMA_SUFFIX = ".schema.json"
IGNORED_KEYWORDS = {"$schema", "$id", "$comment", "title", "description", "examples", "default"}
VALIDATION_KEYWORDS = {
    "$ref", "type", "enum", "const",
    "properties", "required", "additionalProperties", "minProperties", "maxProperties", "dependentRequired",
    "items", "prefixItems", "minItems", "maxItems", "uniqueItems",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
    "minLength", "maxLength", "pattern",
    "oneOf", "anyOf", "allOf", "not", "if", "then", "else",
}
SUPPORTED_TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class SchemaKeywordError(ValueError):
    """A schema uses a keyword or form this validator does not implement."""


def _is_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return not isinstance(value, float) or math.isfinite(value)


def _json_equal(left: Any, right: Any) -> bool:
    """JSON equality: a boolean never equals a number, and 1 equals 1.0."""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if _is_number(left) and _is_number(right):
        return left == right
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_json_equal(a, b) for a, b in zip(left, right))
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_json_equal(left[k], right[k]) for k in left)
    return type(left) is type(right) and left == right


def _all_unique(values: list[Any]) -> bool:
    return not any(
        _json_equal(values[i], values[j]) for i in range(len(values)) for j in range(i + 1, len(values))
    )


def _type_matches(value: Any, name: str) -> bool:
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "null":
        return value is None
    if name == "integer":
        return _is_number(value) and (isinstance(value, int) or value.is_integer())
    return _is_number(value)


def _kind(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, float) and not math.isfinite(value):
        return "non-finite number"
    for typ, label in ((dict, "object"), (list, "array"), (str, "string"), (bool, "boolean"), ((int, float), "number")):
        if isinstance(value, typ):
            return label
    return type(value).__name__


def _child(path: str, name: str) -> str:
    return f"{path}.{name}" if _IDENTIFIER.fullmatch(name) else f"{path}[{json.dumps(name)}]"


@lru_cache(maxsize=None)
def _pattern(source: str) -> "re.Pattern[str]":
    """Compile a schema pattern. In JSON Schema (ECMA-262) an unescaped '$' matches only at the very end,
    while Python's also matches before a final newline, so each one is rewritten to refuse that case."""
    out: list[str] = []
    i, in_class = 0, False
    while i < len(source):
        ch = source[i]
        if ch == "\\":
            out.append(source[i:i + 2])
            i += 2
            continue
        if in_class:
            in_class = ch != "]"
        elif ch == "[":
            in_class = True
        elif ch == "$":
            out.append("(?!\n)$")
            i += 1
            continue
        out.append(ch)
        i += 1
    return re.compile("".join(out))


def _non_negative_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _scan(node: Any, where: str) -> None:
    """Reject anything outside the supported subset before any instance is checked."""
    if isinstance(node, bool):
        return
    if not isinstance(node, dict):
        raise SchemaKeywordError(f"{where}: schema must be an object or a boolean")
    for key in node:
        if key.startswith(("x-", "x_")):
            continue  # vendor extension keys are notes, never validation
        if key not in VALIDATION_KEYWORDS | IGNORED_KEYWORDS | {"$defs"}:
            raise SchemaKeywordError(f"{where}: unsupported JSON Schema keyword '{key}'")
    if "$ref" in node and not (isinstance(node["$ref"], str) and node["$ref"].startswith("#/")):
        raise SchemaKeywordError(f"{where}: unsupported $ref {node['$ref']!r}; only local '#/...' pointers")
    if "type" in node:
        names = node["type"] if isinstance(node["type"], list) else [node["type"]]
        for name in names:
            if not isinstance(name, str) or name not in SUPPORTED_TYPES:
                raise SchemaKeywordError(f"{where}: unsupported type {name!r}")
    for key in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"):
        if key in node and not _is_number(node[key]):
            raise SchemaKeywordError(f"{where}: '{key}' must be a number")
    for key in ("minLength", "maxLength", "minProperties", "maxProperties", "minItems", "maxItems"):
        if key in node and not _non_negative_int(node[key]):
            raise SchemaKeywordError(f"{where}: '{key}' must be a non-negative integer")
    if "required" in node and not (
        isinstance(node["required"], list) and all(isinstance(n, str) for n in node["required"])
    ):
        raise SchemaKeywordError(f"{where}: 'required' must be a list of property names")
    if "dependentRequired" in node and not (
        isinstance(node["dependentRequired"], dict)
        and all(isinstance(v, list) and all(isinstance(n, str) for n in v) for v in node["dependentRequired"].values())
    ):
        raise SchemaKeywordError(f"{where}: 'dependentRequired' must map names to lists of names")
    if "pattern" in node:
        if not isinstance(node["pattern"], str):
            raise SchemaKeywordError(f"{where}: 'pattern' must be a string")
        try:
            _pattern(node["pattern"])
        except re.error as exc:
            raise SchemaKeywordError(f"{where}: 'pattern' does not compile: {exc}") from exc
    if "enum" in node and not (isinstance(node["enum"], list) and node["enum"]):
        raise SchemaKeywordError(f"{where}: 'enum' must be a non-empty list")
    if "uniqueItems" in node and not isinstance(node["uniqueItems"], bool):
        raise SchemaKeywordError(f"{where}: 'uniqueItems' must be a boolean")
    for key in ("properties", "$defs"):
        if key in node:
            if not isinstance(node[key], dict):
                raise SchemaKeywordError(f"{where}: '{key}' must be an object")
            for name, sub in node[key].items():
                _scan(sub, f"{where}.{key}.{name}")
    for key in ("items", "additionalProperties", "not", "if", "then", "else"):
        if key in node:
            _scan(node[key], f"{where}.{key}")
    for key in ("oneOf", "allOf", "anyOf", "prefixItems"):
        if key in node:
            if not isinstance(node[key], list) or not node[key]:
                raise SchemaKeywordError(f"{where}: '{key}' must be a non-empty list")
            for i, sub in enumerate(node[key]):
                _scan(sub, f"{where}.{key}[{i}]")


def _resolve(root: dict[str, Any], ref: str) -> Any:
    node: Any = root
    for token in ref[2:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or token not in node:
            raise SchemaKeywordError(f"$ref {ref!r} does not resolve inside its schema")
        node = node[token]
    return node


@lru_cache(maxsize=None)
def _load(schema_name: str) -> dict[str, Any]:
    if Path(schema_name).name != schema_name or not schema_name.endswith(SCHEMA_SUFFIX):
        raise ValueError(f"schema must be a bare '*{SCHEMA_SUFFIX}' file name, got {schema_name!r}")
    try:
        root = json.loads((ASSETS_DIR / schema_name).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"schema not found in assets/: {schema_name}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"schema {schema_name} is not valid JSON: {exc}") from exc
    if not isinstance(root, dict):
        raise SchemaKeywordError(f"{schema_name}: root must be an object")
    _scan(root, "$")
    return root


class _Checker:
    def __init__(self, root: dict[str, Any]) -> None:
        self.root = root

    def check(self, value: Any, schema: Any, path: str, errors: list[str]) -> None:
        if schema is True:
            return
        if schema is False:
            errors.append(f"{path}: no value is allowed here")
            return
        if "$ref" in schema:
            self.check(value, _resolve(self.root, schema["$ref"]), path, errors)
        if "type" in schema:
            names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
            if not any(_type_matches(value, name) for name in names):
                errors.append(f"{path}: expected {' or '.join(names)}, got {_kind(value)}")
                return
        if "enum" in schema and not any(_json_equal(value, option) for option in schema["enum"]):
            errors.append(f"{path}: must be one of {json.dumps(schema['enum'])}, got {json.dumps(value)}")
        if "const" in schema and not _json_equal(value, schema["const"]):
            errors.append(f"{path}: must equal {json.dumps(schema['const'])}, got {json.dumps(value)}")
        if "anyOf" in schema:
            self._any_of(value, schema["anyOf"], path, errors)
        for sub in schema.get("allOf", []):
            self.check(value, sub, path, errors)
        if "not" in schema:
            probe: list[str] = []
            self.check(value, schema["not"], path, probe)
            if not probe:
                errors.append(f"{path}: must not match {json.dumps(schema['not'], sort_keys=True)}")
        if "oneOf" in schema:
            self._one_of(value, schema["oneOf"], path, errors)
        if "if" in schema:
            probe = []
            self.check(value, schema["if"], path, probe)
            branch = "then" if not probe else "else"
            if branch in schema:
                self.check(value, schema[branch], path, errors)
        if isinstance(value, dict):
            self._object(value, schema, path, errors)
        elif isinstance(value, list):
            self._array(value, schema, path, errors)
        elif _is_number(value):
            self._number(value, schema, path, errors)
        elif isinstance(value, str):
            self._string(value, schema, path, errors)

    def _object(self, value: dict[str, Any], schema: dict[str, Any], path: str, errors: list[str]) -> None:
        props = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                errors.append(f"{_child(path, name)}: required property missing")
        for trigger, needed in schema.get("dependentRequired", {}).items():
            if trigger in value:
                for name in needed:
                    if name not in value:
                        errors.append(f"{_child(path, name)}: required when {trigger!r} is present")
        if "minProperties" in schema and len(value) < schema["minProperties"]:
            errors.append(f"{path}: needs at least {schema['minProperties']} key(s), got {len(value)}")
        if "maxProperties" in schema and len(value) > schema["maxProperties"]:
            errors.append(f"{path}: allows at most {schema['maxProperties']} key(s), got {len(value)}")
        for name, sub in props.items():
            if name in value:
                self.check(value[name], sub, _child(path, name), errors)
        extra = schema.get("additionalProperties", True)
        for name in value:
            if name in props:
                continue
            if extra is False:
                errors.append(f"{_child(path, name)}: additional property not allowed")
            elif extra is not True:
                self.check(value[name], extra, _child(path, name), errors)

    def _array(self, value: list[Any], schema: dict[str, Any], path: str, errors: list[str]) -> None:
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: needs at least {schema['minItems']} item(s), got {len(value)}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: allows at most {schema['maxItems']} item(s), got {len(value)}")
        if schema.get("uniqueItems") and not _all_unique(value):
            errors.append(f"{path}: items must be unique")
        prefix = schema.get("prefixItems", [])
        for i, sub in enumerate(prefix[: len(value)]):
            self.check(value[i], sub, f"{path}[{i}]", errors)
        if "items" in schema:
            for i in range(len(prefix), len(value)):
                self.check(value[i], schema["items"], f"{path}[{i}]", errors)

    def _string(self, value: str, schema: dict[str, Any], path: str, errors: list[str]) -> None:
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: needs at least {schema['minLength']} character(s), got {len(value)}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: allows at most {schema['maxLength']} character(s), got {len(value)}")
        if "pattern" in schema and not _pattern(schema["pattern"]).search(value):
            errors.append(f"{path}: does not match pattern {schema['pattern']!r}")

    def _number(self, value: float, schema: dict[str, Any], path: str, errors: list[str]) -> None:
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: must be >= {schema['minimum']}, got {value}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: must be <= {schema['maximum']}, got {value}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(f"{path}: must be > {schema['exclusiveMinimum']}, got {value}")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            errors.append(f"{path}: must be < {schema['exclusiveMaximum']}, got {value}")

    def _any_of(self, value: Any, branches: list[Any], path: str, errors: list[str]) -> None:
        failures: list[str] = []
        for branch in branches:
            probe: list[str] = []
            self.check(value, branch, path, probe)
            if not probe:
                return
            failures.append(probe[0])
        errors.append(f"{path}: matches no anyOf branch ({'; '.join(failures)})")

    def _one_of(self, value: Any, branches: list[Any], path: str, errors: list[str]) -> None:
        failures: list[str] = []
        matched = 0
        for branch in branches:
            probe: list[str] = []
            self.check(value, branch, path, probe)
            if probe:
                failures.append(probe[0])
            else:
                matched += 1
        if matched == 0:
            errors.append(f"{path}: matches no oneOf branch ({'; '.join(failures)})")
        elif matched > 1:
            errors.append(f"{path}: matches {matched} oneOf branches, expected exactly one")


def validate(instance: Any, schema_name: str) -> list[str]:
    """Return human-readable errors with JSON paths; an empty list means the instance is valid."""
    root = _load(schema_name)
    errors: list[str] = []
    _Checker(root).check(instance, root, "$", errors)
    return errors


def require_valid(instance: Any, schema_name: str) -> None:
    """Raise ValueError listing every error when the instance does not match the named schema."""
    errors = validate(instance, schema_name)
    if errors:
        raise ValueError(f"input does not match {schema_name}:\n  " + "\n  ".join(errors))
