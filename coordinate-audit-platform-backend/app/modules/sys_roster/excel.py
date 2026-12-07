"""名单导入用的 Excel：生成模板、解析管理员填好的文件。只管文件内容，不碰数据库。"""
from io import BytesIO
from urllib.parse import quote

from fastapi import Response
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from app.modules.sys_roster.schemas import ACADEMIES

# 模板的列。顺序就是 Excel 里的列顺序；表头文字改了的话，旧模板就认不出来了
HEADERS: tuple[str, ...] = ("学号/工号", "姓名", "人员类型", "学院", "届", "班级")
# Excel 里「人员类型」这一列能填的值 -> 系统里的类型
USER_TYPES = {"学生": "student", "教师": "teacher", "student": "student", "teacher": "teacher"}
# 示例行用这个学号开头，导入时跳过（防止有人没删示例就上传）
EXAMPLE_PREFIX = "示例"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FIRST_DATA_ROW = 2  # 第 1 行是表头，数据从第 2 行开始


def build_template() -> Response:
    """生成模板文件：第一个工作表是空白名单（带下拉和格式），第二个是填写说明"""
    wb = Workbook()
    sheet = wb.active
    sheet.title = "名单"
    sheet.append(HEADERS)

    head_fill = PatternFill("solid", fgColor="1D4ED8")
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for col, width in zip("ABCDEF", (18, 14, 12, 20, 10, 16)):
        sheet.column_dimensions[col].width = width

    # 前 3000 行带下拉：人员类型、学院只能从列表里选，避免「计科院」这类写法不一致
    last = FIRST_DATA_ROW + MAX_ROWS
    type_rule = DataValidation(type="list", formula1='"学生,教师"', allow_blank=False)
    academy_rule = DataValidation(type="list", formula1='"' + ",".join(ACADEMIES) + '"', allow_blank=False)
    sheet.add_data_validation(type_rule)
    sheet.add_data_validation(academy_rule)
    type_rule.add(f"C{FIRST_DATA_ROW}:C{last}")
    academy_rule.add(f"D{FIRST_DATA_ROW}:D{last}")

    guide = wb.create_sheet("填写说明")
    tips = [
        ("填写说明", None),
        ("1. 只填「名单」工作表，从第 2 行开始，一行一个人；不要改第一行的表头文字和列的顺序。", None),
        ("2. 学号/工号、姓名、人员类型、学院是必填的；届和班级选填（教师不用填）。", None),
        ("3. 人员类型只能填「学生」或「教师」，学院要从下拉列表里选。", None),
        ("4. 已经在名单里的人会被跳过，不会覆盖原来的记录。", None),
        ("5. 任何一行有问题时整份都不会导入，页面会列出是第几行、什么问题，改好后重新上传。", None),
        ("", None),
        ("填写示例", "bold"),
        ("学号/工号", None),
        ("2023010101", None),
        ("2023010102", None),
        ("T10086", None),
    ]
    for text, style in tips:
        guide.append([text])
    guide["A1"].font = Font(bold=True, size=14)
    guide["A9"].font = Font(bold=True)
    example = [
        ("姓名", "人员类型", "学院", "届", "班级"),
        ("张三", "学生", ACADEMIES[0], "2026", "软件1班"),
        ("李四", "学生", ACADEMIES[0], "2026", ""),
        ("王老师", "教师", ACADEMIES[1], "", ""),
    ]
    for row in example:
        guide.append(list(row))
    for cell in guide[14]:
        cell.font = Font(bold=True, color="1D4ED8")
    guide.column_dimensions["A"].width = 78
    for col in "BCDEF":
        guide.column_dimensions[col].width = 16

    buffer = BytesIO()
    wb.save(buffer)
    return Response(
        content=buffer.getvalue(),
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote('校内人员名单导入模板.xlsx')}"},
    )


def parse_workbook(content: bytes) -> tuple[list[dict], list[dict]]:
    """读取管理员填好的 Excel，返回 (可以导入的人, 每一行的问题)。

    每个人是一个字典，键和 SysRoster 的字段同名：user_no / user_type / real_name / academy / grade_year / class_name。
    每个问题也是一个字典：{row: Excel 行号, reason: 原因}。
    """
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as e:
        raise ValueError("无法读取这个文件，请使用系统提供的模板（.xlsx 格式）") from e
    sheet = wb["名单"] if "名单" in wb.sheetnames else wb.active

    rows = list(sheet.iter_rows(values_only=True))
    if not rows or not _header_matches(rows[0]):
        raise ValueError("表头和模板不一致，请使用系统提供的模板，不要修改第一行的文字和列的顺序")

    people: list[dict] = []
    errors: list[dict] = []
    seen: dict[str, int] = {}  # 学号/工号 -> 第一次出现在第几行，用来查 Excel 内部的重复
    for index, values in enumerate(rows[1:], start=FIRST_DATA_ROW):
        if index > MAX_ROWS + 1:
            errors.append({"row": index, "reason": f"一次最多导入 {MAX_ROWS} 人，请拆成多份文件"})
            break
        cells = [_text(v) for v in values[: len(HEADERS)]]
        cells += [""] * (len(HEADERS) - len(cells))  # 比模板列数少的行，缺的列当作空
        if not any(cells):
            continue  # 整行都是空的，跳过
        user_no, real_name, user_type_text, academy, grade_year, class_name = cells
        if user_no.startswith(EXAMPLE_PREFIX):
            continue  # 示例行

        problem = _check_row(user_no, user_type_text, real_name, academy, grade_year, class_name)
        if problem is None and user_no in seen:
            problem = f"学号/工号 {user_no} 和第 {seen[user_no]} 行重复"
        if problem:
            errors.append({"row": index, "reason": problem})
            continue
        seen[user_no] = index
        people.append(
            {
                "user_no": user_no,
                "real_name": real_name,
                "user_type": USER_TYPES[user_type_text],
                "academy": academy,
                "grade_year": grade_year or None,
                "class_name": class_name or None,
            }
        )
    return people, errors


def _header_matches(header) -> bool:
    """第一行是不是模板的表头（忽略空列、忽略首尾空格）"""
    texts = [_text(v) for v in header]
    while texts and not texts[-1]:
        texts.pop()
    return texts == list(HEADERS)


def _check_row(user_no, user_type_text, real_name, academy, grade_year, class_name) -> str | None:
    """检查一行填得对不对，没问题返回 None，有问题返回原因"""
    if not user_no:
        return "学号/工号不能为空"
    if len(user_no) > 50:
        return "学号/工号超过 50 个字符"
    if not real_name:
        return "姓名不能为空"
    if len(real_name) > 30:
        return "姓名超过 30 个字符"
    if user_type_text not in USER_TYPES:
        return "人员类型只能填「学生」或「教师」"
    if academy not in ACADEMIES:
        return f"学院必须是以下之一：{'、'.join(ACADEMIES)}"
    if len(grade_year) > 10:
        return "届超过 10 个字符"
    if len(class_name) > 50:
        return "班级超过 50 个字符"
    return None


def _text(value) -> str:
    """把一个单元格的内容转成去掉首尾空格的文字。

    学号、届在 Excel 里常被存成数字（2026 会读成 2026 或 2026.0），这里统一成文字。
    """
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()
