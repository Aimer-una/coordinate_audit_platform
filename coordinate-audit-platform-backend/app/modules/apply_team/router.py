from typing import Literal
import json

from fastapi import APIRouter, File, Form, Query, UploadFile

from app.core.deps import DB, CurrentUser
from app.core.exceptions import BadRequestError
from app.modules.apply_team import service
from app.modules.message import service as message_service
from app.modules.message.schemas import TeamInviteItem, TeamInviteRequest
from app.modules.apply_team.schemas import (
    ApplicationView,
    MemberDetailItem,
    MyTeamPageResponse,
    MyTeamItem,
    ReviewRejectRequest,
    TeacherTeamItem,
    TeamCreateRequest,
    TeamCompetitionRequest,
    TeamCreateResponse,
    TeamDetail,
    TeamLeaveRequest,
)

# 队伍相关：建队 / 我的队伍 / 申报书生命周期
router = APIRouter(prefix="/api/teams", tags=["申报队伍"])


@router.post("", response_model=TeamCreateResponse, status_code=201)
async def create_team(req: TeamCreateRequest, db: DB, user: CurrentUser):
    """学生创建队伍：队伍里先只有队长，选好的队友/指导老师会收到邀请，对方同意后才加入"""
    return await service.create_team(db, user, req)


@router.get("/mine", response_model=list[MyTeamItem] | MyTeamPageResponse)
async def list_my_teams(
    db: DB,
    user: CurrentUser,
    page: int | None = Query(None, ge=1, description="页码；不传则返回全部"),
    page_size: int = Query(10, ge=1, le=100, description="每页条数"),
    status: Literal["draft", "submitted", "teacher_pass", "teacher_reject"] | None = Query(
        None, description="只看这个申报状态；不传为全部"
    ),
):
    """当前登录用户所属的队伍（队长/队员/指导老师身份都会返回）；
    传 page 时返回 {total, items} 的一页，不传则返回全部队伍的列表"""
    return await service.list_my_teams(db, user, page, page_size, status)


@router.get("/application", response_model=ApplicationView)
async def get_application(db: DB, user: CurrentUser, comp_id: int):
    """比赛申报页聚合视图：比赛信息 + 我在该比赛的队伍 + 当前申报书"""
    return await service.get_application(db, user, comp_id)


@router.get("/teaching", response_model=list[TeacherTeamItem])
async def list_teacher_teams(db: DB, user: CurrentUser, status: str | None = None):
    """指导老师视角：我指导的全部队伍（status 可选，submitted 即待审核）"""
    return await service.list_teacher_teams(db, user, status)


@router.post("/{team_id}/invitations", response_model=list[TeamInviteItem])
async def invite_team_members(team_id: int, req: TeamInviteRequest, db: DB, user: CurrentUser):
    """队长邀请队友/指导老师：对方收到消息，同意后才加入队伍"""
    return await message_service.invite_members(db, user, team_id, req.member_ids, req.teacher_ids)


@router.delete("/{team_id}/invitations/{message_id}", response_model=list[TeamInviteItem])
async def cancel_invitation(team_id: int, message_id: int, db: DB, user: CurrentUser):
    """队长撤回一条还没处理的邀请；返回这支队伍的全部邀请记录"""
    return await message_service.cancel_invitation(db, user, team_id, message_id)


@router.get("/{team_id}", response_model=TeamDetail)
async def get_team_detail(team_id: int, db: DB, user: CurrentUser):
    """队伍详情：队伍里的成员（队长/队友/指导老师）都能查看"""
    return await service.get_team_detail(db, user, team_id)


@router.put("/{team_id}/competition", response_model=TeamDetail)
async def set_team_competition(team_id: int, req: TeamCompetitionRequest, db: DB, user: CurrentUser):
    """队长给队伍绑定/更换比赛：只能队长操作，队伍提交过申报后不能再换"""
    return await service.set_team_competition(db, user, team_id, req.comp_id)


@router.delete("/{team_id}/members/{member_user_id}", response_model=TeamDetail)
async def remove_member(team_id: int, member_user_id: int, db: DB, user: CurrentUser):
    """队长把某位成员移出队伍（队伍提交过申报后不能操作）"""
    return await service.remove_member(db, user, team_id, member_user_id)


@router.post("/{team_id}/leave", status_code=204)
async def leave_team(team_id: int, req: TeamLeaveRequest, db: DB, user: CurrentUser):
    """退出队伍：任何人都能退；队长必须选一名队友接任"""
    await service.leave_team(db, user, team_id, req.new_leader_user_id)


@router.delete("/{team_id}", status_code=204)
async def dissolve_team(team_id: int, db: DB, user: CurrentUser):
    """队长解散队伍：只允许队伍里只剩队长一个人、且没提交过申报时"""
    await service.dissolve_team(db, user, team_id)


@router.get("/{team_id}/review", response_model=TeacherTeamItem)
async def get_review_detail(team_id: int, db: DB, user: CurrentUser):
    """指导老师查看某支队伍的审核详情（成员/申报书/驳回理由）"""
    return await service.get_review_detail(db, user, team_id)


@router.get("/{team_id}/members/{member_user_id}", response_model=MemberDetailItem)
async def get_member_detail(team_id: int, member_user_id: int, db: DB, user: CurrentUser):
    """查看队伍某位成员的个人信息（学号/学院/届/班级）：队伍里的成员都能看"""
    return await service.get_member_detail(db, user, team_id, member_user_id)


@router.post("/{team_id}/review/approve", response_model=TeacherTeamItem)
async def approve_application(team_id: int, db: DB, user: CurrentUser):
    """指导老师通过申报：队伍状态 submitted → teacher_pass"""
    return await service.approve_application(db, user, team_id)


@router.post("/{team_id}/review/reject", response_model=TeacherTeamItem)
async def reject_application(
    team_id: int,
    db: DB,
    user: CurrentUser,
    req: ReviewRejectRequest,
):
    """指导老师驳回申报：队伍状态 submitted → teacher_reject，记录驳回理由"""
    return await service.reject_application(db, user, team_id, req.reject_reason)


@router.post("/{team_id}/application/submit", response_model=ApplicationView)
async def submit_application(
    team_id: int,
    db: DB,
    user: CurrentUser,
    # UploadFile 默认是必填，必须用 File(default=None) 才能声明成可选（不带该字段时不传申报书）
    shenbao: UploadFile | None = File(default=None),
    files: list[UploadFile] | None = File(default=None),
    # 保留当前版本里哪些佐证材料：JSON 数组字符串，如 "[2,3]"；"[]" 一份不留；不传 = 全部保留
    keep_ids: str | None = Form(default=None),
):
    """队长提交申报（学生端所有编辑合并成这一次请求）：申报书可选（不传则沿用当前的），
    佐证材料 = keep_ids 指定的现有材料 + files 新上传的。状态 → submitted"""
    parsed_keep: list[int] | None = None
    if keep_ids is not None and keep_ids.strip() != "":
        try:
            parsed_keep = json.loads(keep_ids)
        except json.JSONDecodeError as exc:
            raise BadRequestError("keep_ids 格式不正确，应为 JSON 数组") from exc
        if not isinstance(parsed_keep, list) or not all(isinstance(i, int) for i in parsed_keep):
            raise BadRequestError("keep_ids 格式不正确，应为整数数组")
    return await service.submit_application(db, user, team_id, shenbao, files, parsed_keep)


@router.get("/{team_id}/application/document")
async def download_shenbao(team_id: int, db: DB, user: CurrentUser):
    """下载当前申报书（队伍成员、管理员、这场比赛的评委可下载）"""
    return await service.download_shenbao(db, user, team_id)


@router.get("/{team_id}/application/evidence/{attachment_id}")
async def download_zuozheng(team_id: int, attachment_id: int, db: DB, user: CurrentUser):
    """下载一份申报材料，含历史版本里的（队伍成员、管理员、这场比赛的评委可下载）"""
    return await service.download_zuozheng(db, user, team_id, attachment_id)
