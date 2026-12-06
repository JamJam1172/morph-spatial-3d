"""Validate model-produced and edited MorphUI blueprints before compilation."""

import math


class BlueprintError(ValueError):
    """A blueprint field is missing, invalid or inconsistent."""


LINK_KINDS = ("support", "risk", "verified", "hypothesis")
SOURCE_KINDS = ("explicit", "inferred", "unverified")


def _number(value, path, minimum=None, maximum=None, *, integer=False):
    valid = type(value) is int or (type(value) is float and math.isfinite(value))
    if integer and type(value) is not int:
        valid = False
    if valid and (minimum is None or value >= minimum) and (maximum is None or value <= maximum):
        return
    raise BlueprintError(f"{path} 的数值无效，请检查类型和取值范围")


def _objects(value, path, *, strings=False):
    if not isinstance(value, list):
        raise BlueprintError(f"{path} 必须是数组")
    for i, item in enumerate(value):
        if not isinstance(item, (dict, str) if strings else dict):
            raise BlueprintError(f"{path}[{i}] 必须是{'对象或名称' if strings else '对象'}")
    return value


def _text_fields(item, path, fields):
    for name in fields:
        if name in item and not isinstance(item[name], str):
            raise BlueprintError(f"{path}.{name} 必须是字符串")


def _source(item, path):
    _text_fields(item, path, ("source_ref", "source_quote", "source_kind"))
    kind = item.get("source_kind", "")
    if kind and kind not in SOURCE_KINDS:
        raise BlueprintError(f"{path}.source_kind 应为 explicit、inferred 或 unverified")
    if kind == "explicit" and not (item.get("source_ref", "").strip() and item.get("source_quote", "").strip()):
        raise BlueprintError(f"{path} 标记为原文明示时需要同时提供 source_ref 和 source_quote")


def _strings(value, path):
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise BlueprintError(f"{path} 必须是字符串数组")


def validate_blueprint(bp):
    if not isinstance(bp, dict):
        raise BlueprintError("蓝图顶层必须是 JSON 对象")
    _text_fields(bp, "蓝图", ("title", "board_title", "app_title", "subtitle", "summary", "doc_type"))
    if bp.get("workspace_mode", "structure") not in ("structure", "schedule"):
        raise BlueprintError("workspace_mode 应为 structure 或 schedule")
    if "timeline_labels" in bp:
        _strings(bp["timeline_labels"], "timeline_labels")

    if "nodes" not in bp and "layers" not in bp and "systems" in bp:
        _objects(bp["systems"], "systems")
        return

    layers = _objects(bp.get("layers"), "layers", strings=True)
    nodes = _objects(bp.get("nodes"), "nodes")
    models = _objects(bp.get("models", []), "models", strings=True)
    links = _objects(bp.get("links", []), "links")
    if not 1 <= len(layers) <= 12:
        raise BlueprintError("layers 需要 1–12 个层级")
    if len(models) > 8:
        raise BlueprintError("models 最多支持 8 个并行模型")
    for i, model in enumerate(models):
        if isinstance(model, str):
            continue
        for key in ("yaw", "posX", "posZ"):
            if model.get(key) is not None:
                _number(model[key], f"models[{i}].{key}")
        if "timeline_labels" in model:
            _strings(model["timeline_labels"], f"models[{i}].timeline_labels")

    ids = set()
    for i, node in enumerate(nodes):
        path = f"nodes[{i}]"
        node_id = node.get("id", f"node_{i + 1}")
        if not isinstance(node_id, str) or not node_id.strip() or node_id in ids:
            raise BlueprintError(f"{path}.id 必须是唯一的非空字符串")
        ids.add(node_id)
        _text_fields(node, path, ("title", "summary", "status", "metric", "due"))
        _source(node, path)
        _number(node.get("layer", 0), f"{path}.layer", 0, len(layers) - 1, integer=True)
        _number(node.get("model", 0), f"{path}.model", 0, max(0, len(models) - 1), integer=True)
        _number(node.get("weight", 3), f"{path}.weight", 1, 5, integer=True)
        _number(node.get("order", i + 1), f"{path}.order", 1, 1000)
        for name in ("x", "z"):
            if node.get(name) is not None:
                _number(node[name], f"{path}.{name}")
        for name in ("points", "bullets", "details", "tags"):
            if name in node and not isinstance(node[name], str):
                _strings(node[name], f"{path}.{name}")

    pairs = set()
    for i, link in enumerate(links):
        path = f"links[{i}]"
        _text_fields(link, path, ("from", "source", "to", "target", "label"))
        _source(link, path)
        start = link.get("from") or link.get("source")
        end = link.get("to") or link.get("target")
        if start not in ids or end not in ids or start == end:
            raise BlueprintError(f"{path} 必须连接两个存在且不同的节点")
        pair = (start, end)
        if pair in pairs:
            raise BlueprintError(f"{path} 的起点和终点与前一条连线重复")
        pairs.add(pair)
        if link.get("kind", "support") not in LINK_KINDS:
            raise BlueprintError(f"{path}.kind 应为 support、risk、verified 或 hypothesis")
