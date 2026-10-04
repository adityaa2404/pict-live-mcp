import sys
from loguru import logger
from app.config.settings import settings

# Clear default handlers
logger.remove()

# Add console handler with standard log level
logger.add(
    sys.stderr,
    level=settings.log_level,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level:<8}</level> | <cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    colorize=True,
)

# Export logger instance
__all__ = ["logger"]
