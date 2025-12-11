"""Database service used only by the Slack sync DAG.

This version intentionally does **not** depend on the embedding service or
sentence-transformers. It is responsible only for:

- Connecting to the same Supabase Postgres instance as the main app.
- Saving Slack channels and messages (without computing embeddings).
- Reading/writing simple settings (e.g. `slack_sync_state`).

The main application continues to use `backend.services.db_service.DatabaseService`,
which still performs embedding computation for Slack messages. This file is
for DAG ingestion only.
"""

from __future__ import annotations

import json
import ssl
from contextlib import asynccontextmanager
from typing import Any

import asyncpg

from backend.config import settings


class DagDatabaseService:
    """Minimal database service for the Slack sync DAG (no embeddings)."""

    def __init__(self) -> None:
        self.host = settings.POSTGRES_HOST
        self.port = settings.POSTGRES_PORT
        self.database = settings.POSTGRES_DB
        self.user = settings.POSTGRES_USER
        self.password = settings.POSTGRES_PASSWORD
        self._pool: asyncpg.Pool | None = None

    async def init_pool(self) -> None:
        """Initialize asyncpg connection pool (with SSL for cloud Postgres)."""
        if self._pool is not None:
            return

        ssl_arg = None
        if self.host not in {"localhost", "127.0.0.1"}:
            # Same permissive SSL context as the main db_service, suitable for
            # managed Postgres services like Supabase.
            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
            ssl_arg = ssl_context

        self._pool = await asyncpg.create_pool(
            host=self.host,
            port=self.port,
            database=self.database,
            user=self.user,
            password=self.password,
            min_size=1,
            max_size=5,
            ssl=ssl_arg,
        )

    async def close_pool(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @asynccontextmanager
    async def get_connection(self) -> asyncpg.Connection:
        if self._pool is None:
            await self.init_pool()
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            yield conn

    # ============ Slack channel/message operations (no embeddings) ============

    async def save_slack_channels(self, channels: list[dict]) -> None:
        """Upsert Slack channel metadata into `slack_channels` table."""
        async with self.get_connection() as conn:
            for ch in channels:
                channel_id = ch.get("id")
                name = ch.get("name")
                is_private = bool(ch.get("is_private")) if ch.get("is_private") is not None else None
                if not channel_id:
                    continue

                await conn.execute(
                    """
                    INSERT INTO slack_channels (channel_id, name, is_private, updated_at)
                    VALUES ($1, $2, $3, CURRENT_TIMESTAMP)
                    ON CONFLICT (channel_id) DO UPDATE SET
                        name = EXCLUDED.name,
                        is_private = EXCLUDED.is_private,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    channel_id,
                    name,
                    is_private,
                )

    async def save_slack_messages_raw(self, channel_id: str, messages: list[dict]) -> None:
        """Insert/update Slack messages without computing embeddings.

        This mirrors the logic of `DatabaseService.save_slack_messages` but
        skips any calls to the embedding service. The `embedding` column is
        left NULL.
        """
        async with self.get_connection() as conn:
            for m in messages:
                ts = m.get("ts") or m.get("message_ts")
                text = m.get("text") or ""
                user_id = m.get("user") or m.get("user_id")
                thread_ts = m.get("thread_ts")
                if not ts:
                    continue

                # Deleted messages often appear with empty or tombstone text; keep
                # them in the cache but mark them as deleted.
                is_deleted = False
                subtype = (m.get("subtype") or "").lower()
                tombstone_text = text.strip().lower()
                if subtype in {"message_deleted", "tombstone"} or tombstone_text in {"this message was deleted.", ""}:
                    is_deleted = True

                edited_at = None
                edited = m.get("edited") or {}
                if isinstance(edited, dict) and edited.get("ts"):
                    # Store edited_at as a string timestamp; Postgres will cast
                    edited_at = edited.get("ts")

                reactions = m.get("reactions")
                files = m.get("files")

                # For DAG ingestion we do not compute embeddings; leave embedding as NULL.
                embedding_value = None

                # Ensure JSON-serializable payloads for JSONB columns. Supabase's
                # asyncpg driver expects string values when we cast parameters
                # with ::jsonb, so we pre-encode here.
                reactions_json = json.dumps(reactions, default=str) if reactions is not None else None
                files_json = json.dumps(files, default=str) if files is not None else None
                raw_json = json.dumps(m, default=str)

                await conn.execute(
                    """
                    INSERT INTO slack_messages (channel_id, message_ts, user_id, text, thread_ts, embedding,
                                                is_deleted, edited_at, reactions, files, raw, updated_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb, $10::jsonb, $11::jsonb, CURRENT_TIMESTAMP)
                    ON CONFLICT (channel_id, message_ts) DO UPDATE SET
                        text = EXCLUDED.text,
                        user_id = EXCLUDED.user_id,
                        thread_ts = EXCLUDED.thread_ts,
                        embedding = COALESCE(EXCLUDED.embedding, slack_messages.embedding),
                        is_deleted = EXCLUDED.is_deleted,
                        edited_at = EXCLUDED.edited_at,
                        reactions = EXCLUDED.reactions,
                        files = EXCLUDED.files,
                        raw = EXCLUDED.raw,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    channel_id,
                    ts,
                    user_id,
                    text,
                    thread_ts,
                    embedding_value,
                    is_deleted,
                    edited_at,
                    reactions_json,
                    files_json,
                    raw_json,
                )

    # ============ Settings (used for slack_sync_state) ============

    async def get_setting(self, key: str) -> Any:
        async with self.get_connection() as conn:
            row = await conn.fetchrow("SELECT value FROM settings WHERE key = $1", key)
            return row["value"] if row else None

    async def set_setting(self, key: str, value: Any) -> None:
        async with self.get_connection() as conn:
            # Store settings as JSONB, but always send a JSON string to the
            # database driver to avoid type issues on some environments.
            value_json = json.dumps(value, default=str) if value is not None else None

            await conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES ($1, $2::jsonb, CURRENT_TIMESTAMP)
                ON CONFLICT (key) DO UPDATE SET
                    value = EXCLUDED.value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                key,
                value_json,
            )


# Singleton accessor for DAG usage
_dag_db_service: DagDatabaseService | None = None


def get_db_service() -> DagDatabaseService:
    global _dag_db_service
    if _dag_db_service is None:
        _dag_db_service = DagDatabaseService()
    return _dag_db_service
