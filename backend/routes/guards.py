"""
Write guards for the warehouse API.

- Stock/task writes only run where the robots are (WAREHOUSE_MODE=local),
  so nobody on the public deploy can move stock.
- The ROS order bridge authenticates with a shared token from the env.
"""
import hmac
import os

from fastapi import Header, HTTPException

LOCAL_ONLY_DETAIL = "Warehouse writes are disabled on this deployment (WAREHOUSE_MODE != local)"


def is_local_mode() -> bool:
    return os.getenv("WAREHOUSE_MODE", "") == "local"


def require_local_mode() -> None:
    if not is_local_mode():
        raise HTTPException(status_code=403, detail=LOCAL_ONLY_DETAIL)


def require_bridge_token(x_bridge_token: str | None = Header(default=None)) -> None:
    expected = os.getenv("WAREHOUSE_BRIDGE_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=503, detail="Bridge token not configured")
    if not x_bridge_token or not hmac.compare_digest(x_bridge_token, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing bridge token")
