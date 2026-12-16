from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings
from app.models import Base

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    future=True,
    connect_args={"check_same_thread": False}
)

async_session_maker = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

def _migrate_columns(conn) -> None:
    """Add columns introduced after a table's first release."""
    inspector = inspect(conn)
    for table in ("cached_metadata", "cached_images", "cached_searches"):
        columns = {column["name"] for column in inspector.get_columns(table)}
        if "hit_count" not in columns:
            conn.execute(text(
                f"ALTER TABLE {table} ADD COLUMN hit_count INTEGER NOT NULL DEFAULT 0"
            ))


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_migrate_columns)
        for key in ("cache_hit_count", "cache_miss_count"):
            await conn.execute(
                text(
                    "INSERT INTO settings (key, value, updated_at) "
                    "VALUES (:key, '0', CURRENT_TIMESTAMP) "
                    "ON CONFLICT(key) DO NOTHING"
                ),
                {"key": key},
            )

async def get_db() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()