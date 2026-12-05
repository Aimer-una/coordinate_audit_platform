import request from './request'
import { getToken } from '@/utils/auth'

/** 比赛申报页聚合视图：比赛信息 + 我的队伍 + 当前申报书 */
export const getApplication = (compId) => request.get('/teams/application', { params: { comp_id: compId } })

/** 队长提交申报：申报书可选（不传则沿用当前的），佐证材料可选多文件，状态 → submitted */
export const submitApplication = (teamId, shenbaoFile, evidenceFiles) => {
  const form = new FormData()
  // 没选新申报书时不带这个字段，后端沿用当前版本里的申报书
  if (shenbaoFile) form.append('shenbao', shenbaoFile)
  for (const f of evidenceFiles || []) form.append('files', f)
  return request.post(`/teams/${teamId}/application/submit`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

/** 删除当前申报书（仅队长），队伍状态回到草稿 */
export const deleteShenbaoDocument = (teamId) => request.delete(`/teams/${teamId}/application/document`)

/** 队长上传佐证材料（可多个文件，multipart），成功后返回最新的聚合视图 */
export const uploadEvidenceFiles = (teamId, files) => {
  const form = new FormData()
  for (const f of files) form.append('files', f)
  return request.post(`/teams/${teamId}/application/evidence`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

/** 队长删除一份佐证材料 */
export const deleteEvidenceFile = (teamId, attachmentId) =>
  request.delete(`/teams/${teamId}/application/evidence/${attachmentId}`)

/** 通用：带鉴权头下载文件（blob），文件名从 Content-Disposition 解析 */
async function downloadWithAuth(url, fallbackName) {
  const resp = await fetch(url, { headers: { Authorization: `Bearer ${getToken()}` } })
  if (!resp.ok) {
    let detail = '下载失败，请稍后重试'
    try {
      const body = await resp.json()
      detail = body.detail || detail
    } catch {
      // 非 JSON 错误体则用默认提示
    }
    throw new Error(detail)
  }
  const cd = resp.headers.get('Content-Disposition') || ''
  const match = cd.match(/filename\*=UTF-8''([^;\r\n]+)/)
  const filename = match ? decodeURIComponent(match[1]) : fallbackName
  const blob = await resp.blob()
  const urlObj = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = urlObj
  a.download = filename
  a.click()
  URL.revokeObjectURL(urlObj)
}

/** 下载当前申报书 */
export const downloadShenbaoDocument = (teamId, fallbackName = '申报书') =>
  downloadWithAuth(`/api/teams/${teamId}/application/document`, fallbackName)

/** 下载一份佐证材料 */
export const downloadEvidenceFile = (teamId, attachmentId, fallbackName = '佐证材料') =>
  downloadWithAuth(`/api/teams/${teamId}/application/evidence/${attachmentId}`, fallbackName)
