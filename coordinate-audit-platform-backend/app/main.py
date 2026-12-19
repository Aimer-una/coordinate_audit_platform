import logging
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.core import storage
from app.core.config import settings
from app.core.exceptions import ApplicationError
from app.modules.apply_team.router import router as team_router
from app.modules.message.router import router as message_router
from app.modules.competition.router import router as competition_router
from app.modules.sys_roster.router import router as roster_router
from app.modules.sys_user.router import router as user_router
from app.modules.sys_user.service import bootstrap_admin

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时确保存在管理员账号（开发环境引导逻辑，详见 sys_user/service.py）
    await bootstrap_admin()
    # 确保存储就绪（RustFS：确保桶存在，连不上不阻塞启动，只在上传时报错；local：建好目录）
    try:
        # 把同步run_in_threadpool的阻塞函数放到线程池里执行，避免卡住 FastAPI 的主事件循环（Event Loop）
        await run_in_threadpool(storage.ensure_bucket)
        logger.info("申报材料存储：%s", settings.storage.backend)
    except Exception as exc:  # noqa: BLE001 - 启动时存储不可用只警告，应用照常起来
        logger.warning("RustFS 连接失败（%s），文件上传将不可用；请检查 RUSTFS_ 配置和 RustFS 服务", exc)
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
app.include_router(message_router)

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",  # uvicorn 这里要的是 import 字符串，不能传应用名称
        host=settings.app.host,
        port=settings.app.port,
        reload=settings.app.debug,  # debug 模式顺带开启代码热重载
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )
