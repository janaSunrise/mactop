import asyncio

from .app import main
from .logger import get_logger

log = get_logger(__name__)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Exiting...")
