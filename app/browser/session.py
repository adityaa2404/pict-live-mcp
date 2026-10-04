import os
import json
from typing import Optional, Dict, Any
from playwright.async_api import BrowserContext
from app.utils.logger import logger

SESSION_FILE_PATH = "session.json"


class SessionManager:
    """
    Manages browser session state, cookies, and context headers.
    Because PICT Live is open and unauthenticated, this primarily manages headers and state reuse.
    """

    @staticmethod
    async def save_session(context: BrowserContext, file_path: str = SESSION_FILE_PATH) -> None:
        try:
            state = await context.storage_state()
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
            logger.info(f"Saved session storage state to {file_path}")
        except Exception as e:
            logger.error(f"Failed to save session state: {e}")

    @staticmethod
    def load_session(file_path: str = SESSION_FILE_PATH) -> Optional[Dict[str, Any]]:
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    logger.info(f"Loaded existing session state from {file_path}")
                    return json.load(f)
            except Exception as e:
                logger.error(f"Failed to read session state file: {e}")
        return None
