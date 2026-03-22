from __future__ import annotations

from typing import Any

from windows_bridge.uia import find_in_tree, flatten_tree


CLICKABLE_ROLES = {"button", "hyperlink", "menuitem", "splitbutton", "tabitem", "checkbox", "radiobutton"}
EDITABLE_ROLES = {"edit", "document", "combobox"}


def _center_in_bounds(inner: dict[str, int], outer: dict[str, int]) -> bool:
    return (
        outer["left"] <= inner["center_x"] <= outer["right"]
        and outer["top"] <= inner["center_y"] <= outer["bottom"]
    )


def _text_matches(value: str | None, text: str, match: str) -> bool:
    candidate = str(value or "").strip()
    if not candidate:
        return False
    if match == "exact":
        return candidate.casefold() == text.casefold()
    return text.casefold() in candidate.casefold()


def _uia_role(control_type: str | None) -> str:
    return str(control_type or "").strip().lower().replace(" ", "") or "unknown"


def elements_from_tree(tree: dict[str, Any] | None) -> list[dict[str, Any]]:
    if tree is None:
        return []
    elements: list[dict[str, Any]] = []
    for node in flatten_tree(tree):
        role = _uia_role(node.get("control_type"))
        name = str(node.get("name") or "").strip()
        value = str(node.get("value") or "").strip() or None
        elements.append(
            {
                "id": f"uia:{node['element_id']}",
                "source": "uia",
                "role": role,
                "name": name,
                "value": value,
                "bounds": node.get("bounds"),
                "confidence": 1.0 if node.get("visible", True) else 0.5,
                "clickable": role in CLICKABLE_ROLES,
                "editable": role in EDITABLE_ROLES,
                "enabled": bool(node.get("enabled", True)),
                "visible": bool(node.get("visible", True)),
                "parent_id": node["element_id"].rsplit("/", 1)[0] if "/" in node["element_id"] else None,
                "region_id": None,
                "coordinate_space": "screen",
                "target": {
                    "element_id": node.get("element_id"),
                    "automation_id": node.get("automation_id"),
                    "name": name or None,
                    "class_name": node.get("class_name"),
                    "control_type": node.get("control_type"),
                },
            }
        )
    return elements


def elements_from_ocr(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for item in items or []:
        output.append(
            {
                "id": item["id"],
                "source": "ocr",
                "role": "text",
                "name": item["text"],
                "value": None,
                "bounds": item["bounds"],
                "confidence": float(item.get("confidence", 0.0) or 0.0),
                "clickable": False,
                "editable": False,
                "enabled": True,
                "visible": True,
                "parent_id": item.get("block_id"),
                "region_id": None,
                "coordinate_space": "observation",
                "target": None,
            }
        )
    return output


def merged_elements(capture: dict[str, Any]) -> list[dict[str, Any]]:
    browser_elements = list((capture.get("browser") or {}).get("elements") or [])
    tree_elements = elements_from_tree(capture.get("tree"))
    ocr_elements = elements_from_ocr(capture.get("ocr"))
    return browser_elements + tree_elements + ocr_elements


def assign_regions(elements: list[dict[str, Any]], regions: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not regions:
        return elements
    assigned: list[dict[str, Any]] = []
    for element in elements:
        updated = dict(element)
        for region in regions:
            if _center_in_bounds(element["bounds"], region["bounds"]):
                updated["region_id"] = region["id"]
                break
        assigned.append(updated)
    return assigned


def build_clickable_candidates(elements: list[dict[str, Any]], ocr_items: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for element in elements:
        if not element.get("bounds"):
            continue
        if element["clickable"] and element["visible"] and element["enabled"]:
            label = str(element.get("name") or element.get("value") or "").strip()
            candidate = {
                "id": f"candidate:{element['id']}",
                "label": label or None,
                "bounds": element["bounds"],
                "confidence": float(element.get("confidence", 1.0) or 1.0),
                "source": element["source"],
                "role": element["role"],
                "target_id": element["id"],
                "coordinate_space": element.get("coordinate_space", "observation"),
            }
            candidates.append(candidate)
            seen.add(candidate["id"])
    for item in ocr_items or []:
        if float(item.get("confidence", 0.0) or 0.0) < 0.6:
            continue
        candidate_id = f"candidate:{item['id']}"
        if candidate_id in seen:
            continue
        candidates.append(
            {
                "id": candidate_id,
                "label": item["text"],
                "bounds": item["bounds"],
                "confidence": float(item.get("confidence", 0.0) or 0.0),
                "source": "ocr",
                "role": "text",
                "target_id": item["id"],
                "coordinate_space": "observation",
            }
        )
    candidates.sort(key=lambda item: (-float(item.get("confidence", 0.0) or 0.0), item["bounds"]["top"], item["bounds"]["left"]))
    return candidates


def _region_bounds(capture: dict[str, Any], region: str | None) -> dict[str, int] | None:
    if not region:
        return None
    for item in capture.get("regions") or []:
        if item["id"] == region or item["kind"] == region:
            return item["bounds"]
    return None


def _filtered(items: list[dict[str, Any]], region_bounds: dict[str, int] | None) -> list[dict[str, Any]]:
    if region_bounds is None:
        return items
    return [item for item in items if item.get("bounds") and _center_in_bounds(item["bounds"], region_bounds)]


def resolve_text_target(
    capture: dict[str, Any],
    *,
    text: str,
    match: str = "contains",
    nth: int = 1,
    region: str | None = None,
) -> dict[str, Any]:
    nth = max(1, int(nth or 1))
    region_bounds = _region_bounds(capture, region)
    browser_elements = _filtered(list((capture.get("browser") or {}).get("elements") or []), region_bounds)
    tree_elements = _filtered(elements_from_tree(capture.get("tree")), region_bounds)
    ocr_items = _filtered(list(capture.get("ocr") or []), region_bounds)
    candidates = _filtered(list(capture.get("clickable_candidates") or []), region_bounds)

    for source_name, items in (
        ("browser", browser_elements),
        ("uia", tree_elements),
        ("ocr", ocr_items),
        ("candidate", candidates),
    ):
        matches = []
        for item in items:
            value = item.get("label") if source_name == "candidate" else item.get("text", item.get("name") or item.get("value"))
            if _text_matches(value, text, match):
                matches.append(item)
        if len(matches) >= nth:
            return {"source": source_name, "item": matches[nth - 1], "all_matches": matches}
    raise RuntimeError(f"No text target matched '{text}'.")


def resolve_click_target(capture: dict[str, Any], *, text: str, match: str = "contains", nth: int = 1, region: str | None = None) -> dict[str, Any]:
    match_info = resolve_text_target(capture, text=text, match=match, nth=nth, region=region)
    item = match_info["item"]
    if match_info["source"] in {"browser", "uia"}:
        target = item
    elif match_info["source"] == "candidate":
        target = item
    else:
        for candidate in capture.get("clickable_candidates") or []:
            if candidate.get("target_id") == item.get("id") or _center_in_bounds(item["bounds"], candidate["bounds"]):
                return {"source": "candidate", "item": candidate, "all_matches": match_info["all_matches"]}
        target = item
    return {"source": match_info["source"], "item": target, "all_matches": match_info["all_matches"]}


def resolve_label_target(capture: dict[str, Any], *, text: str, match: str = "contains", nth: int = 1, region: str | None = None) -> dict[str, Any]:
    label = resolve_text_target(capture, text=text, match=match, nth=nth, region=region)["item"]
    region_bounds = _region_bounds(capture, region)
    elements = _filtered(merged_elements(capture), region_bounds)
    editable = [item for item in elements if item.get("editable") and item.get("bounds")]
    if not editable:
        return {"source": "label", "item": label}
    label_center = label["bounds"]["center_y"]
    nearest = min(
        editable,
        key=lambda item: (
            abs(item["bounds"]["center_y"] - label_center),
            abs(item["bounds"]["left"] - label["bounds"]["right"]),
        ),
    )
    return {"source": nearest["source"], "item": nearest, "label": label}


def resolve_region_click(capture: dict[str, Any], *, text: str, match: str = "contains", nth: int = 1) -> dict[str, Any]:
    text_item = resolve_text_target(capture, text=text, match=match, nth=nth)["item"]
    regions = capture.get("regions") or []
    if not regions:
        raise RuntimeError("No regions are available in the current observation.")
    nearest = min(
        regions,
        key=lambda region: (
            abs(region["bounds"]["center_x"] - text_item["bounds"]["center_x"])
            + abs(region["bounds"]["center_y"] - text_item["bounds"]["center_y"])
        ),
    )
    return {"region": nearest, "text": text_item}


def find_tree_node(capture: dict[str, Any], selector: dict[str, Any]) -> dict[str, Any] | None:
    tree = capture.get("tree")
    if tree is None:
        return None
    return find_in_tree(
        tree,
        element_id=selector.get("element_id"),
        automation_id=selector.get("automation_id"),
        name=selector.get("name"),
        class_name=selector.get("class_name"),
        control_type=selector.get("control_type"),
    )


def localize_bounds(bounds: dict[str, int], observation_bounds: dict[str, int]) -> dict[str, int]:
    left = int(bounds["left"]) - int(observation_bounds["left"])
    top = int(bounds["top"]) - int(observation_bounds["top"])
    right = int(bounds["right"]) - int(observation_bounds["left"])
    bottom = int(bounds["bottom"]) - int(observation_bounds["top"])
    return {
        "left": left,
        "top": top,
        "right": right,
        "bottom": bottom,
        "width": int(bounds["width"]),
        "height": int(bounds["height"]),
        "center_x": left + int(bounds["width"]) // 2,
        "center_y": top + int(bounds["height"]) // 2,
    }


def localize_elements(elements: list[dict[str, Any]], observation_bounds: dict[str, int]) -> list[dict[str, Any]]:
    localized: list[dict[str, Any]] = []
    for element in elements:
        updated = dict(element)
        updated["bounds"] = localize_bounds(element["bounds"], observation_bounds)
        updated["coordinate_space"] = "observation"
        localized.append(updated)
    return localized
