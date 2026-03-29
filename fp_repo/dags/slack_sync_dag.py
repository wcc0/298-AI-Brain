"""Airflow DAG for syncing Slack data into Postgres.

This DAG performs an initial full history sync on first run, then
idempotent incremental syncs every 3 hours. Incremental syncs rescan
recent history with a lookback window so that edits, deletions,
reactions, and new replies to old messages are captured.

It can also be run as a standalone script:

    python dags/slack_sync_dag.py --full

which is useful for local development outside Airflow.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
from datetime import datetime, timedelta

try:  # Airflow may not be available in all environments
    from airflow import DAG
    from airflow.operators.python import PythonOperator
except Exception:  # pragma: no cover - allow standalone usage
    DAG = None  # type: ignore
    PythonOperator = None  # type: ignore

from backend.dag_services.slack_service_dag import get_slack_service as get_dag_slack_service
from backend.dag_services.db_service_dag import get_db_service as get_dag_db_service

# How far back incremental syncs should look (in hours). This is longer
# than the DAG schedule (3h) so we repeatedly rescan a recent window to
# catch edits/deletes/reactions on previously synced messages.
INCREMENTAL_LOOKBACK_HOURS = 24

# Batch size per Slack API call
BATCH_SIZE = 500


async def _full_sync_slack() -> dict:
    """Full history sync for all accessible channels.

    For each channel we page backwards using conversations.history with
    the "latest" parameter, inserting/upserting messages into
    slack_messages. This is idempotent due to the ON CONFLICT logic in
    DatabaseService.save_slack_messages.
    """
    slack = get_dag_slack_service()
    db = get_dag_db_service()

    status = await slack.health_check()
    if status.get("status") != "connected":
        logging.warning("Slack not connected; skipping full sync")
        return {"status": "skipped", "reason": "slack_not_connected"}

    channels = await slack.get_channels()
    await db.save_slack_channels(channels)

    total_messages = 0
    for ch in channels:
        channel_id = ch.get("id")
        name = ch.get("name")
        if not channel_id:
            continue

        logging.info("[full] syncing channel %s (%s)", name, channel_id)
        latest: str | None = None

        while True:
            msgs = await slack.get_messages(
                channel_id=channel_id,
                limit=BATCH_SIZE,
                oldest=None,
                latest=latest,
            )
            if not msgs:
                break

            # For DAG ingestion we only persist raw Slack data; embeddings are
            # handled by the main application where needed.
            await db.save_slack_messages_raw(channel_id, msgs)
            total_messages += len(msgs)

            # Slack returns messages in reverse chronological order; the
            # last element is the oldest in this batch. Use its ts as
            # the next "latest" to page further back in history.
            last_ts = msgs[-1].get("ts")
            if not last_ts or len(msgs) < BATCH_SIZE:
                break
            latest = last_ts

    # Record sync state for the Slack tab / settings view
    state = {
        "last_full_sync": datetime.utcnow().isoformat() + "Z",
        "last_run_mode": "full",
        "incremental_lookback_hours": INCREMENTAL_LOOKBACK_HOURS,
        "total_messages": total_messages,
    }
    await db.set_setting("slack_sync_state", state)
    logging.info("[full] Slack sync complete: %s", state)
    return state


async def _incremental_sync_slack() -> dict:
    """Incremental sync for recent Slack history.

    We rescan a lookback window for each channel and upsert messages.
    This makes the operation idempotent and lets us reflect edits,
    deletions, reactions, and new replies within the window.
    """
    slack = get_dag_slack_service()
    db = get_dag_db_service()

    status = await slack.health_check()
    if status.get("status") != "connected":
        logging.warning("Slack not connected; skipping incremental sync")
        return {"status": "skipped", "reason": "slack_not_connected"}

    channels = await slack.get_channels()
    await db.save_slack_channels(channels)

    now = time.time()
    oldest_ts = now - INCREMENTAL_LOOKBACK_HOURS * 3600
    oldest_str = f"{oldest_ts:.6f}"

    total_messages = 0
    for ch in channels:
        channel_id = ch.get("id")
        name = ch.get("name")
        if not channel_id:
            continue

        logging.info(
            "[incremental] syncing channel %s (%s) from oldest=%s",
            name,
            channel_id,
            oldest_str,
        )

        latest: str | None = None
        while True:
            msgs = await slack.get_messages(
                channel_id=channel_id,
                limit=BATCH_SIZE,
                oldest=oldest_str,
                latest=latest,
            )
            if not msgs:
                break

            # For DAG ingestion we only persist raw Slack data; embeddings are
            # handled by the main application where needed.
            await db.save_slack_messages_raw(channel_id, msgs)
            total_messages += len(msgs)

            last_ts = msgs[-1].get("ts")
            if not last_ts or len(msgs) < BATCH_SIZE:
                break
            latest = last_ts

    # Merge with any existing state.
    # Note: older deployments may have stored this as a JSON string instead
    # of a dict, so we normalise here to avoid "str is not a mapping".
    prev_raw = await db.get_setting("slack_sync_state")
    prev_state: dict = {}
    if isinstance(prev_raw, dict):
        prev_state = prev_raw
    elif isinstance(prev_raw, str):
        try:
            loaded = json.loads(prev_raw)
            if isinstance(loaded, dict):
                prev_state = loaded
        except Exception:
            prev_state = {}

    state = {
        **prev_state,
        "last_incremental_sync": datetime.utcnow().isoformat() + "Z",
        "last_run_mode": "incremental",
        "incremental_lookback_hours": INCREMENTAL_LOOKBACK_HOURS,
        "last_incremental_message_count": total_messages,
    }
    await db.set_setting("slack_sync_state", state)
    logging.info("[incremental] Slack sync complete: %s", state)
    return state


def sync_slack(full: bool | None = None) -> None:
    """Entry point for Airflow and CLI.

    If no previous sync state exists, we default to a full sync.
    Otherwise we run an incremental sync. Callers can override this
    behavior by passing full=True/False explicitly (used by CLI).
    """

    async def _run() -> None:
        db = get_dag_db_service()
        state = await db.get_setting("slack_sync_state")
        is_first_run = state is None

        do_full = full if full is not None else is_first_run

        if do_full:
            await _full_sync_slack()
        else:
            await _incremental_sync_slack()

    asyncio.run(_run())


# ================== Airflow DAG definition ==================

if DAG is not None:  # Only define DAG when Airflow is installed
    default_args = {
        "owner": "airflow",
        "depends_on_past": False,
        "retries": 1,
        "retry_delay": timedelta(minutes=5),
    }

    dag = DAG(
        dag_id="slack_sync_dag",
        default_args=default_args,
        description="Sync Slack workspace data into Postgres for the AI Workforce Assistant",
        schedule_interval=None,  # manual trigger only
        start_date=datetime(2025, 1, 1),
        catchup=False,
    )

    def _airflow_sync_slack(**context):  # pragma: no cover - executed by Airflow
        sync_slack(full=None)

    sync_task = PythonOperator(
        task_id="sync_slack",
        python_callable=_airflow_sync_slack,
        dag=dag,
    )


# ================== CLI entrypoint ==================

if __name__ == "__main__":  # pragma: no cover
    parser = argparse.ArgumentParser(description="Slack sync runner")
    parser.add_argument("--full", action="store_true", help="Run a full history sync")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    sync_slack(full=args.full)
