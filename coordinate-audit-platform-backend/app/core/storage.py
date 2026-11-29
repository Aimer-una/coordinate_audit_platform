"""RustFS（S3 兼容）对象存储封装：申报材料的上传/下载/删除都走这里。

阻塞 IO，调用方（service/路由层）用 run_in_threadpool 或 BackgroundTasks 包一层，
不阻塞事件循环。将来若迁移到其他存储，只改这个文件。
"""

import io
import logging

from minio import Minio
from minio.error import S3Error

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: Minio | None = None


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


def ensure_bucket() -> None:
    """确保桶存在，不存在则创建（应用启动时调用一次）"""
    client = get_client()
    bucket = settings.rustfs.bucket
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
        logger.info("已创建 rustfs 桶：%s", bucket)
    else:
        logger.info("rustfs 桶已存在：%s", bucket)


def put_object(key: str, data: bytes, content_type: str) -> None:
    """上传一个对象（同键覆盖）"""
    client = get_client()
    client.put_object(
        settings.rustfs.bucket, key, io.BytesIO(data), length=len(data), content_type=content_type
    )


def get_object_bytes(key: str) -> bytes:
    """下载对象内容（文件都在大小上限内，一次性读入内存）"""
    response = get_client().get_object(settings.rustfs.bucket, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def remove_object(key: str) -> None:
    """删除对象；对象本来就不存在时忽略（幂等）"""
    try:
        get_client().remove_object(settings.rustfs.bucket, key)
    except S3Error as e:
        if e.code != "NoSuchKey":
            raise
        logger.warning("删除对象 %s 时不存在（已忽略）", key)
