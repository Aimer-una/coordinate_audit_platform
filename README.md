# 大学生竞赛协作与评审平台

高校竞赛的组队、申报、审核、评审、排名全流程管理平台。前后端分离：后端 Python + FastAPI，前端 Vue 3 + Element Plus。

## 功能

- **名单与注册**：管理员维护校内人员名单，学生凭激活码注册，支持 Excel 批量导入（部分行出错不影响其他行，可下载出错行）
- **竞赛管理**：创建、修改、关闭比赛；阶段（未开始、报名中、待评审、评审中、已结束）按时间自动变化
- **组队与申报**：站内消息邀请队友和指导老师，提交申报书和佐证材料，保留历史版本
- **审核**：指导老师通过或驳回申报，驳回须填理由
- **评审与排名**：按比赛指定评委、设置评分指标，评委逐项打分，系统按各评委总分的平均值排名，可导出 Excel

四种角色：学生、指导老师、评委、系统管理员。

## 技术栈

| 层 | 技术 |
|----|------|
| 后端 | Python 3.14、FastAPI、SQLAlchemy 2.0（异步）、Pydantic v2、PyJWT、openpyxl |
| 前端 | Vue 3、Element Plus、Vite |
| 数据库 | MySQL 8.0 |
| 文件存储 | RustFS（S3 兼容，用 minio SDK 访问），或本地磁盘（`STORAGE_BACKEND=local`） |

## 目录

```
coordinate_audit_platform/
├── coordinate-audit-platform-backend/    后端
│   ├── app/main.py                       入口
│   ├── app/modules/<模块>/               12 个业务模块，各含 router / service / repository / schemas / models
│   ├── app/core/                         配置、数据库、鉴权、异常、邮件、存储
│   ├── coordinate_audit_platform.sql     建表脚本（全部 12 张表）
│   ├── demo_seed.sql                     演示数据（可选，可重复执行）
│   ├── pyproject.toml / uv.lock          依赖
│   ├── requirements.txt                  依赖（pip 安装用，由 uv.lock 导出）
│   └── .env.example                      环境变量模板
├── coordinate-audit-platform-frontend/   前端
│   └── src/views/                        18 个页面
└── docs/                                 文档
```

## 快速开始

环境要求：Python 3.14+、uv、Node.js 20.19 或 22.12 以上、MySQL 8.0。详细步骤和常见问题见 [部署运行说明](docs/部署运行说明.md)。

1. **建库**：在 MySQL 中新建数据库 `coordinate_audit_platform`（utf8mb4），执行 `coordinate_audit_platform.sql`。
2. **配置后端**：把 `coordinate-audit-platform-backend/.env.example` 复制为 `.env`，填好数据库账号密码。
3. **启动后端**：
   ```bash
   cd coordinate-audit-platform-backend
   uv sync
   uv run python -m app.main
   ```
   服务运行在 `http://127.0.0.1:8001`，接口文档在 `http://127.0.0.1:8001/docs`。首次启动且库中没有管理员时，会自动创建管理员 `admin`（密码 `admin123456`）。
4. **导入演示数据（可选）**：后端启动过一次之后，在后端目录执行
   `mysql -u root -p coordinate_audit_platform < demo_seed.sql`。会导入 4 个老师账号、12 个学生账号（密码都是 `123456`）、6 场处于不同阶段的比赛、队伍和部分评分，账号和每场比赛能演示什么写在脚本开头的注释里。脚本可以重复执行。
5. **启动前端**：
   ```bash
   cd coordinate-audit-platform-frontend
   npm install
   npm run dev
   ```
   打开 `http://localhost:5173`。开发服务器会把 `/api` 请求转发到后端 8001 端口。

   启动前端的终端必须位于 `coordinate-audit-platform-frontend/` 目录：Vite 只在工作目录里找 `vite.config.js`，在项目根目录启动会加载不到转发配置，页面能打开但请求全部 502。

申报材料默认存到 RustFS。单机部署（例如课堂演示）不想装 RustFS 时，在后端 `.env` 里加一行 `STORAGE_BACKEND=local`，文件就存到后端目录下的 `uploads/`，其他功能完全一样。

## 文档

| 文档 | 内容 |
|------|------|
| [部署运行说明](docs/部署运行说明.md) | 环境要求、安装步骤、配置项、生产部署、常见问题 |
| [主实体增删改查分页搜索功能演示与接口文档](docs/主实体增删改查分页搜索功能演示与接口文档.md) | 比赛和名单的增删改查、分页、搜索、筛选 |
| [评审打分与排名导出操作流程及接口文档](docs/评审打分与排名导出操作流程及接口文档.md) | 指定评委、评分指标、打分、排名、导出 |
| [登录注册操作流程](docs/登录注册操作流程.md) | 激活码注册、登录、找回密码 |
| 大学生竞赛协作与评审平台-项目报告.docx | 项目报告 |
| 大学生竞赛协作与评审平台-交付清单.docx | 交付清单 |
| 大学生竞赛协作与评审平台-演示PPT.pptx | 演示 PPT |

后端启动后，全部 42 个接口的在线文档在 `/docs`。
