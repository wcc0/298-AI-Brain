"""Database Service - PostgreSQL + pgvector for RAG.
Handles storing and searching meetings, messages, and embeddings.
"""
from __future__ import annotations

import json
import ssl
import asyncpg
from typing import Any
from functools import lru_cache
from contextlib import asynccontextmanager

from backend.config import settings

# Lazy import to avoid loading sentence_transformers at startup
_embedding_service = None

def _get_embedding_service():
    """Get embedding service lazily."""
    global _embedding_service
    if _embedding_service is None:
        from backend.services.embedding_service import get_embedding_service
        _embedding_service = get_embedding_service()
    return _embedding_service


def _embedding_to_pgvector(embedding: list[float] | None) -> str | None:
    """Convert Python list to PostgreSQL vector string format."""
    if embedding is None:
        return None
    # Format: '[1.0,2.0,3.0]' - PostgreSQL vector accepts this string format
    return "[" + ",".join(str(x) for x in embedding) + "]"


class DatabaseService:
    """Service for PostgreSQL + pgvector operations."""
    
    def __init__(self):
        self.host = settings.POSTGRES_HOST
        self.port = settings.POSTGRES_PORT
        self.database = settings.POSTGRES_DB
        self.user = settings.POSTGRES_USER
        self.password = settings.POSTGRES_PASSWORD
        self._pool: asyncpg.Pool | None = None
    
    async def init_pool(self):
        """Initialize connection pool."""
        if self._pool is None:
            # Supabase and most cloud Postgres providers require SSL.
            # For local development (localhost/127.0.0.1) we keep SSL disabled
            # to match the default local Postgres configuration.
            ssl_arg = None
            if self.host not in {"localhost", "127.0.0.1"}:
                # Use a permissive SSL context to avoid local CA / MITM issues
                # when connecting to managed Postgres services like Supabase.
                # NOTE: This disables certificate verification and hostname
                # checks. For strict production security, replace this with a
                # properly configured SSL context that trusts your CA.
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
                min_size=2,
                max_size=10,
                ssl=ssl_arg,
            )
    
    async def close_pool(self):
        """Close connection pool."""
        if self._pool:
            await self._pool.close()
            self._pool = None
    
    @asynccontextmanager
    async def get_connection(self):
        """Get a connection from the pool."""
        if self._pool is None:
            await self.init_pool()
        async with self._pool.acquire() as conn:
            yield conn
    
    async def setup_schema(self):
        """Create tables and enable pgvector.

        The embedding dimension is taken from the configured
        sentence-transformers model so it always matches whatever
        model is actually used by EmbeddingService.
        """
        # Determine embedding dimension dynamically
        emb_service = _get_embedding_service()
        emb_dim = await emb_service.get_dimension()

        async with self.get_connection() as conn:
            # Enable pgvector extension
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            
            # Meetings table
            await conn.execute(f"""
                CREATE TABLE IF NOT EXISTS meetings (
                    id SERIAL PRIMARY KEY,
                    meeting_id VARCHAR(255) UNIQUE NOT NULL,
                    title VARCHAR(500),
                    project VARCHAR(100),
                    transcript TEXT,
                    summary TEXT,
                    action_items JSONB,
                    embedding vector({emb_dim}),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Ensure project column exists on older schemas
            await conn.execute("""
                ALTER TABLE meetings
                ADD COLUMN IF NOT EXISTS project VARCHAR(100)
            """)
            
            # Meeting chunks for RAG (chunked transcript with embeddings)
            await conn.execute(f"""
                CREATE TABLE IF NOT EXISTS meeting_chunks (
                    id SERIAL PRIMARY KEY,
                    meeting_id VARCHAR(255) REFERENCES meetings(meeting_id),
                    chunk_index INTEGER,
                    content TEXT NOT NULL,
                    embedding vector({emb_dim}),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            await conn.execute(f"""
                CREATE TABLE IF NOT EXISTS slack_messages (
                    id SERIAL PRIMARY KEY,
                    channel_id VARCHAR(50),
                    message_ts VARCHAR(50),
                    user_id VARCHAR(50),
                    text TEXT,
                    thread_ts VARCHAR(50),
                    embedding vector({emb_dim}),
                    is_deleted BOOLEAN DEFAULT FALSE,
                    edited_at TIMESTAMP,
                    reactions JSONB,
                    files JSONB,
                    raw JSONB,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(channel_id, message_ts)
                )
            """)

            # Backwards-compatible column additions for existing deployments
            await conn.execute("""
                ALTER TABLE slack_messages
                ADD COLUMN IF NOT EXISTS is_deleted BOOLEAN DEFAULT FALSE
            """)
            await conn.execute("""
                ALTER TABLE slack_messages
                ADD COLUMN IF NOT EXISTS edited_at TIMESTAMP
            """)
            await conn.execute("""
                ALTER TABLE slack_messages
                ADD COLUMN IF NOT EXISTS reactions JSONB
            """)
            await conn.execute("""
                ALTER TABLE slack_messages
                ADD COLUMN IF NOT EXISTS files JSONB
            """)
            await conn.execute("""
                ALTER TABLE slack_messages
                ADD COLUMN IF NOT EXISTS raw JSONB
            """)
            await conn.execute("""
                ALTER TABLE slack_messages
                ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            """)

            await conn.execute("""
                CREATE TABLE IF NOT EXISTS slack_channels (
                    id SERIAL PRIMARY KEY,
                    channel_id VARCHAR(50) UNIQUE NOT NULL,
                    name TEXT,
                    is_private BOOLEAN,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Action items extracted from meetings
            await conn.execute(f"""
                CREATE TABLE IF NOT EXISTS action_items (
                    id SERIAL PRIMARY KEY,
                    meeting_id VARCHAR(255) REFERENCES meetings(meeting_id),
                    task TEXT NOT NULL,
                    owner VARCHAR(255),
                    deadline VARCHAR(100),
                    priority VARCHAR(20),
                    status VARCHAR(20) DEFAULT 'pending',
                    embedding vector({emb_dim}),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Settings/config storage
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key VARCHAR(100) PRIMARY KEY,
                    value JSONB,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create vector indexes for similarity search
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_meeting_chunks_embedding 
                ON meeting_chunks USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 100)
            """)
            
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_slack_messages_embedding 
                ON slack_messages USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 100)
            """)

            await conn.execute("""
                CREATE TABLE IF NOT EXISTS chat_conversations (
                    id SERIAL PRIMARY KEY,
                    conversation_id VARCHAR(255) UNIQUE NOT NULL,
                    title VARCHAR(255),
                    last_message_snippet TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            await conn.execute("""
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id SERIAL PRIMARY KEY,
                    conversation_id VARCHAR(255) REFERENCES chat_conversations(conversation_id) ON DELETE CASCADE,
                    role VARCHAR(20) NOT NULL,
                    content TEXT NOT NULL,
                    tool_calls JSONB,
                    sources JSONB,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_chat_messages_conversation_created
                ON chat_messages (conversation_id, created_at)
            """)
    
    # ============ Meeting Operations ============
    
    async def save_meeting(
        self,
        meeting_id: str,
        title: str,
        transcript: str,
        project: str | None = None,
        summary: str | None = None,
        action_items: Any | None = None,
        embedding: list[float] | None = None,
    ) -> int:
        """Save a meeting to the database."""
        # Convert embedding to pgvector string format
        embedding_str = _embedding_to_pgvector(embedding)
        # Convert action_items list to JSON string for storage
        action_items_json = json.dumps(action_items) if action_items else None
        
        async with self.get_connection() as conn:
            result = await conn.fetchval("""
                INSERT INTO meetings (meeting_id, title, project, transcript, summary, action_items, embedding)
                VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7::vector)
                ON CONFLICT (meeting_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    project = COALESCE(EXCLUDED.project, meetings.project),
                    transcript = EXCLUDED.transcript,
                    summary = COALESCE(EXCLUDED.summary, meetings.summary),
                    action_items = COALESCE(EXCLUDED.action_items, meetings.action_items),
                    embedding = COALESCE(EXCLUDED.embedding, meetings.embedding),
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
            """, meeting_id, title, project, transcript, summary,
               action_items_json,
               embedding_str)
            return result
    
    async def get_meeting(self, meeting_id: str) -> dict | None:
        """Get a meeting by ID."""
        async with self.get_connection() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM meetings WHERE meeting_id = $1", meeting_id
            )
            return dict(row) if row else None
    
    async def get_all_meetings(self, limit: int = 50) -> list[dict]:
        """Get all meetings."""
        async with self.get_connection() as conn:
            rows = await conn.fetch(
                "SELECT * FROM meetings ORDER BY created_at DESC LIMIT $1", limit
            )
            return [dict(row) for row in rows]

    async def delete_meeting(self, meeting_id: str) -> None:
        """Delete a meeting and its related chunks/action items."""
        async with self.get_connection() as conn:
            await conn.execute(
                "DELETE FROM meeting_chunks WHERE meeting_id = $1",
                meeting_id,
            )
            await conn.execute(
                "DELETE FROM action_items WHERE meeting_id = $1",
                meeting_id,
            )
            await conn.execute(
                "DELETE FROM meetings WHERE meeting_id = $1",
                meeting_id,
            )

    async def update_meeting_title(self, meeting_id: str, title: str) -> None:
        """Update the title of an existing meeting."""
        async with self.get_connection() as conn:
            await conn.execute(
                "UPDATE meetings SET title = $2, updated_at = CURRENT_TIMESTAMP WHERE meeting_id = $1",
                meeting_id,
                title,
            )
    
    async def save_meeting_chunks(
        self,
        meeting_id: str,
        chunks: list[tuple[str, list[float]]],  # (content, embedding)
    ):
        """Save chunked meeting content with embeddings."""
        async with self.get_connection() as conn:
            # Delete existing chunks
            await conn.execute(
                "DELETE FROM meeting_chunks WHERE meeting_id = $1", meeting_id
            )
            # Insert new chunks
            for idx, (content, embedding) in enumerate(chunks):
                # Convert embedding list to pgvector string format
                embedding_str = _embedding_to_pgvector(embedding)
                await conn.execute("""
                    INSERT INTO meeting_chunks (meeting_id, chunk_index, content, embedding)
                    VALUES ($1, $2, $3, $4::vector)
                """, meeting_id, idx, content, embedding_str)
    
    # ============ Vector Search ============
    
    async def search_meetings(
        self,
        query_embedding: list[float],
        limit: int = 5,
    ) -> list[dict]:
        """Search meetings by embedding similarity."""
        embedding_str = _embedding_to_pgvector(query_embedding)
        async with self.get_connection() as conn:
            rows = await conn.fetch("""
                SELECT 
                    meeting_id, title, transcript, summary,
                    1 - (embedding <=> $1::vector) as similarity
                FROM meetings
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> $1::vector
                LIMIT $2
            """, embedding_str, limit)
            return [dict(row) for row in rows]

    async def save_slack_channels(self, channels: list[dict]) -> None:
        async with self.get_connection() as conn:
            for c in channels:
                channel_id = c.get("id")
                name = c.get("name")
                is_private = bool(c.get("is_private")) if c.get("is_private") is not None else None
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

    async def save_slack_messages(self, channel_id: str, messages: list[dict]) -> None:
        emb_service = _get_embedding_service()
        async with self.get_connection() as conn:
            for m in messages:
                ts = m.get("ts") or m.get("message_ts")
                text = m.get("text") or ""
                user_id = m.get("user") or m.get("user_id")
                thread_ts = m.get("thread_ts")
                if not ts or not text.strip():
                    continue
                # Deleted messages often appear with empty or tombstone text; keep them
                # in the cache but mark them as deleted.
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

                # Only compute embeddings for non-empty, non-deleted textual content
                embedding_str = None
                if text.strip() and not is_deleted:
                    embedding = await emb_service.embed(text)
                    embedding_str = _embedding_to_pgvector(embedding)
                # Ensure JSON-serializable payloads for JSONB columns. Some
                # environments (e.g. managed Postgres drivers) expect strings
                # when binding parameters that are cast with ::jsonb.
                reactions_json = json.dumps(reactions, default=str) if reactions is not None else None
                files_json = json.dumps(files, default=str) if files is not None else None
                raw_json = json.dumps(m, default=str)

                await conn.execute(
                    """
                    INSERT INTO slack_messages (channel_id, message_ts, user_id, text, thread_ts, embedding,
                                                is_deleted, edited_at, reactions, files, raw, updated_at)
                    VALUES ($1, $2, $3, $4, $5, $6::vector, $7, $8, $9::jsonb, $10::jsonb, $11::jsonb, CURRENT_TIMESTAMP)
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
                    embedding_str,
                    is_deleted,
                    edited_at,
                    reactions_json,
                    files_json,
                    raw_json,
                )

    async def get_slack_channels(self) -> list[dict]:
        async with self.get_connection() as conn:
            rows = await conn.fetch(
                "SELECT channel_id, name, is_private, created_at, updated_at FROM slack_channels ORDER BY name"
            )
            return [dict(row) for row in rows]

    async def get_slack_messages_for_channel(self, channel_id: str, limit: int = 100) -> list[dict]:
        async with self.get_connection() as conn:
            rows = await conn.fetch(
                """
                SELECT channel_id, message_ts, user_id, text, thread_ts,
                       is_deleted, edited_at, reactions, files, created_at, updated_at
                FROM slack_messages
                WHERE channel_id = $1
                ORDER BY created_at DESC
                LIMIT $2
                """,
                channel_id,
                limit,
            )
            return [dict(row) for row in rows]

    async def get_slack_thread_messages(self, channel_id: str, thread_ts: str) -> list[dict]:
        """Get all messages belonging to a specific Slack thread."""
        async with self.get_connection() as conn:
            rows = await conn.fetch(
                """
                SELECT channel_id, message_ts, user_id, text, thread_ts,
                       is_deleted, edited_at, reactions, files, created_at, updated_at
                FROM slack_messages
                WHERE channel_id = $1
                  AND (thread_ts = $2 OR message_ts = $2)
                ORDER BY created_at ASC
                """,
                channel_id,
                thread_ts,
            )
            return [dict(row) for row in rows]

    async def save_chat_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        tool_calls: Any | None = None,
        sources: Any | None = None,
        title: str | None = None,
    ) -> None:
        snippet = content[:80] if content else ""
        async with self.get_connection() as conn:
            await conn.execute("""
                INSERT INTO chat_conversations (conversation_id, title, last_message_snippet, updated_at)
                VALUES ($1, $2, $3, CURRENT_TIMESTAMP)
                ON CONFLICT (conversation_id) DO UPDATE SET
                    title = COALESCE(EXCLUDED.title, chat_conversations.title),
                    last_message_snippet = EXCLUDED.last_message_snippet,
                    updated_at = CURRENT_TIMESTAMP
            """, conversation_id, title, snippet)

            # Ensure JSON-serializable payloads for JSONB columns. Some tool
            # results may contain datetimes or other non-JSON-native types, so
            # we fall back to string representations.
            tool_calls_json = (
                json.dumps(tool_calls, default=str) if tool_calls is not None else None
            )
            sources_json = (
                json.dumps(sources, default=str) if sources is not None else None
            )

            await conn.execute("""
                INSERT INTO chat_messages (conversation_id, role, content, tool_calls, sources)
                VALUES ($1, $2, $3, $4, $5)
            """, conversation_id, role, content, tool_calls_json, sources_json)

    async def get_chat_conversations(self, limit: int = 50) -> list[dict]:
        async with self.get_connection() as conn:
            rows = await conn.fetch("""
                SELECT conversation_id, title, created_at, updated_at, last_message_snippet
                FROM chat_conversations
                ORDER BY updated_at DESC
                LIMIT $1
            """, limit)
            return [dict(row) for row in rows]

    async def get_chat_messages(self, conversation_id: str, limit: int = 200) -> list[dict]:
        async with self.get_connection() as conn:
            rows = await conn.fetch("""
                SELECT role, content, tool_calls, sources, created_at
                FROM chat_messages
                WHERE conversation_id = $1
                ORDER BY created_at ASC
                LIMIT $2
            """, conversation_id, limit)
            return [dict(row) for row in rows]

    async def rename_chat_conversation(self, conversation_id: str, title: str) -> None:
        async with self.get_connection() as conn:
            await conn.execute("""
                UPDATE chat_conversations
                SET title = $2, updated_at = CURRENT_TIMESTAMP
                WHERE conversation_id = $1
            """, conversation_id, title)

    async def delete_chat_conversation(self, conversation_id: str) -> None:
        async with self.get_connection() as conn:
            await conn.execute(
                "DELETE FROM chat_conversations WHERE conversation_id = $1",
                conversation_id,
            )
    
    async def search_meeting_chunks(
        self,
        query_embedding: list[float],
        limit: int = 10,
    ) -> list[dict]:
        """Search meeting chunks by embedding similarity."""
        embedding_str = _embedding_to_pgvector(query_embedding)
        async with self.get_connection() as conn:
            rows = await conn.fetch("""
                SELECT 
                    mc.meeting_id, mc.content, mc.chunk_index,
                    m.title as meeting_title,
                    1 - (mc.embedding <=> $1::vector) as similarity
                FROM meeting_chunks mc
                JOIN meetings m ON mc.meeting_id = m.meeting_id
                WHERE mc.embedding IS NOT NULL
                ORDER BY mc.embedding <=> $1::vector
                LIMIT $2
            """, embedding_str, limit)
            return [dict(row) for row in rows]
    
    async def search_slack_messages(
        self,
        query_embedding: list[float],
        limit: int = 10,
    ) -> list[dict]:
        """Search Slack messages by embedding similarity."""
        embedding_str = _embedding_to_pgvector(query_embedding)
        async with self.get_connection() as conn:
            rows = await conn.fetch("""
                SELECT 
                    channel_id, message_ts, user_id, text,
                    1 - (embedding <=> $1::vector) as similarity
                FROM slack_messages
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> $1::vector
                LIMIT $2
            """, embedding_str, limit)
            return [dict(row) for row in rows]
    
    async def hybrid_search(
        self,
        query_embedding: list[float],
        text_query: str,
        limit: int = 10,
    ) -> list[dict]:
        """
        Hybrid search combining vector similarity and full-text search.
        """
        embedding_str = _embedding_to_pgvector(query_embedding)
        async with self.get_connection() as conn:
            # Combine results from different tables
            rows = await conn.fetch("""
                WITH vector_results AS (
                    SELECT 
                        'meeting_chunk' as source,
                        mc.meeting_id as id,
                        mc.content as text,
                        m.title,
                        1 - (mc.embedding <=> $1::vector) as vector_score
                    FROM meeting_chunks mc
                    JOIN meetings m ON mc.meeting_id = m.meeting_id
                    WHERE mc.embedding IS NOT NULL
                    ORDER BY mc.embedding <=> $1::vector
                    LIMIT $3
                ),
                text_results AS (
                    SELECT 
                        'meeting_chunk' as source,
                        mc.meeting_id as id,
                        mc.content as text,
                        m.title,
                        ts_rank(to_tsvector('english', mc.content), plainto_tsquery('english', $2)) as text_score
                    FROM meeting_chunks mc
                    JOIN meetings m ON mc.meeting_id = m.meeting_id
                    WHERE to_tsvector('english', mc.content) @@ plainto_tsquery('english', $2)
                    LIMIT $3
                )
                SELECT DISTINCT ON (id, text) * FROM (
                    SELECT *, vector_score as score FROM vector_results
                    UNION ALL
                    SELECT *, text_score as score FROM text_results
                ) combined
                ORDER BY id, text, score DESC
                LIMIT $3
            """, embedding_str, text_query, limit)
            return [dict(row) for row in rows]
    
    # ============ Settings ============
    
    async def get_setting(self, key: str) -> Any:
        """Get a setting value."""
        async with self.get_connection() as conn:
            row = await conn.fetchrow(
                "SELECT value FROM settings WHERE key = $1", key
            )
            return row["value"] if row else None
    
    async def set_setting(self, key: str, value: Any):
        """Set a setting value."""
        async with self.get_connection() as conn:
            # Store settings as JSONB, but always send a JSON string to the
            # database driver to avoid type issues on some environments.
            value_json = json.dumps(value, default=str) if value is not None else None

            await conn.execute("""
                INSERT INTO settings (key, value, updated_at)
                VALUES ($1, $2::jsonb, CURRENT_TIMESTAMP)
                ON CONFLICT (key) DO UPDATE SET
                    value = EXCLUDED.value,
                    updated_at = CURRENT_TIMESTAMP
            """, key, value_json)
    
    # ============ Health Check ============
    
    async def health_check(self) -> dict:
        """Check database connection and pgvector."""
        try:
            async with self.get_connection() as conn:
                # Test basic query
                await conn.fetchval("SELECT 1")
                
                # Check pgvector extension
                pgvector_installed = await conn.fetchval("""
                    SELECT EXISTS(
                        SELECT 1 FROM pg_extension WHERE extname = 'vector'
                    )
                """)
                
                # Count tables
                table_count = await conn.fetchval("""
                    SELECT COUNT(*) FROM information_schema.tables 
                    WHERE table_schema = 'public'
                """)
                
                return {
                    "status": "healthy",
                    "pgvector_installed": pgvector_installed,
                    "table_count": table_count,
                }
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
            }


# Global instance
_db_service: DatabaseService | None = None


def get_db_service() -> DatabaseService:
    """Get database service instance."""
    global _db_service
    if _db_service is None:
        _db_service = DatabaseService()
    return _db_service
