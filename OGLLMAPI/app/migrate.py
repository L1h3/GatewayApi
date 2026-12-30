import asyncio
import logging

from app.config import get_settings
from app.core.logging import configure_logging
from app.database import init_db


def import_models() -> None:
    import app.models.config  # noqa: F401
    import app.models.subscription  # noqa: F401
    import app.models.published_model  # noqa: F401
    import app.models.task  # noqa: F401
    import app.models.channel_cost  # noqa: F401
    import app.models.balance_adjustment  # noqa: F401
    import app.models.reconciliation_issue  # noqa: F401
    import app.models.task_error_log  # noqa: F401
    import app.models.alerting  # noqa: F401
    import app.models.feedback  # noqa: F401
    import app.models.feedback_message  # noqa: F401
    import app.models.system_notice  # noqa: F401
    import app.models.distribution  # noqa: F401
    import app.models.invitation  # noqa: F401
    import app.models.playground  # noqa: F401
    import app.models.user  # noqa: F401
    import app.models.organization  # noqa: F401
    import app.models.api_key  # noqa: F401
    import app.models.channel  # noqa: F401
    import app.models.usage  # noqa: F401
    import app.models.payment  # noqa: F401


async def run_migrations() -> None:
    settings = get_settings()
    logging.getLogger(__name__).info(
        "Running database migrations (env=%s)", settings.ENVIRONMENT
    )
    import_models()
    await init_db()
    logging.getLogger(__name__).info("Database migrations completed")


def main() -> None:
    configure_logging()
    asyncio.run(run_migrations())


if __name__ == "__main__":
    main()
