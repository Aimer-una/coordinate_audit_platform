class ApplicationError(Exception):
    """应用业务异常基类

    子类按 HTTP 状态码划分（BadRequestError / UnauthorizedError / ...），
    main.py 里的异常处理器会把它们统一转成 {"detail": ..., "code": ...} 的 JSON 响应。
    """

    status_code: int = 500                # 默认状态码
    code: str = "APPLICATION_ERROR"       # 默认异常code
    message: str = "服务器内部错误"        # 默认异常

    def __init__(self, message: str | None = None, code: str | None = None) -> None:
        """抛出时可覆盖默认的提示信息和错误码，不传就用子类定义的默认值"""
        if message is not None:
            self.message = message
        if code is not None:
            self.code = code
        super().__init__(self.message)


class BadRequestError(ApplicationError):
    """请求参数或业务条件不满足（HTTP 400）"""

    status_code = 400
    code = "BAD_REQUEST"
    message = "请求不合法"


class UnauthorizedError(ApplicationError):
    """未登录或凭证无效（HTTP 401，响应自动带 WWW-Authenticate 头）"""

    status_code = 401
    code = "UNAUTHORIZED"
    message = "未登录或登录已过期"


class ForbiddenError(ApplicationError):
    """已登录但权限不足（HTTP 403）"""

    status_code = 403
    code = "FORBIDDEN"
    message = "没有权限执行该操作"


class NotFoundError(ApplicationError):
    """资源不存在（HTTP 404）"""

    status_code = 404
    code = "NOT_FOUND"
    message = "资源不存在"


class ConflictError(ApplicationError):
    """与现有资源冲突，如学号重复添加（HTTP 409）"""

    status_code = 409
    code = "CONFLICT"
    message = "资源冲突"


class TooManyRequestsError(ApplicationError):
    """请求过于频繁，如验证码重发限频（HTTP 429）"""

    status_code = 429
    code = "TOO_MANY_REQUESTS"
    message = "请求过于频繁，请稍后再试"