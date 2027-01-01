# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import math
from urllib.parse import urlencode


def _url(path: str, query: dict, page: int) -> str:
	params = []
	for key, value in {**query, "page": page}.items():
		if isinstance(value, list):
			params.extend((f"{key}[]", v) for v in value)
		elif isinstance(value, dict):
			params.extend((f"{key}[{k}]", v) for k, v in value.items())
		elif value not in (None, ""):
			params.append((key, value))
	return f"{path}?{urlencode(params)}"


def _window(current: int, last: int, on_each_side: int = 1):
	window = on_each_side + 4
	if last < (on_each_side * 2) + 8:
		return [list(range(1, last + 1))]
	if current <= window:
		return [list(range(1, window + on_each_side + 1)), [last - 1, last]]
	if current > (last - window):
		return [[1, 2], list(range(last - (window + (on_each_side - 1)), last + 1))]
	return [[1, 2], list(range(current - on_each_side, current + on_each_side + 1)), [last - 1, last]]


def paginate(total: int, page: int, per_page: int, path: str, query: dict) -> tuple[dict, dict]:
	query = {k: v for k, v in query.items() if k != "page"}
	last = max(1, math.ceil(total / per_page))
	page = min(max(1, page), last)
	links = [{"url": _url(path, query, page - 1) if page > 1 else None, "label": "&laquo; Previous", "active": False}]
	for i, block in enumerate(_window(page, last)):
		if i:
			links.append({"url": None, "label": "...", "active": False})
		links.extend({"url": _url(path, query, p), "label": str(p), "active": p == page} for p in block)
	links.append({"url": _url(path, query, page + 1) if page < last else None, "label": "Next &raquo;", "active": False})
	start = (page - 1) * per_page
	meta = {
		"current_page": page,
		"from": start + 1 if total else None,
		"last_page": last,
		"links": links,
		"path": path,
		"per_page": per_page,
		"to": min(start + per_page, total) if total else None,
		"total": total,
	}
	nav = {
		"first": _url(path, query, 1),
		"last": _url(path, query, last),
		"prev": _url(path, query, page - 1) if page > 1 else None,
		"next": _url(path, query, page + 1) if page < last else None,
	}
	return meta, nav
