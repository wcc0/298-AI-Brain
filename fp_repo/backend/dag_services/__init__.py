"""Lightweight services used only by Airflow DAGs.

These modules are intentionally decoupled from `backend.services` so that
DAGs can run in a minimal environment (no sentence-transformers, no LLM
stack) while still talking to the same Supabase Postgres and Slack
workspace.

The main application (chat, meetings, Slack tab, RAG) continues to use
`backend.services.*` and is unaffected by these DAG-specific services.
"""

from __future__ import annotations

__all__ = [
    "db_service_dag",
    "slack_service_dag",
]
