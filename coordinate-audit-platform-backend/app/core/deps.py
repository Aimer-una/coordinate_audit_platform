from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import decode_access_token
from app.modules.sys_user.models import SysUser

# 从 Authorization: Bearer <token> 里取 token；auto_error=False 让缺 token 的情况自己处理
_bearer = HTTPBearer(auto_error=False)

# 常用的依赖别名，业务路由里直接写 db: DB、user: CurrentUser 即可
DB = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    db: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> SysUser:
    """登录鉴权依赖：解析 JWT 并查出当前用户，任何已登录角色都可用"""
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "未登录或缺少凭证", {"WWW-Authenticate": "Bearer"}
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "登录已过期，请重新登录", {"WWW-Authenticate": "Bearer"}
        )
    user = await db.get(SysUser, int(payload["sub"]))
    if user is None or user.is_deleted == 1 or user.status != 1:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "账号不存在或已被禁用")
    return user


CurrentUser = Annotated[SysUser, Depends(get_current_user)]


async def require_admin(user: CurrentUser) -> SysUser:
    """管理员鉴权依赖：当前用户必须是 admin 角色，否则 403"""
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "需要管理员权限")
    return user


AdminUser = Annotated[SysUser, Depends(require_admin)]
