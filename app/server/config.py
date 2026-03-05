"""Dual-mode configuration for local development and Databricks Apps."""

import os
from databricks.sdk import WorkspaceClient

IS_DATABRICKS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

_workspace_client = None


def get_workspace_client() -> WorkspaceClient:
    global _workspace_client
    if _workspace_client is None:
        if IS_DATABRICKS_APP:
            _workspace_client = WorkspaceClient()
        else:
            profile = os.environ.get("DATABRICKS_PROFILE", "tko")
            _workspace_client = WorkspaceClient(profile=profile)
    return _workspace_client


def get_oauth_token() -> str:
    """Get OAuth token for Lakebase and API calls."""
    w = get_workspace_client()
    if w.config.token:
        return w.config.token
    auth_headers = w.config.authenticate()
    if auth_headers and "Authorization" in auth_headers:
        return auth_headers["Authorization"].replace("Bearer ", "")
    raise RuntimeError("Could not obtain OAuth token")


def get_workspace_host() -> str:
    """Get workspace host URL with https:// prefix."""
    if IS_DATABRICKS_APP:
        host = os.environ.get("DATABRICKS_HOST", "")
        if host and not host.startswith("http"):
            host = f"https://{host}"
        return host
    w = get_workspace_client()
    return w.config.host


def get_warehouse_id() -> str:
    return os.environ.get("DATABRICKS_WAREHOUSE_ID", "fe69251ee5108104")


LAKEBASE_HOST = os.environ.get(
    "PGHOST", "instance-e642f3d6-0dcb-402f-b611-1f3498b5e9cb.database.cloud.databricks.com"
)
LAKEBASE_PORT = int(os.environ.get("PGPORT", "5432"))
LAKEBASE_DB = os.environ.get("PGDATABASE", "disruption_ops")
LAKEBASE_USER = os.environ.get("PGUSER", "")

UC_CATALOG = "carneiro_tko_catalog"
UC_SCHEMA = "disruption_pipeline"
VECTOR_SEARCH_ENDPOINT = "disruption-vs-endpoint"
VECTOR_SEARCH_INDEX = "carneiro_tko_catalog.disruption_pipeline.knowledge_base_index"
FOUNDATION_MODEL = "databricks-claude-sonnet-4-5"
