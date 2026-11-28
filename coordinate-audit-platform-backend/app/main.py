import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.exceptions import ApplicationError
from app.modules.apply_team.router import router as team_router
from app.modules.competition.router import router as competition_router
from app.modules.sys_roster.router import router as roster_router
from app.modules.sys_user.router import router as user_router
from app.modules.sys_user.service import bootstrap_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时确保存在管理员账号（开发环境引导逻辑，详见 sys_user/service.py）
    await bootstrap_admin()
    yield


app = FastAPI(title=settings.app.name, lifespan=lifespan)


@app.exception_handler(ApplicationError)
async def application_error_handler(request: Request, exc: ApplicationError) -> JSONResponse:
    """业务异常统一转成 JSON 响应。
    未登录访问 → 响应是 401 + 响应头 www-authenticate: Bearer （curl/浏览器/工具能据此知道该用 Token 认证）
    """
    headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
        headers=headers,
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors.origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(user_router)
app.include_router(roster_router)
app.include_router(competition_router)
app.include_router(team_router)

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",  # uvicorn 这里要的是 import 字符串，不能传应用名称
        host=settings.app.host,
        port=settings.app.port,
        reload=settings.app.debug,  # debug 模式顺带开启代码热重载
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )
