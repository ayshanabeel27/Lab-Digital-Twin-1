"""HTTP client for the Flask API (standard library only).

Errors are classified so the agent reacts correctly:
- network errors, timeouts, 408, 429 and 5xx  -> retry later with backoff
- 401 / 403 (bad or revoked key, disabled PC) -> keep data, back off long, log loudly
- 400 / 413 / 422 (data the server will never accept) -> drop that item, log it
"""
import json
import logging
import ssl
import urllib.error
import urllib.request

from . import __version__

log = logging.getLogger("labtwin.sender")


class SendError(Exception):
    def __init__(self, message, *, retry: bool, auth: bool = False, status: int | None = None):
        super().__init__(message)
        self.retry = retry
        self.auth = auth
        self.status = status


class Sender:
    def __init__(self, config):
        self.config = config
        self._ctx = ssl.create_default_context(cafile=config.ca_bundle) if config.ca_bundle else None

    def post(self, path: str, body: dict, timeout: float | None = None) -> dict:
        req = urllib.request.Request(
            self.config.api_base + path,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}",
                "User-Agent": f"LabTwinAgent/{__version__}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.config.request_timeout_s,
                                        context=self._ctx) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            detail = _error_message(e)
            if e.code in (401, 403):
                raise SendError(f"{path}: rejected ({e.code}) {detail}", retry=False, auth=True, status=e.code) from None
            if e.code in (408, 429) or e.code >= 500:
                raise SendError(f"{path}: server error {e.code} {detail}", retry=True, status=e.code) from None
            raise SendError(f"{path}: invalid request {e.code} {detail}", retry=False, status=e.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise SendError(f"{path}: cannot reach server ({e})", retry=True) from None
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            raise SendError(f"{path}: server returned non-JSON response", retry=True) from None
        if not isinstance(data, dict):
            raise SendError(f"{path}: unexpected response shape", retry=True)
        return data

    # Typed calls with response validation -------------------------------
    def send_samples(self, samples: list[dict]) -> int:
        data = self.post("/telemetry", {"samples": samples})
        if not isinstance(data.get("received"), int) or data["received"] != len(samples):
            raise SendError("/telemetry: server did not confirm the batch", retry=True)
        return data.get("stored", 0)

    def heartbeat(self, body: dict) -> dict:
        data = self.post("/heartbeat", body)
        if data.get("ok") is not True:
            raise SendError("/heartbeat: server did not confirm", retry=True)
        return data

    def status_event(self, body: dict, timeout: float | None = None):
        data = self.post("/status", body, timeout=timeout)
        if data.get("ok") is not True:
            raise SendError("/status: server did not confirm", retry=True)


def _error_message(e):
    try:
        body = json.loads(e.read() or b"{}")
        return body.get("error", {}).get("message", "")
    except Exception:
        return ""
