"""HTTP client for POST /api/environment and /api/energy (standard library only)."""
import json
import ssl
import urllib.error
import urllib.request

from . import __version__


class SendError(Exception):
    def __init__(self, message, *, retry: bool, auth: bool = False, status=None):
        super().__init__(message)
        self.retry, self.auth, self.status = retry, auth, status


class Sender:
    def __init__(self, config):
        self.config = config
        self._ctx = ssl.create_default_context(cafile=config.ca_bundle) if config.ca_bundle else None

    def post(self, endpoint: str, body: dict) -> dict:
        req = urllib.request.Request(
            f"{self.config.api_base}/{endpoint}", data=json.dumps(body).encode(), method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.config.api_key}",
                     "User-Agent": f"LabTwinCollector/{__version__}"})
        try:
            with urllib.request.urlopen(req, timeout=self.config.request_timeout_s, context=self._ctx) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            msg = _message(e)
            if e.code in (401, 403):
                raise SendError(f"{endpoint}: key rejected ({e.code}) {msg}", retry=False, auth=True,
                                status=e.code) from None
            if e.code in (408, 429) or e.code >= 500:
                raise SendError(f"{endpoint}: server error {e.code} {msg}", retry=True, status=e.code) from None
            raise SendError(f"{endpoint}: refused {e.code} {msg}", retry=False, status=e.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise SendError(f"{endpoint}: cannot reach server ({e})", retry=True) from None
        try:
            data = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            raise SendError(f"{endpoint}: non-JSON response", retry=True) from None
        if not isinstance(data, dict) or data.get("ok") is not True:
            raise SendError(f"{endpoint}: server did not confirm", retry=True)
        return data


def _message(e):
    try:
        return json.loads(e.read() or b"{}").get("error", {}).get("message", "")
    except Exception:
        return ""
