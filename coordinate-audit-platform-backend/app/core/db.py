from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

# 异步引擎：连接 MySQL（aiomysql 驱动）
engine = create_async_engine(settings.db.url, pool_pre_ping=True)

# 会话工厂：业务代码通过 get_db 依赖拿到会话
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖：一个请求一个会话，请求结束自动关闭"""
    async with SessionLocal() as session:
        yield session
