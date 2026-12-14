"""
Minimal HTTP client for chainly's warehouse API (stdlib urllib: no extra dependency on the robot side).

Errors are split by what the caller should do:
  Rejected            chainly understood and refused (404/409/422): retrying won't help; drop it.
  ChainlyUnavailable  network error, timeout, 5xx, or 401 (token not configured yet): retry later.
"""
import json
import urllib.error
import urllib.parse
import urllib.request

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ChainlyUnavailable(Exception):
    pass


class Rejected(Exception):
    def __init__(self, code: int, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


class ChainlyClient:
    def __init__(self, base_url: str, token: str, timeout_s: float = 3.0) -> None:
        url = urllib.parse.urlparse(base_url)
        if url.scheme == "http" and url.hostname not in LOCAL_HOSTS:
            raise ValueError("plain http is only allowed to localhost; use https")
        if url.scheme not in ("http", "https"):
            raise ValueError(f"unsupported URL {base_url!r}")
        if not token:
            raise ValueError("bridge token is empty (set WAREHOUSE_BRIDGE_TOKEN)")
        self.base = base_url.rstrip("/")
        self.token = token
        self.timeout_s = timeout_s

    def pending_tasks(self) -> list[dict]:
        return self._request("GET", "/api/warehouse/tasks?status=pending")["tasks"]

    def post_event(self, task_id: int, status: str, robot: str, detail: str) -> dict:
        body = {"status": status, "robot": robot or None, "detail": detail or None}
        return self._request("POST", f"/api/warehouse/tasks/{int(task_id)}/events", body)

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("X-Bridge-Token", self.token)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            detail = _detail(e)
            if e.code in (404, 409, 422):
                raise Rejected(e.code, detail) from None
            raise ChainlyUnavailable(f"{e.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ChainlyUnavailable(str(e)) from None


def _detail(e: urllib.error.HTTPError) -> str:
    try:
        return str(json.loads(e.read()).get("detail", ""))[:200]
    except (ValueError, AttributeError, OSError):
        return e.reason or ""
