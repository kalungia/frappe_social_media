app_name = "frappe_social_media"
app_title = "Frappe Social Media"
app_publisher = "Abraham Kalungi"
app_description = "Social media scheduling and management for Frappe"
app_email = "abrahamskalungi@gmail.com"
app_license = "agpl-3.0"


add_to_apps_screen = [
	{
		"name": "frappe_social_media",
		"logo": "/assets/frappe_social_media/frontend/favicon.svg",
		"title": "Social Media",
		"route": "/social",
		"has_permission": "frappe_social_media.core.permissions.has_app_permission",
	}
]

website_route_rules = [
	{"from_route": "/social/<path:app_path>", "to_route": "social"},
]

fixtures = [{"dt": "Role", "filters": [["name", "=", "Social Media Manager"]]}]


after_install = "frappe_social_media.install.after_install"


doc_events = {
	"*": {
		"after_insert": "frappe_social_media.core.social_tasks.on_doc_event",
		"on_update": "frappe_social_media.core.social_tasks.on_doc_event",
		"on_update_after_submit": "frappe_social_media.core.social_tasks.on_doc_event",
		"on_submit": "frappe_social_media.core.social_tasks.on_doc_event",
		"on_cancel": "frappe_social_media.core.social_tasks.on_doc_event",
		"on_trash": "frappe_social_media.core.social_tasks.on_doc_event",
	}
}


flow_agents = [
	"frappe_social_media.ai.agent.agents",
	"frappe_social_media.ai.ideas.agents",
	"frappe_social_media.ai.task_writer.agents",
	"frappe_social_media.ai.style.agents",
]

scheduler_events = {
	"cron": {
		"* * * * *": [
			"frappe_social_media.core.publishing.run_scheduled_posts",
			"frappe_social_media.core.imports.dispatch_released_jobs",
			"frappe_social_media.core.task_sources.run_due",
		],
		"*/15 * * * *": ["frappe_social_media.core.replies.schedule"],
		"0 */2 * * *": ["frappe_social_media.core.imports.import_account_data"],
		"0 */3 * * *": [
			"frappe_social_media.core.imports.import_account_audience",
			"frappe_social_media.core.imports.process_metrics",
		],
	},
	"daily": ["frappe_social_media.core.social_tasks.cleanup_runs"],
}


