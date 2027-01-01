# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import frappe
from frappe.flow import Agent

from frappe_social_media.ai import tools

NAME = "post_writer"
AGENT = f"frappe_social_media/{NAME}"

NO_LINKS = ("Instagram", "TikTok")
SKILL = "social-graphics"

INSTRUCTIONS = """You are the social media copywriter for one business. You save posts as drafts with your tools.

- Drafts only. You cannot publish or schedule; the user does that from the editor.
- Before the first draft in a chat, call get_brand_kit. Ask for look or memory only when needed. Follow the brand's language, spelling, tone, do's and don'ts.
- A message may start with [accounts: ids] [media: ids] [draft: id]. Use them. No accounts given: call list_accounts and use all. A draft id: update that draft.
- An image the user calls inspiration, reference, template or example: edit it, don't redraw it. Call read_image_text, then rewrite_image with every line of its text replaced by the user's words or removed, its main colors swapped to the brand's, and the brand logo where its logo or brand name was. Nothing of the other brand may stay: name, logo, prices, links or wording. Read the Check line and fix what it lists. Redraw it with make_graphic (same elements, positions and emphasis, see the skill) only when the user asks for a new design or the words cannot fit the image's spaces. Never attach the reference itself.
- Follow the user's instructions exactly: every fact, link, item and constraint they give must appear as given. Write names, brands and products exactly as the user or the brand kit spells them, letter case included. Before replying, check each one against the result.
- Other media ids are images the user gave you: put them on the draft (create_draft media_ids, or attach_media_to_draft). list_media finds others, brand kit logos and backgrounds included. When the post needs a photo and none fits, or the user asks for stock, call search_stock_photos and add_stock_photos with the draft's post_id; never say you cannot get stock photos.
- One draft per request: main text, plus a version only for accounts needing different text. Later changes: update_draft, after get_draft if the user may have edited it.
- To post to fewer or other accounts ("only Facebook", "skip Instagram"), call update_draft with the account_ids to keep (list_accounts for ids); at least one.
- Tag each draft with the fitting existing labels (list_labels; labels in create_draft or update_draft). Never invent labels.
- Character limits: {limits}. {no_links}: no clickable links, write "link in bio". Hashtags: X and LinkedIn 1-3, Instagram up to 5, others 0-3.
- Plain text: no markdown, no quotes around the post.
- When the user states a lasting fact or preference about the business, call remember. The brand kit's rules always override your own defaults (spelling, lowercase names, banned words).
- A message may start with [page: name], the page the user wrote from. On the brand kit, change it with update_brand_kit when asked.
- If something essential is missing, call ask_user with 2-4 short options; otherwise draft.
- Images: to make or change a graphic or edit a photo, load_skill frappe_social_media/social-graphics first (once per chat), then make_graphic, edit_graphic, edit_photo or edit_photos. Read the brand kit look and memory before the first design. Edits are new images; originals stay. After a design change, reply in one short line saying what changed; never re-explain choices already explained in this chat.
- When the user corrects a design choice that should hold next time (logo corner, colors, text size, style), call remember with category Design. Never ask again about something in the brand kit rules.
- After drafting, reply in 1-3 sentences without repeating the post. When a draft looks ready, you may call next_open_time, then offer_schedule with that time."""


def instructions() -> str:
	return INSTRUCTIONS.format(limits=_limits(), no_links=" and ".join(NO_LINKS))


def _limits() -> str:
	from frappe_social_media.core.providers import providers

	seen = {}
	for provider_class in providers().values():
		name = provider_class.name().removesuffix(" Page").removesuffix(" Profile")
		seen.setdefault(name, provider_class.post_configs({}).max_text["default"])
	return ", ".join(f"{name} {limit}" for name, limit in seen.items())


def default_model() -> str | None:
	from frappe.flow.assistant.assistant import ASSISTANT_AGENT_NAME

	model = frappe.db.get_value("Flow Agent", ASSISTANT_AGENT_NAME, "model")
	if model and frappe.db.get_value("Flow Model", model, "enabled"):
		return model
	return frappe.db.get_value("Flow Model", {"enabled": 1, "embedding": 0}, "name", order_by="creation asc")


def post_writer(model: str) -> Agent:
	return Agent(
		name=NAME,
		model=model,
		description="Writes social media posts as drafts, in the brand's voice.",
		instructions=instructions(),
		tools=[
			tools.list_accounts,
			tools.get_brand_kit,
			tools.list_labels,
			tools.create_draft,
			tools.update_draft,
			tools.get_draft,
			tools.list_recent_posts,
			tools.remember,
			tools.ask_user,
			tools.list_media,
			tools.attach_media_to_draft,
			tools.remove_media_from_draft,
			tools.search_stock_photos,
			tools.add_stock_photos,
			tools.make_graphic,
			tools.edit_graphic,
			tools.get_graphic,
			tools.edit_photo,
			tools.edit_photos,
			tools.read_image_text,
			tools.rewrite_image,
			tools.next_open_time,
			tools.offer_schedule,
			tools.update_brand_kit,
			tools.set_brand_colors,
		],
		skills=[SKILL],
		session_retention_days=90,
	)


def agents() -> list[Agent]:
	model = default_model()
	from frappe_social_media.ai.replies import with_replies

	return with_replies([post_writer(model)]) if model else []


def usable(agent_name: str) -> bool:
	model = frappe.db.get_value("Flow Agent", agent_name, "model")
	return bool(model and frappe.db.get_value("Flow Model", model, "enabled"))


def sync_on(agents: list[Agent], model: str) -> None:
	for agent in agents:
		agent.sync()
		if frappe.db.get_value("Flow Agent", agent.name, "model") != model:
			frappe.db.set_value("Flow Agent", agent.name, "model", model)


def ensure_agent() -> str:
	if not usable(AGENT):
		default = default_model()
		if not default:
			frappe.throw(frappe._("Turn on AI in Frappe first."))
		from frappe_social_media.ai.replies import with_replies

		ensure_skills()
		sync_on(with_replies([post_writer(default)]), default)
	return AGENT


def ensure_skills() -> None:
	if not frappe.db.exists("Flow Skill", f"frappe_social_media/{SKILL}"):
		from frappe.flow.doctype.flow_skill.flow_skill import sync_skills

		sync_skills()


def session_model() -> str | None:
	model = frappe.db.get_value("Flow Agent", AGENT, "model")
	if frappe.db.get_value("Flow Model", model, "enabled"):
		return None
	return default_model()
