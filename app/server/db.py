"""Async Lakebase connection pool with OAuth token refresh."""

import asyncio
import os
from typing import Optional, Any

import asyncpg

from server.config import (
    get_oauth_token,
    LAKEBASE_HOST,
    LAKEBASE_PORT,
    LAKEBASE_DB,
    LAKEBASE_USER,
    IS_DATABRICKS_APP,
)


class DatabasePool:
    """Async database pool with OAuth token refresh support."""

    def __init__(self):
        self._pool: Optional[asyncpg.Pool] = None
        self._demo_mode = False
        self._refresh_task: Optional[asyncio.Task] = None

    @property
    def is_demo_mode(self) -> bool:
        return self._demo_mode

    async def get_pool(self) -> Optional[asyncpg.Pool]:
        if self._demo_mode:
            return None
        if self._pool is not None:
            return self._pool

        pg_host = LAKEBASE_HOST
        if not pg_host:
            print("[DB] Lakebase not configured - using demo mode")
            self._demo_mode = True
            return None

        try:
            token = get_oauth_token()
            pg_user = LAKEBASE_USER
            if not pg_user:
                if IS_DATABRICKS_APP:
                    pg_user = os.environ.get("DATABRICKS_CLIENT_ID", "")
                else:
                    from server.config import get_workspace_client
                    w = get_workspace_client()
                    # For provisioned Lakebase, use the user's email
                    try:
                        me = w.current_user.me()
                        pg_user = me.user_name or ""
                    except Exception:
                        pg_user = getattr(w.config, "client_id", "") or ""

            self._pool = await asyncpg.create_pool(
                host=pg_host,
                port=LAKEBASE_PORT,
                database=LAKEBASE_DB,
                user=pg_user,
                password=token,
                ssl="require",
                min_size=2,
                max_size=10,
                command_timeout=30,
            )
            print(f"[DB] Connected to Lakebase at {pg_host}:{LAKEBASE_PORT}/{LAKEBASE_DB}")
            return self._pool
        except Exception as e:
            print(f"[DB] Lakebase connection failed: {e}")
            self._demo_mode = True
            return None

    async def refresh_token(self):
        """Refresh OAuth token by recreating pool."""
        if self._pool:
            try:
                await self._pool.close()
            except Exception:
                pass
            self._pool = None
            self._demo_mode = False
        await self.get_pool()

    async def start_refresh_loop(self):
        """Refresh token every 45 minutes."""
        async def _loop():
            while True:
                await asyncio.sleep(45 * 60)
                print("[DB] Refreshing OAuth token...")
                await self.refresh_token()

        self._refresh_task = asyncio.create_task(_loop())

    async def stop(self):
        if self._refresh_task:
            self._refresh_task.cancel()
        if self._pool:
            await self._pool.close()

    async def fetch(self, sql: str, *args) -> list[dict]:
        """Execute query and return list of dicts."""
        if self._demo_mode:
            return []
        pool = await self.get_pool()
        if not pool:
            return []
        try:
            async with pool.acquire() as conn:
                rows = await conn.fetch(sql, *args)
                return [dict(r) for r in rows]
        except Exception as e:
            print(f"[DB] Query error: {e}")
            return []

    async def fetchrow(self, sql: str, *args) -> Optional[dict]:
        """Execute query and return single row as dict."""
        if self._demo_mode:
            return None
        pool = await self.get_pool()
        if not pool:
            return None
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(sql, *args)
                return dict(row) if row else None
        except Exception as e:
            print(f"[DB] Query error: {e}")
            return None

    async def execute(self, sql: str, *args) -> str:
        """Execute a statement."""
        if self._demo_mode:
            return "DEMO"
        pool = await self.get_pool()
        if not pool:
            return "NO_POOL"
        try:
            async with pool.acquire() as conn:
                return await conn.execute(sql, *args)
        except Exception as e:
            print(f"[DB] Execute error: {e}")
            return f"ERROR: {e}"

    async def fetchval(self, sql: str, *args) -> Any:
        """Execute query and return single value."""
        if self._demo_mode:
            return None
        pool = await self.get_pool()
        if not pool:
            return None
        try:
            async with pool.acquire() as conn:
                return await conn.fetchval(sql, *args)
        except Exception as e:
            print(f"[DB] Fetchval error: {e}")
            return None


db = DatabasePool()
