"""名单导入用的 Excel：生成模板、解析管理员填好的文件。只管文件内容，不碰数据库。"""
import re
from io import BytesIO
from urllib.parse import quote

from fastapi import Response
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from app.modules.sys_roster.schemas import ACADEMIES, GRADE_YEAR_MESSAGE, GRADE_YEAR_PATTERN, STUDENT_FIELDS_MESSAGE

# 模板的列。顺序就是 Excel 里的列顺序；表头文字改了的话，旧模板就认不出来了
HEADERS: tuple[str, ...] = ("学号/工号", "姓名", "人员类型", "学院", "届", "班级")
# 导出出错行时加在最后的一列
ERROR_HEADER = "错误原因"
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

    _style_header(sheet)
    _add_rules(sheet)

    guide = wb.create_sheet("填写说明")
    tips = [
        ("填写说明", None),
        ("1. 只填「名单」工作表，从第 2 行开始，一行一个人；不要改第一行的表头文字和列的顺序。", None),
        ("2. 学号/工号、姓名、人员类型、学院是必填的。", None),
        ("3. 人员类型是「学生」时，届和班级也必须填（教师不用填）。届填 4 位数字的年份，如 2026。", None),
        ("4. 人员类型只能填「学生」或「教师」，学院要从下拉列表里选。", None),
        ("5. 已经在名单里的人会被跳过，不会覆盖原来的记录。", None),
        ("6. 填错的行不会导入，页面会列出是第几行、什么问题，还可以把这些行下载成 Excel，改好后重新上传。", None),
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
    """读取管理员填好的 Excel，返回 (可以导入的人, 填错的行)。

    每个人是一个字典，键和 SysRoster 的字段同名：user_no / user_type / real_name / academy / grade_year / class_name。
    填错的行是 {row: Excel 行号, reason: 原因}；一行有几个问题就用「；」连在一起。
    """
    sheet = _open_sheet(content)
    people: list[dict] = []
    errors: list[dict] = []
    seen: dict[str, int] = {}  # 学号/工号 -> 第一次出现在第几行，用来查 Excel 内部的重复
    for row_no, cells in _data_rows(sheet):
        if len(people) + len(errors) >= MAX_ROWS:
            errors.append({"row": row_no, "reason": f"一次最多导入 {MAX_ROWS} 人，请拆成多份文件"})
            break
        user_no, real_name, user_type_text, academy, grade_year, class_name = cells
        problems = _check_row(user_no, user_type_text, real_name, academy, grade_year, class_name)
        if not problems and user_no in seen:
            problems = [f"学号/工号 {user_no} 和第 {seen[user_no]} 行重复"]
        if problems:
            errors.append({"row": row_no, "reason": "；".join(problems)})
            continue
        seen[user_no] = row_no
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


def build_error_report(content: bytes, errors: list[dict]) -> Response:
    """把填错的那几行单独做成一份 Excel：这些行原样保留，最后加一列「错误原因」。

    表头和下拉都和模板一样，所以管理员改完这份文件可以直接重新上传。
    """
    reasons = {error["row"]: error["reason"] for error in errors}
    source = _open_sheet(content)
    wb = Workbook()
    sheet = wb.active
    sheet.title = "名单"
    sheet.append([*HEADERS, ERROR_HEADER])
    for row in source.iter_rows(min_row=FIRST_DATA_ROW, max_col=len(HEADERS)):
        if row[0].row not in reasons:
            continue
        # 按文字写：学号、届在 Excel 里是数字的话，直接抄过去可能被显示成科学计数法（2023010101 → 2.02301E+09）
        sheet.append([_text(cell.value) for cell in row] + [reasons[row[0].row]])
    for col, width in zip("ABCDEFG", (18, 14, 12, 20, 10, 16, 46)):
        sheet.column_dimensions[col].width = width
    _style_header(sheet)
    _add_rules(sheet)

    buffer = BytesIO()
    wb.save(buffer)
    return Response(
        content=buffer.getvalue(),
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote('名单导入出错的行.xlsx')}"},
    )


def _open_sheet(content: bytes):
    """打开文件，找到「名单」工作表并确认表头和模板一致。有问题就抛 ValueError（原因可以直接给管理员看）"""
    try:
        wb = load_workbook(BytesIO(content), data_only=True)
    except Exception as e:
        raise ValueError("无法读取这个文件，请使用系统提供的模板（.xlsx 格式）") from e
    sheet = wb["名单"] if "名单" in wb.sheetnames else wb.active
    if sheet.max_row < 1 or not _header_matches([cell.value for cell in sheet[1]]):
        raise ValueError("表头和模板不一致，请使用系统提供的模板，不要修改第一行的文字和列的顺序")
    return sheet


def _data_rows(sheet):
    """逐行读出名单里的人，每一项是 (Excel 里的行号, 这一行的 6 列文字)。

    行号取的是 Excel 里真正的行号：中间夹着空白行时，报错才能对上管理员看到的那一行。
    整行空白的、示例行都跳过。
    """
    for row in sheet.iter_rows(min_row=FIRST_DATA_ROW, max_col=len(HEADERS)):
        cells = [_text(cell.value) for cell in row]
        if not any(cells):
            continue
        if cells[0].startswith(EXAMPLE_PREFIX):
            continue
        yield row[0].row, cells


def _style_header(sheet) -> None:
    """表头：蓝底白字、居中，并设好列宽"""
    head_fill = PatternFill("solid", fgColor="1D4ED8")
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    widths = (18, 14, 12, 20, 10, 16, 46)
    for col, width in zip("ABCDEFG", widths[: sheet.max_column]):
        sheet.column_dimensions[col].width = width


def _add_rules(sheet) -> None:
    """给「人员类型」「学院」两列加下拉，只能从列表里选，避免「计科院」这类写法不一致"""
    last = FIRST_DATA_ROW + MAX_ROWS
    type_rule = DataValidation(type="list", formula1='"学生,教师"', allow_blank=False)
    academy_rule = DataValidation(type="list", formula1='"' + ",".join(ACADEMIES) + '"', allow_blank=False)
    sheet.add_data_validation(type_rule)
    sheet.add_data_validation(academy_rule)
    type_rule.add(f"C{FIRST_DATA_ROW}:C{last}")
    academy_rule.add(f"D{FIRST_DATA_ROW}:D{last}")


def _header_matches(header) -> bool:
    """第一行是不是模板的表头（忽略空列、忽略首尾空格）。

    最后多一列「错误原因」也算：那是「下载出错的行」导出的文件，管理员改完会直接重新上传，
    这一列导入时不读。
    """
    texts = [_text(v) for v in header]
    while texts and not texts[-1]:
        texts.pop()
    if texts[-1:] == [ERROR_HEADER]:
        texts.pop()
    return texts == list(HEADERS)


def _check_row(user_no, user_type_text, real_name, academy, grade_year, class_name) -> list[str]:
    """检查一行填得对不对，返回全部问题（没有问题就是空列表）。

    这里写的规则和手动录入（RosterCreateRequest）保持一致。
    """
    problems: list[str] = []
    if not user_no:
        problems.append("学号/工号不能为空")
    elif len(user_no) > 50:
        problems.append("学号/工号超过 50 个字符")
    if not real_name:
        problems.append("姓名不能为空")
    elif len(real_name) > 30:
        problems.append("姓名超过 30 个字符")
    if user_type_text not in USER_TYPES:
        problems.append("人员类型只能填「学生」或「教师」")
    if academy not in ACADEMIES:
        problems.append(f"学院必须是以下之一：{'、'.join(ACADEMIES)}")
    if grade_year and not re.fullmatch(GRADE_YEAR_PATTERN, grade_year):
        problems.append(GRADE_YEAR_MESSAGE)
    if len(class_name) > 50:
        problems.append("班级超过 50 个字符")
    # 学生的届和班级必填；教师不用填
    if user_type_text == "学生" and not (grade_year and class_name):
        problems.append(STUDENT_FIELDS_MESSAGE)
    return problems


def _text(value) -> str:
    """把一个单元格的内容转成去掉首尾空格的文字。

    学号、届在 Excel 里常被存成数字（2026 会读成 2026 或 2026.0），这里统一成文字。
    """
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()
