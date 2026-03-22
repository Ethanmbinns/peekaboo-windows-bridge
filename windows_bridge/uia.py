from __future__ import annotations

from collections import deque
from typing import Any

from pywinauto import Desktop

from windows_bridge.utils import safe_call


def _bounds_dict(left: int, top: int, width: int, height: int) -> dict[str, int]:
    return {
        "left": int(left),
        "top": int(top),
        "right": int(left + width),
        "bottom": int(top + height),
        "width": int(width),
        "height": int(height),
        "center_x": int(left + (width / 2)),
        "center_y": int(top + (height / 2)),
    }


def _rect_to_dict(rect: Any) -> dict[str, int]:
    left, top, right, bottom = int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
    return _bounds_dict(left, top, right - left, bottom - top)


def _wrapper_bounds(wrapper: Any) -> dict[str, int]:
    return safe_call(lambda: _rect_to_dict(wrapper.rectangle()), _bounds_dict(0, 0, 0, 0))


def _wrapper_name(wrapper: Any) -> str:
    return safe_call(lambda: wrapper.element_info.name or "", "")


def _wrapper_control_type(wrapper: Any) -> str:
    return safe_call(lambda: wrapper.element_info.control_type or "", "")


def _wrapper_class_name(wrapper: Any) -> str:
    return safe_call(lambda: wrapper.element_info.class_name or "", "")


def _wrapper_automation_id(wrapper: Any) -> str:
    return safe_call(lambda: wrapper.element_info.automation_id or "", "")


def _wrapper_value(wrapper: Any) -> str:
    return safe_call(lambda: str(wrapper.get_value() or ""), "")


def _wrapper_handle(wrapper: Any) -> int | None:
    handle = safe_call(lambda: int(wrapper.handle), 0)
    return handle or None


def _node_from_wrapper(wrapper: Any, element_id: str, depth: int, max_depth: int) -> dict[str, Any]:
    node = {
        "element_id": element_id,
        "name": _wrapper_name(wrapper),
        "control_type": _wrapper_control_type(wrapper),
        "automation_id": _wrapper_automation_id(wrapper),
        "class_name": _wrapper_class_name(wrapper),
        "value": _wrapper_value(wrapper),
        "handle": _wrapper_handle(wrapper),
        "enabled": bool(safe_call(lambda: wrapper.is_enabled(), True)),
        "visible": bool(safe_call(lambda: wrapper.is_visible(), True)),
        "focused": bool(safe_call(lambda: wrapper.has_focus(), False)),
        "bounds": _wrapper_bounds(wrapper),
        "children": [],
    }
    if depth >= max_depth:
        return node

    children = safe_call(lambda: wrapper.children(), [])
    for index, child in enumerate(children):
        child_id = f"{element_id}/{index}"
        node["children"].append(_node_from_wrapper(child, child_id, depth + 1, max_depth))
    return node


def wrapper_from_hwnd(hwnd: int) -> Any:
    return Desktop(backend="uia").window(handle=int(hwnd)).wrapper_object()


def snapshot_from_hwnd(hwnd: int, max_depth: int) -> dict[str, Any]:
    root = wrapper_from_hwnd(hwnd)
    return _node_from_wrapper(root, "0", 0, max_depth)


def flatten_tree(tree: dict[str, Any]) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    queue: deque[dict[str, Any]] = deque([tree])
    while queue:
        node = queue.popleft()
        nodes.append(node)
        queue.extend(node.get("children", []))
    return nodes


def find_in_tree(
    tree: dict[str, Any],
    *,
    element_id: str | None = None,
    automation_id: str | None = None,
    name: str | None = None,
    class_name: str | None = None,
    control_type: str | None = None,
) -> dict[str, Any] | None:
    name_lower = name.lower() if name else None
    class_name_lower = class_name.lower() if class_name else None
    control_type_lower = control_type.lower() if control_type else None

    for node in flatten_tree(tree):
        if element_id and node["element_id"] != element_id:
            continue
        if automation_id and node["automation_id"] != automation_id:
            continue
        if name_lower and name_lower not in node["name"].lower():
            continue
        if class_name_lower and class_name_lower not in node["class_name"].lower():
            continue
        if control_type_lower and control_type_lower != node["control_type"].lower():
            continue
        return node
    return None
