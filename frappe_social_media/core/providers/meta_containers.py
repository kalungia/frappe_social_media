# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

from frappe_social_media.core.providers.base import ERROR, OK, ConnectionLost, http
from frappe_social_media.core.providers.media import PublicUrlRequired

MAX_POLLS = 40
NOT_READY_CODES = {9007}


class ContainerPublisher:
	container_edge = "media"
	publish_edge = "media_publish"
	status_field = "status_code"
	status_fields = "status_code,status"

	def owner_url(self, edge: str) -> str:
		raise NotImplementedError

	def object_url(self, object_id: str) -> str:
		raise NotImplementedError

	def token_params(self) -> dict:
		raise NotImplementedError

	def container_payloads(self, text: str, media: list, options: dict) -> tuple[list[dict], dict]:
		raise NotImplementedError

	def permalink(self, post_id: str) -> str | None:
		try:
			response = self.build_response(http("GET", self.object_url(post_id),
				params={"fields": "permalink", **self.token_params()}))
		except ConnectionLost:
			return None
		return response.get("permalink") if response.is_ok() else None


	def publish_containers(self, text: str, media: list, params: dict | None = None):
		params = params or {}
		state = dict(params.get("resume") or {})
		try:
			if not state.get("creation_id"):
				children, parent = self.container_payloads(text, media, params)
				ids = dict(state.get("children") or {})
				for position, payload in enumerate(children):
					if str(position) in ids:
						continue
					created = self.create_container(payload)
					if not created.is_ok():
						return self._keep_state(created, {**state, "children": ids})
					ids[str(position)] = str(created.id)
				state = {**state, "children": ids}
				if children:
					if waiting := self.wait_for_containers(list(ids.values()), state):
						return waiting
					parent = {**parent, "children": ",".join(ids[str(p)] for p in range(len(children)))}
				created = self.create_container(parent)
				if not created.is_ok():
					return self._keep_state(created, state)
				state = {**state, "creation_id": str(created.id), "polls": 0}

			if waiting := self.wait_for_containers([state["creation_id"]], state):
				return waiting
		except PublicUrlRequired as e:
			return self.response(ERROR, [str(e)])
		except ConnectionLost:
			return self.retry_lost_connection(state)

		published = self.build_response(http("POST", self.owner_url(self.publish_edge),
			data={"creation_id": state["creation_id"], **self.token_params()}, timeout=60))
		if published.has_error() and published.get("error.code") in NOT_READY_CODES:
			return self.poll_again(state, MAX_POLLS) or self.response(ERROR, ["The media took too long to process."])
		if not published.is_ok():
			return self._keep_state(published, state)

		post_id = str(published.id)
		url = self.permalink(post_id)
		return self.response(OK, {"id": post_id, "data": {"url": url} if url else None})

	def create_container(self, payload: dict):
		return self.build_response(http("POST", self.owner_url(self.container_edge),
			data={**payload, **self.token_params()}, timeout=60))

	def wait_for_containers(self, ids: list[str], state: dict):
		for container_id in ids:
			response = self.build_response(http("GET", self.object_url(container_id),
				params={"fields": self.status_fields, **self.token_params()}))
			if not response.is_ok():
				return self._keep_state(response, state)
			status = str(response.get(self.status_field) or "").upper()
			if status in ("FINISHED", "PUBLISHED"):
				continue
			if status in ("ERROR", "EXPIRED"):
				reason = response.get("error_message") or response.get("status") or "The network could not process the media."
				return self.response(ERROR, [str(reason)])
			return self.poll_again(state, MAX_POLLS) or self.response(ERROR, ["The media took too long to process."])
		return None

	@staticmethod
	def _keep_state(response, state: dict):
		return response.with_resume_state(state) if response.has_exceeded_rate_limit() else response
