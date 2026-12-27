from logging.config import fileConfig

from alembic import context

from app.db.session import operational_engine
from app.models.operational import OperationalBase


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

if operational_engine is None:
    raise RuntimeError(
        "Operational Database chưa được cấu hình trong .env"
    )

target_metadata = OperationalBase.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=operational_engine.url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with operational_engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
