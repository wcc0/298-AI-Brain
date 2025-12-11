"""Settings router - Global configuration."""
from fastapi import APIRouter
from pydantic import BaseModel
from backend.services.db_service import get_db_service
from backend.services.slack_service import get_slack_service

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsUpdate(BaseModel):
    """Settings update request."""
    default_model: str | None = None
    slack_bot_token: str | None = None


@router.get("")
async def get_settings():
    """Get current settings."""
    db = get_db_service()
    slack = get_slack_service()
    
    settings = {
        "slack_connected": slack.is_connected,
        "slack_status": await slack.health_check(),
    }
    
    # Get stored settings
    stored = await db.get_setting("app_settings")
    if stored:
        settings.update(stored)
    
    return settings


@router.post("")
async def update_settings(update: SettingsUpdate):
    """Update settings."""
    db = get_db_service()
    
    current = await db.get_setting("app_settings") or {}
    
    if update.default_model:
        current["default_model"] = update.default_model
    
    if update.slack_bot_token:
        slack = get_slack_service()
        slack.set_bot_token(update.slack_bot_token)
        current["slack_configured"] = True
    
    await db.set_setting("app_settings", current)
    
    return {"status": "updated", "settings": current}


@router.delete("/slack")
async def disconnect_slack():
    """Disconnect from Slack."""
    slack = get_slack_service()
    slack._bot_token = None
    
    db = get_db_service()
    settings = await db.get_setting("app_settings") or {}
    settings["slack_configured"] = False
    await db.set_setting("app_settings", settings)
    
    return {"status": "disconnected"}
