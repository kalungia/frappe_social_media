# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import re
import unicodedata
from urllib.parse import urlsplit

import requests

MENTION_RE = re.compile(r"(?:^|[$|\W])(@([a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)")
URL_RE = re.compile(
	r"(?:^|[$|\W])(https?://(www\.)?[-a-zA-Z0-9@:%._+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b([-a-zA-Z0-9()@:%_+.~#?&/=-]*[-a-zA-Z0-9@%_+~#/=-])?)"
)
HASHTAG_RE = re.compile(r"(?:^|\s)(#[^\d\s]\S*)(?=\s|$)")


def _byte_offset(text: str, index: int) -> int:
	return len(text[:index].encode())


def shorten_url(url: str) -> str:
	try:
		parts = urlsplit(url)
		if parts.scheme not in ("http", "https"):
			return url
		path = parts.path + (f"?{parts.query}" if parts.query else "") + (f"#{parts.fragment}" if parts.fragment else "")
		if len(path) > 15:
			return f"{parts.netloc}{path[:13]}..."
		return f"{parts.netloc}{path}"
	except Exception:
		return url


def parse_mentions(text: str) -> list[dict]:
	spans = []
	for m in MENTION_RE.finditer(text):
		start = _byte_offset(text, m.start(1))
		spans.append({"start": start, "end": start + len(m.group(1).encode()), "handle": m.group(1)[1:]})
	return spans


def parse_urls(text: str) -> list[dict]:
	spans = []
	for m in URL_RE.finditer(text):
		start = _byte_offset(text, m.start(1))
		spans.append({"start": start, "end": start + len(m.group(1).encode()), "url": m.group(1)})
	return spans


def parse_hashtags(text: str) -> list[dict]:
	spans = []
	for m in HASHTAG_RE.finditer(text):
		tag = m.group(1).strip()
		while tag and unicodedata.category(tag[-1]).startswith("P"):
			tag = tag[:-1]
		if len(tag) > 66 or len(tag) < 2:
			continue
		start = _byte_offset(text, m.start(1))
		spans.append({"start": start, "end": start + len(tag.encode()), "tag": tag.lstrip("#")})
	return spans


def _resolve_handle(server: str, handle: str) -> str | None:
	try:
		response = requests.get(f"{server}/xrpc/com.atproto.identity.resolveHandle", params={"handle": handle}, timeout=5)
	except requests.RequestException:
		return None
	if not response.ok:
		return None
	try:
		return response.json().get("did")
	except ValueError:
		return None


def parse_facets_and_shorten_text(text: str, server: str) -> dict:
	facets = []
	data = text.encode()
	offset = 0

	for url in parse_urls(text):
		original = url["url"].encode()
		shortened = shorten_url(url["url"]).encode()
		start = url["start"] + offset
		data = data[:start] + shortened + data[start + len(original):]
		facets.append({
			"index": {"byteStart": start, "byteEnd": start + len(shortened)},
			"features": [{"$type": "app.bsky.richtext.facet#link", "uri": url["url"]}],
		})
		offset -= len(original) - len(shortened)

	shortened_text = data.decode()

	for mention in parse_mentions(shortened_text):
		did = _resolve_handle(server, mention["handle"])
		if not did:
			continue
		facets.append({
			"index": {"byteStart": mention["start"], "byteEnd": mention["end"]},
			"features": [{"$type": "app.bsky.richtext.facet#mention", "did": did}],
		})

	for hashtag in parse_hashtags(shortened_text):
		facets.append({
			"index": {"byteStart": hashtag["start"], "byteEnd": hashtag["end"]},
			"features": [{"$type": "app.bsky.richtext.facet#tag", "tag": hashtag["tag"]}],
		})

	return {"text": shortened_text, "facets": facets}
