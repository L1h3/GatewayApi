import asyncio
import logging
import signal

from app.config import get_settings
from app.core.logging import configure_logging
from app.core.scheduler import start_scheduler, stop_scheduler


async def run() -> None:
    configure_logging()
    settings = get_settings()
    logger = logging.getLogger(__name__)
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    logger.info("Starting scheduler worker (env=%s)", settings.ENVIRONMENT)
    start_scheduler()
    try:
        await stop_event.wait()
    finally:
        logger.info("Stopping scheduler worker")
        stop_scheduler()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
