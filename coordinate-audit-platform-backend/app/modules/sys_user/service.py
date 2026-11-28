import logging
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import create_access_token, hash_secret, verify_secret
from app.modules.sys_roster import repository as roster_repository
from app.modules.sys_user import repository
from app.modules.sys_user.models import SysUser
from app.modules.sys_user.schemas import LoginRequest, LoginResponse, RegisterRequest, UserInfo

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


async def register(db: AsyncSession, req: RegisterRequest) -> UserInfo:
    """学生/教师自助注册：名单核对 -> 姓名核对 -> 激活码校验 -> 建账号。

    角色由名单里的 user_type 决定，不接受注册表单指定，避免学生把自己注册成教师/评委。
    """
    roster = await roster_repository.get_by_user_no(db, req.user_no)
    if roster is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "学号/工号不在校内人员名单中，请联系管理员录入名单并发放激活码",
        )
    if roster.real_name != req.real_name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "姓名与名单登记信息不符，请核对后重试")
    if await repository.get_by_username(db, req.user_no):
        raise HTTPException(status.HTTP_409_CONFLICT, "该学号/工号已注册过账号，请直接登录")
    if roster.activate_code is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "该账号还没有可用的激活码，请联系管理员生成")
    if roster.activate_expire_time is None or roster.activate_expire_time < datetime.now():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "激活码已过期，请联系管理员重新生成")
    if not verify_secret(req.activate_code, roster.activate_code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "激活码不正确，请核对后重试")

    user = SysUser(
        username=req.user_no,
        password=hash_secret(req.password),
        real_name=roster.real_name,
        phone=req.phone,
        email=req.email,
        role=roster.user_type,
        academy=roster.academy,
        status=1,
    )
    user = await repository.add(db, user)
    # 激活码一次性：注册成功即清空，防止同一个码重复注册
    await roster_repository.clear_activate_code(db, roster)
    logger.info("新用户注册：%s（%s，角色 %s）", user.username, user.real_name, user.role)
    return UserInfo.model_validate(user)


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
