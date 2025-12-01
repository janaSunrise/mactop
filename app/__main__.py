import asyncio

from .app import MactopApp
from .logger import get_logger

log = get_logger(__name__)

if __name__ == "__main__":
    app = MactopApp()

    try:
        asyncio.run(app.run())
    except KeyboardInterrupt:
        log.info("Exiting...")
