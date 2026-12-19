from typing import Any

_REMOVED_META_KEYS = frozenset({"$defs", "definitions", "$schema", "additionalProperties", "title", "examples"})


def _resolve_ref(ref: str, defs: dict[str, Any]) -> dict[str, Any] | None:
    """解析 JSON Schema 本地 $ref（支持 #/$defs/X 与 #/definitions/X）。"""
    for prefix in ("#/$defs/", "#/definitions/"):
        if ref.startswith(prefix):
            name = ref[len(prefix) :]
            target = defs.get(name)
            return target if isinstance(target, dict) else None
    return None


def _flatten_nullable_union(variants: list[Any], defs: dict[str, Any], seen_refs: frozenset[str]) -> dict[str, Any]:
    """扁平化 Pydantic 生成的可空联合类型（如 anyOf: [{type: 'string'}, {type: 'null'}]）。"""
    non_null_variants: list[dict[str, Any]] = []
    for item in variants:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "null":
            continue
        non_null_variants.append(_clean_node(item, defs, seen_refs))

    if len(non_null_variants) == 1:
        return non_null_variants[0]
    if not non_null_variants:
        return {"type": "string"}
    # 多非空联合分支回退取第一个并保留合理兜底说明（避免 Gemini Schema 拒收 anyOf）
    return non_null_variants[0]


def _clean_node(node: Any, defs: dict[str, Any], seen_refs: frozenset[str]) -> Any:
    """递归清洗并扁平化单个 JSON Schema 节点。"""
    if isinstance(node, list):
        return [_clean_node(item, defs, seen_refs) for item in node]
    if not isinstance(node, dict):
        return node

    ref = node.get("$ref")
    if isinstance(ref, str):
        if ref in seen_refs:
            return {"type": "object"}
        target = _resolve_ref(ref, defs)
        if target is not None:
            merged = dict(target)
            for key, value in node.items():
                if key != "$ref":
                    merged[key] = value
            return _clean_node(merged, defs, seen_refs | {ref})

    union_key = "anyOf" if "anyOf" in node else ("oneOf" if "oneOf" in node else None)
    if union_key is not None and isinstance(node[union_key], list):
        flattened = _flatten_nullable_union(node[union_key], defs, seen_refs)
        for meta_key in ("description", "default", "enum"):
            if meta_key in node and meta_key not in flattened:
                flattened[meta_key] = node[meta_key]
        return flattened

    cleaned: dict[str, Any] = {}
    for key, value in node.items():
        if key in _REMOVED_META_KEYS:
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned[key] = {prop_k: _clean_node(prop_v, defs, seen_refs) for prop_k, prop_v in value.items()}
        elif key == "items":
            cleaned[key] = _clean_node(value, defs, seen_refs)
        elif key == "required" and isinstance(value, list):
            if value:
                cleaned[key] = [str(item) for item in value]
        else:
            cleaned[key] = _clean_node(value, defs, seen_refs)

    if "properties" in cleaned and "type" not in cleaned:
        cleaned["type"] = "object"
    return cleaned


def normalize_tool_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """
    清洗并扁平化 OpenAPI / Pydantic 3.1 JSON Schema，
    使其兼容 Google AI Studio (Gemini OpenAI-Compatible) 与本地 Ollama/vLLM Tool Calling。
    """
    defs: dict[str, Any] = {}
    for defs_key in ("$defs", "definitions"):
        raw_defs = schema.get(defs_key)
        if isinstance(raw_defs, dict):
            defs.update(raw_defs)

    cleaned = _clean_node(schema, defs, frozenset())
    if not isinstance(cleaned, dict):
        return {"type": "object", "properties": {}}

    cleaned.setdefault("type", "object")
    cleaned.setdefault("properties", {})
    if cleaned["type"] == "object" and "required" in cleaned and not cleaned["required"]:
        cleaned.pop("required", None)
    return cleaned


def build_openai_tool_definition(
    name: str,
    description: str,
    parameters_schema: dict[str, Any],
) -> dict[str, Any]:
    """构造标准 OpenAI Function Calling tools 条目。"""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description.strip(),
            "parameters": normalize_tool_schema(parameters_schema),
        },
    }
