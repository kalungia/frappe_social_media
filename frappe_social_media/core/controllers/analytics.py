# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from datetime import UTC, date, datetime, timedelta

import frappe
from frappe.utils import cint, getdate

from frappe_social_media.core.resources import ACCOUNT_FIELDS, account_resource
from frappe_social_media.core.services import ServiceManager
from frappe_social_media.inertia import Json, Page, ValidationError, abort

PERIODS = {"7_days": 7, "30_days": 30, "90_days": 90}
PAGE_POST_ENGAGEMENTS, PAGE_MEDIA_VIEW = 2, 4

METRIC_KEYS = {
	"twitter": ["likes", "retweets", "impressions"],
	"mastodon": ["replies", "reblogs", "favourites"],
	"pixelfed": ["replies", "reblogs", "favourites"],
	"bluesky": ["likes", "reposts", "replies", "quotes"],
}


def _today() -> date:
	return datetime.now(UTC).date()


def _label(d: date) -> str:
	return f"{d.strftime('%b')} {d.day}"


def _query_period_from(period: str) -> tuple[date, date]:
	today = _today()
	return today - timedelta(days=PERIODS[period]), today


def _metrics(account: dict, period: str) -> dict:
	keys = METRIC_KEYS[account["provider"]]
	start, end = _query_period_from(period)
	sums = ", ".join(f"sum(json_extract(data, '$.{k}')) as `{k}`" for k in keys)
	row = frappe.db.sql(
		f"select {sums} from `tabSocial Account Metric` where account = %s and date between %s and %s",
		(account["id"], start, end), as_dict=True,
	)[0]
	return {k: cint(row.get(k)) for k in keys}


def _facebook_metrics(account: dict, period: str) -> dict:
	start, end = _query_period_from(period)
	rows = frappe.db.sql(
		"""select type, sum(value) as total from `tabSocial Facebook Insight`
		where account = %s and date between %s and %s group by type""",
		(account["id"], start, end), as_dict=True,
	)
	totals = {cint(r.type): cint(r.total) for r in rows}
	return {
		"page_post_engagements": totals.get(PAGE_POST_ENGAGEMENTS, 0),
		"page_media_view": totals.get(PAGE_MEDIA_VIEW, 0),
	}


def _audience(account: dict, period: str) -> dict:
	start, end = _query_period_from(period)
	rows = frappe.db.sql(
		"""select date, sum(total) as total from `tabSocial Account Audience`
		where account = %s and date between %s and %s group by date order by date asc""",
		(account["id"], start, end), as_dict=True,
	)
	report = {getdate(r.date): cint(r.total) for r in rows}
	first = min(report) if report else None
	today = _today()
	labels, values = [], []
	for offset in range(PERIODS[period] - 1, -1, -1):
		d = today - timedelta(days=offset)
		labels.append(_label(d))
		values.append(report.get(d) if first and d >= first else None)
	return {"labels": labels, "values": values}


def account_reports(account: dict, period: str) -> dict:
	provider = account["provider"]
	if provider == "facebook_page":
		return {"metrics": _facebook_metrics(account, period), "audience": _audience(account, period)}
	if provider not in METRIC_KEYS:
		from frappe_social_media.core.imports import AUDIENCE_JOBS

		return {"metrics": {}, "audience": _audience(account, period)} if provider in AUDIENCE_JOBS else {}
	report = {"metrics": _metrics(account, period), "audience": _audience(account, period)}
	if provider == "twitter":
		report["tier"] = (ServiceManager.configuration("twitter") or {}).get("tier")
	return report


def _daily_followers(account_id: int, days: list[date]) -> dict:
	rows = frappe.get_all("Social Account Audience", filters={"account": account_id, "date": ["between", [days[0], days[-1]]]},
		fields=["date", "total"], order_by="date asc")
	counts = {getdate(r.date): cint(r.total) for r in rows}
	current = frappe.db.get_value("Social Account Audience", {"account": account_id, "date": ["<", days[0]]},
		"total", order_by="date desc")
	current = cint(current) if current is not None else None
	result = {}
	for d in days:
		current = counts.get(d, current)
		result[d] = current
	return result


def overview_reports(accounts: list[dict], period: str) -> dict:
	today = _today()
	days = [today - timedelta(days=PERIODS[period] - 1 - i) for i in range(PERIODS[period])]
	audience = {a["id"]: _daily_followers(a["id"], days) for a in accounts}
	post_counts = {}
	if accounts:
		post_counts = {
			cint(r.account): cint(r.total) for r in frappe.db.sql(
				"""select account, count(*) as total from `tabSocial Imported Post`
				where account in %s and date(created_at) between %s and %s group by account""",
				(tuple(a["id"] for a in accounts), days[0], days[-1]), as_dict=True)
		}
	rows = []
	for account in accounts:
		followers = [v for v in audience[account["id"]].values() if v is not None]
		rows.append({
			"account": account,
			"followers": followers[-1] if followers else None,
			"follower_growth": followers[-1] - followers[0] if followers else None,
			"posts": post_counts.get(account["id"], 0),
		})
	rows.sort(key=lambda r: (r["followers"] is None, -(r["followers"] or 0)))

	combined = []
	for d in days:
		values = [audience[a["id"]][d] for a in accounts if audience[a["id"]][d] is not None]
		combined.append(sum(values) if values else None)

	return {
		"total_followers": sum(r["followers"] or 0 for r in rows),
		"follower_growth": sum(r["follower_growth"] or 0 for r in rows),
		"posts": sum(r["posts"] for r in rows),
		"audience": {"labels": [_label(d) for d in days], "values": combined},
		"accounts": rows,
	}


def index(request):
	period = request.input("period")
	period = period if period in PERIODS else "30_days"

	rows = frappe.get_all("Social Account", fields=ACCOUNT_FIELDS, order_by="creation asc, name asc")
	accounts = [account_resource(r) for r in rows]

	account = None
	if uuid := request.route("account"):
		account = next((a for a in accounts if a["uuid"] == uuid), None)
		if not account:
			abort(404, "Not Found")

	return Page("Analytics", {
		"accounts": lambda: accounts,
		"account": lambda: account,
		"period": period,
		"reports": lambda: account_reports(account, period) if account else None,
		"overview": lambda: None if account else overview_reports(accounts, period),
	})


def reports(request):
	account_id, period = request.input("account_id"), request.input("period")
	errors = {}
	if not str(account_id or "").isdigit() or not frappe.db.exists("Social Account", cint(account_id)):
		errors["account_id"] = "The selected account id is invalid."
	if period not in PERIODS:
		errors["period"] = "The selected period is invalid."
	if errors:
		raise ValidationError(errors)
	row = frappe.get_all("Social Account", filters={"name": cint(account_id)}, fields=ACCOUNT_FIELDS)[0]
	return Json(account_reports(account_resource(row), period))
