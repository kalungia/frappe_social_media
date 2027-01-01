# Copyright (c) 2026, Abraham Kalungi
# License: AGPL-3.0. See license.txt

import base64
import hashlib
import json
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from frappe_social_media.core.providers.base import random_string


class Base64Url:
	@staticmethod
	def encode(data: bytes | str) -> str:
		if isinstance(data, str):
			data = data.encode()
		return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

	@staticmethod
	def decode(data: str) -> bytes:
		return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


class PrivateKey:

	ALG = "ES256"
	KID = "illuminate"
	COORDINATE_LENGTH = 32

	def __init__(self, key: ec.EllipticCurvePrivateKey):
		self.key = key

	@classmethod
	def create(cls) -> "PrivateKey":
		return cls(ec.generate_private_key(ec.SECP256R1()))

	@classmethod
	def load(cls, key: str | None = None) -> "PrivateKey":
		if not key:
			from frappe_social_media.core.services import ServiceManager

			key = ServiceManager.get("bluesky", "configuration.private_key")
		if not key:
			raise ValueError("Private key not configured")
		try:
			private = serialization.load_pem_private_key(Base64Url.decode(key), password=None)
		except Exception as e:
			raise ValueError("The private key is not a valid P-256 key.") from e
		if not isinstance(private, ec.EllipticCurvePrivateKey) or not isinstance(private.curve, ec.SECP256R1):
			raise ValueError("The private key is not a valid P-256 key.")
		return cls(private)

	def private_pem(self) -> bytes:
		return self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
			serialization.NoEncryption())

	def private_b64(self) -> str:
		return Base64Url.encode(self.private_pem())

	def public_jwk(self) -> dict:
		numbers = self.key.public_key().public_numbers()
		return {
			"kty": "EC",
			"crv": "P-256",
			"x": Base64Url.encode(numbers.x.to_bytes(self.COORDINATE_LENGTH, "big")),
			"y": Base64Url.encode(numbers.y.to_bytes(self.COORDINATE_LENGTH, "big")),
			"kid": self.KID,
			"alg": self.ALG,
			"use": "sig",
		}

	def sign(self, data: bytes) -> bytes:
		r, s = decode_dss_signature(self.key.sign(data, ec.ECDSA(hashes.SHA256())))
		return r.to_bytes(self.COORDINATE_LENGTH, "big") + s.to_bytes(self.COORDINATE_LENGTH, "big")


class JsonWebToken:
	@staticmethod
	def encode(head: dict, payload: dict, key: PrivateKey) -> str:
		head = {"typ": "JWT", "alg": PrivateKey.ALG, **head}
		signing_input = f"{JsonWebToken._segment(head)}.{JsonWebToken._segment(payload)}"
		return f"{signing_input}.{Base64Url.encode(key.sign(signing_input.encode()))}"

	@staticmethod
	def _segment(data: dict) -> str:
		return Base64Url.encode(json.dumps(data, separators=(",", ":"), ensure_ascii=False))


class DPoP:

	AUTH_NONCE = "dpop_auth_nonce"
	API_NONCE = "dpop_api_nonce"
	TYP = "dpop+jwt"

	@staticmethod
	def generate() -> str:
		return PrivateKey.create().private_b64()

	@staticmethod
	def _head(key: PrivateKey) -> dict:
		return {"typ": DPoP.TYP, "alg": PrivateKey.ALG, "jwk": key.public_jwk()}

	@staticmethod
	def auth_proof(key: PrivateKey, url: str, nonce: str | None = "", method: str = "POST") -> str:
		now = int(time.time())
		return JsonWebToken.encode(DPoP._head(key), {
			"nonce": nonce or "",
			"htm": method,
			"htu": url,
			"jti": random_string(64),
			"iat": now,
			"exp": now + 600,
		}, key)

	@staticmethod
	def api_proof(key: PrivateKey, iss: str, url: str, token: str, nonce: str | None = "", method: str = "POST") -> str:
		now = int(time.time())
		return JsonWebToken.encode(DPoP._head(key), {
			"nonce": nonce or "",
			"iss": iss,
			"htu": url,
			"htm": method,
			"jti": random_string(64),
			"iat": now,
			"exp": now + 600,
			"ath": Base64Url.encode(hashlib.sha256(token.encode()).digest()),
		}, key)
