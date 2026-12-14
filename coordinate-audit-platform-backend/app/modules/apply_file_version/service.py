"""申报材料的公共常量。上传、下载都在 apply_team/service.py 里实现（/api/teams/... 接口）。"""

# 允许的上传扩展名 -> (file_type 标签, Content-Type)
ALLOWED_EXTS = {
    ".pdf": ("pdf", "application/pdf"),
    ".doc": ("doc", "application/msword"),
    ".docx": ("doc", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".png": ("image", "image/png"),
}
