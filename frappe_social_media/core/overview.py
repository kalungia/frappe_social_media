# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from datetime import UTC, date, datetime, timedelta
from statistics import median

import frappe
from frappe import _
from frappe.utils import cint, getdate

from frappe_social_media.core import post_query, util
from frappe_social_media.core.resources import account_image, load_posts

CACHE_KEY = "social_media_overview"
CACHE_SECONDS = 5 * 60
UPDATING_KEY = "social_media_overview_updating"
UPDATING_SECONDS = 30 * 60
UPDATED_EVENT = "social_media_overview_updated"
REFRESH_JOB = "frappe_social_media.core.overview.refresh_job"

CHART_DAYS = 30
HISTORY_DAYS = 2 * CHART_DAYS + 1

FB_POSTS_IMPRESSIONS, FB_MEDIA_VIEW = 3, 4

VIEWS = {"twitter": "impressions"}
LIKES = {"twitter": "likes", "mastodon": "favourites", "pixelfed": "favourites", "bluesky": "likes"}
ENGAGEMENT = {
	"twitter": ("likes", "retweets", "replies"),
	"mastodon": ("favourites", "reblogs", "replies"),
	"pixelfed": ("favourites", "reblogs", "replies"),
	"bluesky": ("likes", "reposts", "replies", "quotes"),
}
REACH_PROVIDERS = ("facebook_page", *VIEWS)

TOO_EARLY_HOURS = 48
MEDIAN_POSTS = 30
STRONG, WEAK = 1.5, 0.5
POSTS_LIMIT = 10
POSTS_SCAN = 200
SORTS = ("recent", "views", "likes")


def _today() -> date:
	return datetime.now(UTC).date()


def _provider_name(provider: str) -> str:
	from frappe_social_media.core.providers import get_provider_class

	provider_class = get_provider_class(provider)
	return provider_class.name() if provider_class else provider


def no_reach_reason(provider: str) -> str:
	name = _provider_name(provider)
	if provider in ("mastodon", "pixelfed", "bluesky"):
		return _("{0} doesn't share how many people saw a post.").format(name)
	return _("Views from {0} aren't imported yet.").format(name)


def overview() -> dict:
	data = frappe.cache.get_value(CACHE_KEY)
	if data is None:
		data = build()
		frappe.cache.set_value(CACHE_KEY, data, expires_in_sec=CACHE_SECONDS)
	return data


def clear_cache():
	frappe.cache.delete_value(CACHE_KEY)


def build(today: date | None = None, account_ids: list[int] | None = None) -> dict:
	today = today or _today()
	accounts = frappe.get_all(
		"Social Account", fields=["name", "account_name", "username", "provider", "media", "authorized"],
		filters={"name": ["in", account_ids]} if account_ids is not None else None,
		order_by="creation asc, name asc",
	)
	resources = {
		cint(a.name): {
			"id": cint(a.name), "name": a.account_name, "username": a.username, "provider": a.provider,
			"provider_name": _provider_name(a.provider), "image": account_image(a.media),
			"authorized": bool(a.authorized),
		}
		for a in accounts
	}
	return {
		"today": today.isoformat(),
		"day_progress": _day_progress(),
		"followers": followers(resources, today),
		"reach": reach(resources, today),
	}


def _day_progress() -> float:
	now = datetime.now(UTC)
	return round((now.hour * 3600 + now.minute * 60 + now.second) / 86400, 4)


class Series:

	def __init__(self, values: dict[date, int], before: int | None, start: date, first: date | None):
		self.first = first
		self.totals: dict[date, int | None] = {}
		current = before
		day = start
		end = max([start, *values]) if values else start
		while day <= end:
			current = values.get(day, current)
			self.totals[day] = current
			day += timedelta(days=1)

	def at(self, day: date) -> int | None:
		if self.first is None or day < self.first:
			return None
		if day in self.totals:
			return self.totals[day]
		known = [d for d in self.totals if d <= day and self.totals[d] is not None]
		return self.totals[max(known)] if known else None

	def change(self, end: date, days: int) -> int | None:
		start = end - timedelta(days=days)
		if self.first is None or start < self.first:
			return None
		now, then = self.at(end), self.at(start)
		return None if now is None or then is None else now - then


class Daily:

	def __init__(self, values: dict[date, int], first: date | None, counting_since: date | None = None):
		self.values, self.first = values, first
		self.counting_since = counting_since or first

	def sum(self, end: date, days: int) -> int | None:
		start = end - timedelta(days=days - 1)
		if self.first is None or start < self.first:
			return None
		return sum(self.values.get(start + timedelta(days=i), 0) for i in range(days))


def _window(value, previous, ready: date | None) -> dict:
	return {"value": value, "previous": previous, "ready": ready.isoformat() if value is None and ready else None}


def _total_card(rows: list[dict], key: str) -> dict:
	ready = [r[key] for r in rows if r[key]["value"] is not None]
	if not ready:
		dates = [r[key]["ready"] for r in rows if r[key]["ready"]]
		return {"value": None, "previous": None, "ready": min(dates) if dates else None}
	previous = [r[key]["previous"] for r in rows if r[key]["previous"] is not None]
	return {
		"value": sum(r["value"] for r in ready),
		"previous": sum(previous) if previous else None,
		"ready": None,
	}


def followers(accounts: dict[int, dict], today: date) -> dict:
	start = today - timedelta(days=HISTORY_DAYS)
	ids = tuple(accounts) or (0,)
	values: dict[int, dict[date, int]] = {}
	for row in frappe.db.sql(
		"""select account, date, total from `tabSocial Account Audience`
		where account in %s and date between %s and %s""", (ids, start, today), as_dict=True,
	):
		values.setdefault(cint(row.account), {})[getdate(row.date)] = cint(row.total)
	before = {
		cint(r.account): cint(r.total) for r in frappe.db.sql(
			"""select a.account, a.total from `tabSocial Account Audience` a
			join (select account, max(date) as date from `tabSocial Account Audience`
				where account in %s and date < %s group by account) last
			on last.account = a.account and last.date = a.date""", (ids, start), as_dict=True)
	}
	firsts = {
		cint(r.account): getdate(r.first) for r in frappe.db.sql(
			"""select account, min(date) as first from `tabSocial Account Audience`
			where account in %s group by account""", (ids,), as_dict=True)
	}

	days = [today - timedelta(days=CHART_DAYS - 1 - i) for i in range(CHART_DAYS)]
	rows, chart = [], []
	for account_id, account in accounts.items():
		first = firsts.get(account_id)
		if first is None:
			continue
		series = Series(values.get(account_id, {}), before.get(account_id), start, first)
		row = {
			"account": account,
			"total": series.at(today),
			"since": first.isoformat(),
			"short_history": first > today - timedelta(days=CHART_DAYS),
			"today": _window(series.change(today, 1), series.change(today - timedelta(days=1), 1), first + timedelta(days=1)),
			"yesterday": _window(series.change(today - timedelta(days=1), 1), series.change(today - timedelta(days=2), 1), first + timedelta(days=2)),
			"7_days": _window(series.change(today, 7), series.change(today - timedelta(days=7), 7), first + timedelta(days=7)),
			"30_days": _window(series.change(today, 30), series.change(today - timedelta(days=30), 30), first + timedelta(days=30)),
		}
		rows.append(row)
		chart.append({"account": account, "values": [series.change(d, 1) for d in days]})

	cards = {key: _total_card(rows, key) for key in ("today", "yesterday", "7_days", "30_days")}
	return {
		"cards": cards,
		"chart": {"days": [d.isoformat() for d in days], "series": chart},
		"accounts": rows,
		"total": sum(r["total"] or 0 for r in rows),
		"tracked": bool(rows),
	}


def record_views(account_id: int, provider: str):
	key = VIEWS.get(provider)
	if not key:
		return
	total = cint(frappe.db.sql(
		f"""select sum(json_extract(metrics, '$.{key}')) from `tabSocial Imported Post` where account = %s""",
		account_id)[0][0])
	day = _today().isoformat()
	name = frappe.db.get_value("Social Account Views", {"account": account_id, "date": day}, "name")
	if name:
		frappe.db.set_value("Social Account Views", name, "total", total, update_modified=False)
	else:
		frappe.get_doc({"doctype": "Social Account Views", "account": account_id, "date": day, "total": total}).insert(
			ignore_permissions=True)


def _facebook_daily(account_ids: list[int], today: date) -> dict[int, Daily]:
	if not account_ids:
		return {}
	rows = frappe.db.sql(
		"""select account, type, date, sum(value) as value from `tabSocial Facebook Insight`
		where account in %s and type in (%s, %s) and date <= %s group by account, type, date""",
		(tuple(account_ids), FB_POSTS_IMPRESSIONS, FB_MEDIA_VIEW, today), as_dict=True,
	)
	by_type: dict[int, dict[int, dict[date, int]]] = {}
	for row in rows:
		by_type.setdefault(cint(row.account), {}).setdefault(cint(row.type), {})[getdate(row.date)] = cint(row.value)
	result = {}
	for account_id, types in by_type.items():
		values = types.get(FB_MEDIA_VIEW) or types.get(FB_POSTS_IMPRESSIONS) or {}
		result[account_id] = Daily(values, min(values) if values else None)
	return result


def _views_daily(account_ids: list[int], today: date) -> dict[int, Daily]:
	if not account_ids:
		return {}
	snapshots: dict[int, dict[date, int]] = {}
	for row in frappe.db.sql(
		"""select account, date, total from `tabSocial Account Views` where account in %s and date <= %s""",
		(tuple(account_ids), today), as_dict=True,
	):
		snapshots.setdefault(cint(row.account), {})[getdate(row.date)] = cint(row.total)
	result = {}
	for account_id, values in snapshots.items():
		first = min(values)
		series = Series(values, None, first, first)
		daily = {}
		day = first + timedelta(days=1)
		while day <= today:
			change = series.change(day, 1)
			daily[day] = max(change or 0, 0)
			day += timedelta(days=1)
		result[account_id] = Daily(daily, first + timedelta(days=1) if first < today else None, first)
	return result


def reach(accounts: dict[int, dict], today: date) -> dict:
	facebook = _facebook_daily([i for i, a in accounts.items() if a["provider"] == "facebook_page"], today)
	views = _views_daily([i for i, a in accounts.items() if a["provider"] in VIEWS], today)
	rows, totals = [], []
	for account_id, account in accounts.items():
		if account["provider"] not in REACH_PROVIDERS:
			rows.append({"account": account, "available": False, "reason": no_reach_reason(account["provider"])})
			continue
		daily = facebook.get(account_id) or views.get(account_id)
		since = daily.counting_since if daily else None
		if daily is None or since is None:
			rows.append({"account": account, "available": True, "since": None, "total": None,
				"reason": _("No views imported yet: they arrive with the next import, every two hours.")})
			continue
		first = daily.first or (since + timedelta(days=1))
		total = daily.sum(today, (today - daily.first).days + 1) if daily.first else 0
		totals.append((since, total or 0))
		rows.append({
			"account": account,
			"available": True,
			"since": since.isoformat(),
			"short_history": since > today - timedelta(days=CHART_DAYS),
			"total": total,
			"today": _window(daily.sum(today, 1), daily.sum(today - timedelta(days=1), 1), first),
			"yesterday": _window(daily.sum(today - timedelta(days=1), 1), daily.sum(today - timedelta(days=2), 1), first + timedelta(days=1)),
			"7_days": _window(daily.sum(today, 7), daily.sum(today - timedelta(days=7), 7), first + timedelta(days=6)),
			"30_days": _window(daily.sum(today, 30), daily.sum(today - timedelta(days=30), 30), first + timedelta(days=29)),
		})

	rows.sort(key=lambda r: 0 if r.get("since") else 1 if r["available"] else 2)
	measured = [r for r in rows if r.get("since")]
	since = min((s for s, _ in totals), default=None)
	total = sum(t for _, t in totals)
	days = (today - since).days + 1 if since else 0
	return {
		"cards": {
			"today": _total_card(measured, "today") if measured else _window(None, None, None),
			"yesterday": _total_card(measured, "yesterday") if measured else _window(None, None, None),
			"since": {"date": since.isoformat() if since else None, "value": total if since else None,
				"per_day": round(total / days) if days else None},
		},
		"accounts": rows,
		"tracked": bool(measured),
	}


def _metric(metrics: dict, key: str | None) -> int | None:
	if not key or metrics is None:
		return None
	return cint(metrics.get(key))


def _score(provider: str, metrics: dict) -> int | None:
	if provider in VIEWS:
		return cint(metrics.get(VIEWS[provider]))
	if provider in ENGAGEMENT:
		return sum(cint(metrics.get(k)) for k in ENGAGEMENT[provider])
	return None


def _medians(account_ids: list[int], providers: dict[int, str]) -> dict[int, float]:
	if not account_ids:
		return {}
	rows = frappe.db.sql(
		"""select account, metrics from (
			select account, metrics, row_number() over (partition by account order by created_at desc) as n
			from `tabSocial Imported Post` where account in %s
		) recent where n <= %s""", (tuple(account_ids), MEDIAN_POSTS), as_dict=True,
	)
	scores: dict[int, list[int]] = {}
	for row in rows:
		account_id = cint(row.account)
		score = _score(providers.get(account_id), frappe.parse_json(row.metrics or "{}") or {})
		if score is not None:
			scores.setdefault(account_id, []).append(score)
	return {a: median(s) for a, s in scores.items() if s}


def rate(score: int | None, typical: float | None, published_at: datetime | None, now: datetime | None = None) -> dict:
	now = now or datetime.now(UTC)
	if published_at and now - published_at < timedelta(hours=TOO_EARLY_HOURS):
		return {"rating": "too_early", "ratio": None}
	if score is None or typical is None:
		return {"rating": None, "ratio": None}
	if typical <= 0:
		return {"rating": "strong" if score > 0 else "normal", "ratio": None}
	ratio = score / typical
	rating = "strong" if ratio >= STRONG else "weak" if ratio <= WEAK else "normal"
	return {"rating": rating, "ratio": round(ratio, 2)}


def _version_text(post: dict, account_id: int | None) -> str:
	versions = post["versions"]
	version = next((v for v in versions if account_id and cint(v.get("account_id")) == account_id), None)
	version = version or next((v for v in versions if v.get("is_original")), None) or (versions[0] if versions else None)
	content = frappe.parse_json(version.get("content") or "[]") if version else []
	body = content[0].get("body") if content and isinstance(content[0], dict) else ""
	return " ".join(util.remove_html_tags(body or "").split())


def posts(query: str = "", sort: str = "recent", network: str = "", limit: int = POSTS_LIMIT,
	account_ids: list[int] | None = None) -> dict:
	sort = sort if sort in SORTS else "recent"
	params = {"status": "published", "keyword": (query or "").strip(), "accounts": account_ids or []}
	names = post_query.names(params, "p.published_at desc, p.creation desc", POSTS_SCAN)
	loaded = load_posts(names)
	now = datetime.now(UTC)

	post_ids = {}
	if names:
		for row in frappe.get_all("Social Post Account", filters={"parent": ["in", names], "parenttype": "Social Post"},
			fields=["parent", "account", "provider_post_id"]):
			if row.provider_post_id:
				post_ids[(row.parent, cint(row.account))] = row.provider_post_id
	metrics: dict[tuple[int, str], dict] = {}
	if post_ids:
		for row in frappe.db.sql(
			"""select account, provider_post_id, metrics from `tabSocial Imported Post`
			where account in %s and provider_post_id in %s""",
			(tuple({a for _, a in post_ids}), tuple(set(post_ids.values()))), as_dict=True,
		):
			metrics[(cint(row.account), row.provider_post_id)] = frappe.parse_json(row.metrics or "{}") or {}
	providers = {a["id"]: a["provider"] for p in loaded.values() for a in p["accounts"]}
	medians = _medians(list(providers), providers)

	result = []
	for name in names:
		post = loaded.get(name)
		if not post:
			continue
		published = util.as_utc(post.get("published_at") or post.get("scheduled_at"))
		rows = []
		for account in post["accounts"]:
			if network and account["provider"] != network:
				continue
			provider = account["provider"]
			found = metrics.get((account["id"], post_ids.get((name, account["id"]))))
			views = _metric(found, VIEWS.get(provider)) if found is not None else None
			likes = _metric(found, LIKES.get(provider)) if found is not None else None
			rating = rate(_score(provider, found) if found is not None else None, medians.get(account["id"]), published, now)
			rows.append({
				"account": {k: account[k] for k in ("id", "name", "username", "image", "provider", "provider_name")},
				"text": _version_text(post, account["id"]),
				"url": account.get("external_url"),
				"views": views,
				"likes": likes,
				"has_views": provider in VIEWS,
				"has_likes": provider in LIKES,
				**rating,
			})
		if not rows:
			continue
		result.append({
			"id": name,
			"published_at": published.isoformat() if published else None,
			"text": _version_text(post, None),
			"accounts": rows,
			"views": _sum([r["views"] for r in rows]),
			"likes": _sum([r["likes"] for r in rows]),
			**_overall([r for r in rows]),
		})

	if sort == "views":
		result.sort(key=lambda p: p["views"] if p["views"] is not None else -1, reverse=True)
	elif sort == "likes":
		result.sort(key=lambda p: p["likes"] if p["likes"] is not None else -1, reverse=True)
	networks = sorted(
		{a.provider for a in frappe.get_all("Social Account", fields=["provider"])},
		key=lambda p: _provider_name(p),
	)
	return {
		"data": result[:limit],
		"total": post_query.count({"status": "published"}),
		"matched": len(result),
		"networks": [{"provider": p, "name": _provider_name(p)} for p in networks],
	}


def _sum(values: list) -> int | None:
	known = [v for v in values if v is not None]
	return sum(known) if known else None


def _overall(rows: list[dict]) -> dict:
	if any(r["rating"] == "too_early" for r in rows):
		return {"rating": "too_early", "ratio": None}
	ratios = [r["ratio"] for r in rows if r["ratio"] is not None]
	if ratios:
		ratio = sum(ratios) / len(ratios)
		return {"rating": "strong" if ratio >= STRONG else "weak" if ratio <= WEAK else "normal", "ratio": round(ratio, 2)}
	ratings = [r["rating"] for r in rows if r["rating"]]
	return {"rating": ratings[0] if ratings else None, "ratio": None}


def is_updating() -> bool:
	return bool(frappe.cache.get_value(UPDATING_KEY))


def update():
	if is_updating():
		return
	frappe.cache.set_value(UPDATING_KEY, frappe.session.user, expires_in_sec=UPDATING_SECONDS)
	frappe.enqueue(REFRESH_JOB, queue="long", timeout=UPDATING_SECONDS, job_id="social_media_overview_update",
		deduplicate=True, enqueue_after_commit=True, user=frappe.session.user)


def refresh_job(user: str | None = None):
	from frappe_social_media.core import imports

	try:
		imports.import_account_audience(now=True)
		imports.import_account_data(now=True)
		imports.process_metrics(now=True)
	finally:
		frappe.cache.delete_value(UPDATING_KEY)
		clear_cache()
		frappe.publish_realtime(UPDATED_EVENT, {"at": datetime.now(UTC).isoformat()}, user=user, after_commit=False)
		frappe.db.commit()  # nosemgrep
