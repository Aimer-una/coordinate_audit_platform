from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.modules.sys_user.models import SysUser

# 从 Authorization: Bearer <token> 里取 token；auto_error=False 让缺 token 的情况自己处理
"""
HTTPBearer作用（底层做了两件事）：
去请求头里找 Authorization 字段。
检查它的值是不是以 Bearer 开头，并自动把后面的 Token 字符串截取出来。
auto_error=False 是关键
如果不写（默认是 auto_error=True）：当用户没带 Token，或者格式写错了（比如没写 Bearer），HTTPBearer 会直接拦截请求，返回 403 Forbidden，你的业务代码根本不会被执行。

加上 auto_error=False：当用户没带 Token 时，HTTPBearer 不会报错，而是返回 None。这样请求就能继续走到你写的 get_current_user 函数里。你在函数里通过判断 credentials is None，可以自定义报错信息（比如抛出你的 UnauthorizedError，返回统一的 JSON 格式，而不是 FastAPI 默认的 403）。
"""
_bearer = HTTPBearer(auto_error=False)

# 常用的依赖别名，业务路由里直接写 db: DB、user: CurrentUser 即可
DB = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    db: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> SysUser:
    """登录鉴权依赖：解析 JWT 并查出当前用户，任何已登录角色都可用"""
    if credentials is None:
        raise UnauthorizedError("未登录或缺少凭证")
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise UnauthorizedError("登录已过期，请重新登录")
    user = await db.get(SysUser, int(payload["sub"]))
    if user is None or user.is_deleted == 1 or user.status != 1:
        raise UnauthorizedError("账号不存在或已被禁用")
    return user


CurrentUser = Annotated[SysUser, Depends(get_current_user)]


async def require_admin(user: CurrentUser) -> SysUser:
    """管理员鉴权依赖：当前用户必须是 admin 角色，否则 403"""
    if user.role != "admin":
        raise ForbiddenError("需要管理员权限")
    return user


AdminUser = Annotated[SysUser, Depends(require_admin)]
