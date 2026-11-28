import logging

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import create_access_token, hash_secret, verify_secret
from app.modules.sys_user import repository
from app.modules.sys_user.models import SysUser
from app.modules.sys_user.schemas import LoginRequest, LoginResponse, UserInfo

logger = logging.getLogger(__name__)


async def login(db: AsyncSession, req: LoginRequest) -> LoginResponse:
    """账号密码登录：校验通过后签发 JWT"""
    user = await repository.get_by_username(db, req.username)
    # 用户不存在和密码错误返回同一个提示，避免向外界暴露“该账号是否存在”
    if user is None or not verify_secret(req.password, user.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "用户名或密码错误")
    if user.status != 1:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号已被禁用，请联系管理员")
    return LoginResponse(
        access_token=create_access_token(user.id, user.role),
        user=UserInfo.model_validate(user),
    )


async def bootstrap_admin() -> None:
    """启动时如果没有管理员账号，按配置自动创建一个（开发环境引导用）"""
    async with SessionLocal() as db:
        if await repository.count_by_role(db, "admin") > 0:
            return
        admin = SysUser(
            username=settings.bootstrap_admin.username,
            password=hash_secret(settings.bootstrap_admin.password),
            real_name="系统管理员",
            role="admin",
            status=1,
        )
        await repository.add(db, admin)
        logger.warning(
            "已创建默认管理员账号 %s（密码取自 BOOTSTRAP_ADMIN_PASSWORD 配置，生产环境请务必修改）",
            admin.username,
        )
