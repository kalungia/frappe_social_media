# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import os
import shutil

import frappe
from frappe.utils import cint, get_bench_path

from frappe_social_media.core import util
from frappe_social_media.core.permissions import is_admin
from frappe_social_media.inertia import Page, abort


def _require_admin():
	if not is_admin():
		abort(403, "This action is unauthorized.")


def _check(fn, default=None):
	try:
		return fn()
	except Exception:
		return default


def _last_scheduled_run() -> dict:
	last = frappe.db.get_value("Scheduled Job Type",
		{"method": "frappe_social_media.core.publishing.run_scheduled_posts"}, "last_execution")
	if not last:
		return {"variant": "error", "message": "Scheduled posts have never been checked"}
	diff = int(abs((frappe.utils.now_datetime() - frappe.utils.get_datetime(last)).total_seconds()) // 60)
	return {"variant": "success" if diff < 10 else "warning",
		"message": f"Scheduled posts last checked {diff} minute(s) ago"}


def _scheduler() -> dict:
	from frappe.utils.scheduler import is_scheduler_inactive

	inactive = _check(lambda: is_scheduler_inactive(verbose=False), True)
	last = _last_scheduled_run()
	return {
		"enabled": not inactive,
		"variant": "error" if inactive else last["variant"],
		"message": last["message"],
	}


def _workers() -> int:
	from frappe.utils.background_jobs import get_workers

	return len(_check(get_workers, []) or [])


def _redis_queue() -> bool:
	from frappe.utils.background_jobs import get_redis_conn

	return bool(_check(lambda: get_redis_conn().ping(), False))


def _socketio() -> bool:
	import socket

	port = cint(frappe.conf.socketio_port) or 9000

	def probe():
		with socket.create_connection(("127.0.0.1", port), timeout=0.5):
			return True

	return bool(_check(probe, False))


def _ai() -> dict:
	from frappe_social_media.ai.chat import HAS_FLOW, is_enabled

	if not HAS_FLOW:
		return {"available": False, "enabled": False, "model": None, "server": None}

	def model():
		from frappe_social_media.ai.agent import AGENT, default_model

		return frappe.db.get_value("Flow Agent", AGENT, "model") or default_model()

	def server():
		from frappe.flow.daemon.lifecycle import healthy

		return healthy()

	return {
		"available": True,
		"enabled": bool(_check(is_enabled, False)),
		"model": _check(model),
		"server": _check(server),
	}


def _version(cmd: list[str]) -> str:
	import subprocess

	def run():
		if not shutil.which(cmd[0]):
			return ""
		return subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout.strip()

	return _check(run, "") or ""


def status(request):
	_require_admin()
	import platform

	return Page("System/Status", {
		"health": {
			"site": frappe.local.site,
			"env": "developer" if frappe.conf.developer_mode else "production",
			"debug": bool(frappe.conf.developer_mode),
			"workers": _workers(),
			"redis_queue": _redis_queue(),
			"scheduler": _scheduler(),
			"socketio": _socketio(),
			"ai": _ai(),
		},
		"tech": {
			"bench_path": get_bench_path(),
			"file_storage": os.path.realpath(frappe.get_site_path("public", "files")),
			"log_path": _log_dir(),
			"cache": "Redis" if frappe.conf.redis_cache else "Not configured",
			"user_agent": frappe.request.headers.get("User-Agent") if frappe.request else "",
			"ffmpeg_status": "Installed" if shutil.which("ffmpeg") and shutil.which("ffprobe") else "Not Installed",
			"versions": {
				"app": frappe.get_attr("frappe_social_media.__version__"),
				"frappe": frappe.__version__,
				"python": platform.python_version(),
				"mariadb": _check(lambda: frappe.db.sql("select version()")[0][0], ""),
				"node": _version(["node", "--version"]).lstrip("v"),
			},
		},
	})


def _log_dir() -> str:
	return os.path.realpath(os.path.join(get_bench_path(), "logs"))
