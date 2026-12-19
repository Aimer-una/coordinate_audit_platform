"""申报材料文件存储的上传/下载/删除都走这里。

由 STORAGE_BACKEND 决定实际存到哪里：
- rustfs（默认）：S3 兼容对象存储，客户端沿用 minio-py
- local：本地磁盘，单机部署（如课堂演示）用，不需要额外服务

数据库的 Attachment.file_path 存的是 key（如 attachments/3/xxxx.pdf），
两种方式共用同一个 key，切换后端不需要改表。

阻塞 IO，调用方（service/路由层）用 run_in_threadpool 或 BackgroundTasks 包一层，
不阻塞事件循环。
"""

import io
import logging
from pathlib import Path

from minio import Minio
from minio.error import S3Error

from app.core.config import settings
from app.core.exceptions import NotFoundError

logger = logging.getLogger(__name__)

_client: Minio | None = None


# ---------- RustFS（S3 兼容）----------

def get_client() -> Minio:
    """懒加载 rustfs 客户端（进程内单例）"""
    global _client
    if _client is None:
        _client = Minio(
            settings.rustfs.endpoint,
            access_key=settings.rustfs.access_key,
            secret_key=settings.rustfs.secret_key,
            secure=settings.rustfs.secure,
        )
    return _client


def _rustfs_ensure_bucket() -> None:
    """确保桶存在，不存在则创建（应用启动时调用一次）"""
    client = get_client()
    bucket = settings.rustfs.bucket
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
        logger.info("已创建 rustfs 桶：%s", bucket)
    else:
        logger.info("rustfs 桶已存在：%s", bucket)


def _rustfs_put(key: str, data: bytes, content_type: str) -> None:
    client = get_client()
    client.put_object(
        settings.rustfs.bucket, key, io.BytesIO(data), length=len(data), content_type=content_type
    )


def _rustfs_get(key: str) -> bytes:
    """文件都在大小上限内，一次性读入内存"""
    response = get_client().get_object(settings.rustfs.bucket, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def _rustfs_remove(key: str) -> None:
    """对象本来就不存在时忽略（幂等）"""
    try:
        get_client().remove_object(settings.rustfs.bucket, key)
    except S3Error as e:
        if e.code != "NoSuchKey":
            raise
        logger.warning("删除对象 %s 时不存在（已忽略）", key)


# ---------- 本地磁盘 ----------

def _local_path(key: str) -> Path:
    """把 key 换算成根目录下的路径，并确认没有跳出根目录"""
    root = settings.storage.dir.resolve()
    path = (root / key).resolve()
    if not path.is_relative_to(root):
        raise NotFoundError("文件不存在")
    return path


def _local_ensure_bucket() -> None:
    settings.storage.dir.mkdir(parents=True, exist_ok=True)


def _local_put(key: str, data: bytes, content_type: str) -> None:
    path = _local_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _local_get(key: str) -> bytes:
    try:
        return _local_path(key).read_bytes()
    except FileNotFoundError:
        raise NotFoundError("文件不存在（可能存放在另一种存储方式中，请检查 STORAGE_BACKEND 配置）") from None


def _local_remove(key: str) -> None:
    try:
        _local_path(key).unlink()
    except FileNotFoundError:
        logger.warning("删除文件 %s 时不存在（已忽略）", key)


# ---------- 对外接口：按配置转发 ----------

_is_local = settings.storage.backend == "local"

ensure_bucket = _local_ensure_bucket if _is_local else _rustfs_ensure_bucket
put_object = _local_put if _is_local else _rustfs_put
get_object_bytes = _local_get if _is_local else _rustfs_get
remove_object = _local_remove if _is_local else _rustfs_remove
