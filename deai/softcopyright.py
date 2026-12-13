"""Software copyright material pack generator.

This module creates practical registration artifacts from a local software
project. It does not judge legal ownership; it only turns an existing runnable
project into a consistent documentation pack.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import stat
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

SOURCE_EXTENSIONS = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".vue": "Vue",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".json": "JSON",
    ".toml": "TOML",
    ".ini": "INI",
    ".cfg": "Config",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".txt": "Text",
}

SOURCE_EXTENSIONS.update({
    ".pyw": "Python", ".mjs": "JavaScript", ".cjs": "JavaScript", ".kt": "Kotlin",
    ".java": "Java", ".cs": "C#", ".swift": "Swift", ".go": "Go", ".ps1": "PowerShell",
})
CODE_MATERIAL_EXTENSIONS = set(SOURCE_EXTENSIONS) - {
    ".json", ".toml", ".ini", ".cfg", ".yaml", ".yml", ".txt",
}

SKIP_DIRS = {
    ".git",
    ".gstack",
    ".mypy_cache",
    ".pytest_cache",
    "__pycache__",
    "node_modules", "vendor", "third_party", "miniprogram_npm", "out",
    "dist",
    "build",
    ".venv",
    "venv",
    ".next",
    ".nuxt",
}

SKIP_FILENAMES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "yarn.lock",
}

CODE_MATERIAL_EXCLUDED_FILENAMES = {
    "settings.py", "config.py",
    "package.json",
    "vite.config.js",
}

CODE_MATERIAL_LOW_PRIORITY_FILENAMES = {
    "applayout.vue",
    "app.vue",
    "auth.py",
    "database.py",
    "login.vue",
    "main.js",
    "main.py",
    "models.py",
    "platformlist.vue",
    "platforms.py",
    "request.js",
    "router.js",
    "schemas.py",
    "seed.py",
    "settings.py",
    "settings.vue",
    "tasks.py",
}

MIN_CODE_MATERIAL_LINES = 700


@dataclass
class FileStat:
    path: str
    language: str
    lines: int
    size_bytes: int
    sha256: str = ""


@dataclass
class ModuleInfo:
    title: str
    kind: str
    path: str
    visible_terms: list[str]


@dataclass
class ProjectScan:
    root: str
    project_name: str
    total_files: int
    total_lines: int
    total_size_bytes: int
    languages: dict[str, int]
    modules: list[str]
    module_details: list[ModuleInfo]
    entrypoints: list[str]
    files: list[FileStat]
    source_lines: int = 0


@dataclass
class CodeMaterial:
    label: str
    filename_stem: str
    lines: list[str]
    source_files: list[str]


@dataclass
class ProjectMetadata:
    software_name: str | None = None
    version: str = "V1.0"
    owner: str = "著作权人"
    completion_date: str = "待确认"
    publish_status: str = "未发表"
    first_publish_date: str = "未发表"
    development_method: str = "独立开发"
    rights_acquisition: str = "原始取得"
    software_category: str = "应用软件"
    browser_url: str = "http://localhost:5173"
    login_account: str = "admin"
    login_password: str = ""


@dataclass
class MaterialConfig:
    defaults: ProjectMetadata
    projects: dict[str, ProjectMetadata]


@dataclass
class SubmissionIssue:
    level: str
    item: str
    suggestion: str


LINES_PER_PAGE = 50
CODE_PAGE_LIMIT = 30
CHINESE_TEXT_PATTERN = re.compile(
    r"[\u4e00-\u9fff][\u4e00-\u9fffA-Za-z0-9（）()、，。:%#/\- ]{1,32}"
)


def _inside(path: Path, root: Path) -> bool:
    try:
        return not (path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT) and path.resolve().is_relative_to(root)
    except (OSError, RuntimeError):
        return False


def _include_dir(path: Path, root: Path) -> bool:
    name = path.name.casefold()
    return name not in SKIP_DIRS and not name.startswith("_baseline_") and _inside(path, root)


def _iter_source_files(root: Path) -> Iterable[Path]:
    for folder, dirs, files in os.walk(root):
        base = Path(folder)
        dirs[:] = sorted(name for name in dirs if _include_dir(base / name, root))
        for filename in sorted(files):
            path = base / filename
            name = filename.casefold()
            if name in SKIP_FILENAMES or name.endswith((".min.js", ".bundle.js")):
                continue
            if path.suffix.lower() in SOURCE_EXTENSIONS and _inside(path, root) and path.is_file():
                yield path


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _read_text(path: Path) -> str:
    return _decode(path.read_bytes())


def _detect_modules(root: Path) -> list[str]:
    details = _detect_module_details(root)
    modules = [
        (
            f"{item.kind}：{item.title}"
            if item.title != item.path
            else f"{item.kind}：{item.path}"
        )
        for item in details
    ]
    return modules[:40]


def _clean_visible_term(term: str) -> str:
    term = re.sub(r"\s+", "", term)
    term = term.strip(" ，。:：；;、|/\\'\"`")
    return term


def _extract_visible_terms(text: str) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for match in CHINESE_TEXT_PATTERN.findall(text):
        term = _clean_visible_term(match)
        if len(term) < 2 or len(term) > 28:
            continue
        if term in seen:
            continue
        if any(skip in term for skip in ("console", "import", "return", "function")):
            continue
        seen.add(term)
        terms.append(term)
        if len(terms) >= 12:
            break
    return terms


def _detect_module_details(root: Path) -> list[ModuleInfo]:
    modules: list[ModuleInfo] = []
    frontend_views = root / "frontend" / "src" / "views"
    backend_routers = root / "backend" / "routers"

    if _inside(frontend_views, root):
        for file in sorted(frontend_views.glob("*.vue")):
            if not _inside(file, root) or not file.is_file():
                continue
            rel = file.relative_to(root).as_posix()
            terms = _extract_visible_terms(_read_text(file))
            title = (
                "登录页"
                if file.stem.lower() == "login"
                else (terms[0] if terms else file.stem)
            )
            modules.append(ModuleInfo(title, "前端页面", rel, terms))

    if _inside(backend_routers, root):
        for file in sorted(backend_routers.glob("*.py")):
            if file.name == "__init__.py":
                continue
            if not _inside(file, root) or not file.is_file():
                continue
            rel = file.relative_to(root).as_posix()
            modules.append(ModuleInfo(file.stem, "后端接口", rel, []))

    if not modules:
        for child in sorted(root.iterdir()):
            if child.is_dir() and _include_dir(child, root):
                modules.append(ModuleInfo(child.name, "目录模块", child.name, []))

    return modules[:40]


def _detect_entrypoints(root: Path) -> list[str]:
    candidates = [
        "backend/main.py",
        "backend/app.py",
        "frontend/package.json",
        "package.json",
        "pyproject.toml",
        "README.md",
        "README.zh-CN.md",
    ]
    return [name for name in candidates if _inside(root / name, root)]


def _looks_like_project(path: Path) -> bool:
    markers = [
        "backend",
        "frontend",
        "src",
        "package.json",
        "pyproject.toml",
        "requirements.txt",
    ]
    return path.is_dir() and (any(_inside(path / marker, path) for marker in markers) or any(item.suffix.lower() in CODE_MATERIAL_EXTENSIONS for item in _iter_source_files(path)))


def _safe_dir_name(name: str) -> str:
    forbidden = '<>:"/\\|?*'
    cleaned = "".join("_" if char in forbidden else char for char in name)
    return cleaned.strip(" .") or "software"


def _safe_file_name(name: str) -> str:
    return _safe_dir_name(name).replace(" ", "")


def _strip_version_suffix(name: str) -> str:
    return re.sub(r"\s*[Vv]\d+(?:\.\d+)*\s*$", "", name).strip()


def _pick_value(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return value
    return None


def _metadata_from_mapping(
    data: dict[str, Any],
    fallback: ProjectMetadata | None = None,
) -> ProjectMetadata:
    base = fallback or ProjectMetadata()
    publish_status = str(
        _pick_value(data, "publish_status", "发表状态") or base.publish_status
    )
    first_publish_date = _pick_value(
        data, "first_publish_date", "首次发表日期", "publish_date"
    )
    if not first_publish_date:
        first_publish_date = (
            "未发表" if publish_status == "未发表" else base.first_publish_date
        )

    return ProjectMetadata(
        software_name=_pick_value(data, "software_name", "name", "软件名称")
        or base.software_name,
        version=str(_pick_value(data, "version", "版本号") or base.version),
        owner=str(_pick_value(data, "owner", "著作权人") or base.owner),
        completion_date=str(
            _pick_value(data, "completion_date", "开发完成日期") or base.completion_date
        ),
        publish_status=publish_status,
        first_publish_date=str(first_publish_date),
        development_method=str(
            _pick_value(data, "development_method", "开发方式")
            or base.development_method
        ),
        rights_acquisition=str(
            _pick_value(data, "rights_acquisition", "权利取得方式")
            or base.rights_acquisition
        ),
        software_category=str(
            _pick_value(data, "software_category", "category", "软件分类")
            or base.software_category
        ),
        browser_url=str(
            _pick_value(data, "browser_url", "url", "浏览器地址") or base.browser_url
        ),
        login_account=str(
            _pick_value(data, "login_account", "账号", "登录账号") or base.login_account
        ),
        login_password=str(
            _pick_value(data, "login_password", "密码", "登录密码")
            or base.login_password
        ),
    )


def load_material_config(
    path: str | Path,
    fallback: ProjectMetadata | None = None,
) -> MaterialConfig:
    config_path = Path(path).resolve()
    data = json.loads(config_path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise TypeError("material config must be a JSON object")

    if not isinstance(data.get("defaults", {}), dict):
        raise TypeError("material config defaults must be an object")
    defaults = _metadata_from_mapping(data.get("defaults", {}), fallback)
    raw_projects = data.get("projects", {})
    if not isinstance(raw_projects, dict):
        raise TypeError("material config 'projects' must be a JSON object")

    projects: dict[str, ProjectMetadata] = {}
    for project_name, project_data in raw_projects.items():
        if not isinstance(project_data, dict):
            continue
        projects[str(project_name)] = _metadata_from_mapping(project_data, defaults)

    return MaterialConfig(defaults=defaults, projects=projects)


def _resolve_metadata(
    root_name: str,
    metadata: ProjectMetadata | None = None,
    software_name: str | None = None,
    version: str = "V1.0",
    owner: str = "著作权人",
    completion_date: str = "待确认",
    publish_status: str = "未发表",
    first_publish_date: str | None = None,
    development_method: str = "独立开发",
    rights_acquisition: str = "原始取得",
    software_category: str = "应用软件",
    browser_url: str = "http://localhost:5173",
    login_account: str = "admin",
    login_password: str = "",
) -> ProjectMetadata:
    if metadata is not None:
        resolved = ProjectMetadata(**asdict(metadata))
        resolved.software_name = software_name or resolved.software_name or root_name
        return resolved

    return ProjectMetadata(
        software_name=software_name or root_name,
        version=version,
        owner=owner,
        completion_date=completion_date,
        publish_status=publish_status,
        first_publish_date=first_publish_date
        or ("未发表" if publish_status == "未发表" else "待确认"),
        development_method=development_method,
        rights_acquisition=rights_acquisition,
        software_category=software_category,
        browser_url=browser_url,
        login_account=login_account,
        login_password=login_password,
    )


def _metadata_for_project(
    project: Path,
    config: MaterialConfig,
) -> ProjectMetadata:
    candidates = [
        project.name,
        _strip_version_suffix(project.name),
        _safe_dir_name(project.name),
    ]
    for candidate in candidates:
        if candidate in config.projects:
            metadata = ProjectMetadata(**asdict(config.projects[candidate]))
            metadata.software_name = metadata.software_name or _strip_version_suffix(
                project.name
            )
            return metadata

    metadata = ProjectMetadata(**asdict(config.defaults))
    metadata.software_name = metadata.software_name or _strip_version_suffix(
        project.name
    )
    return metadata


def scan_project(root: str | Path, project_name: str | None = None) -> ProjectScan:
    root_path = Path(root).resolve()
    files: list[FileStat] = []
    languages: dict[str, int] = {}
    total_lines = 0
    total_size = 0

    seen = set()
    if not root_path.is_dir():
        raise ValueError("Input must be a directory")
    for path in _iter_source_files(root_path):
        rel = path.relative_to(root_path).as_posix()
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        text = _decode(data)
        line_count = len(text.splitlines())
        language = SOURCE_EXTENSIONS.get(path.suffix.lower(), "Other")
        size = len(data)
        item = FileStat(rel, language, line_count, size, digest)
        key = (digest, _is_code_material_candidate(item))
        if key in seen:
            continue
        seen.add(key)
        files.append(item)
        languages[language] = languages.get(language, 0) + line_count
        total_lines += line_count
        total_size += size

    return ProjectScan(
        root=str(root_path),
        project_name=project_name or root_path.name,
        total_files=len(files),
        total_lines=total_lines,
        total_size_bytes=total_size,
        languages=dict(sorted(languages.items(), key=lambda item: item[0])),
        modules=_detect_modules(root_path),
        module_details=_detect_module_details(root_path),
        entrypoints=_detect_entrypoints(root_path),
        files=files,
        source_lines=sum(item.lines for item in files if _is_code_material_candidate(item)),
    )


def _is_code_material_candidate(file_stat: FileStat) -> bool:
    path = Path(file_stat.path)
    suffix = path.suffix.lower()
    name = path.name.lower()
    return (
        file_stat.lines > 0
        and suffix in CODE_MATERIAL_EXTENSIONS
        and name not in CODE_MATERIAL_EXCLUDED_FILENAMES
        and ".config." not in name and not name.startswith("config.")
    )


def _code_material_rank(file_stat: FileStat) -> tuple[int, str]:
    path = file_stat.path.replace("\\", "/")
    lower_path = path.lower()
    name = Path(path).name.lower()

    if lower_path.startswith("backend/services/"):
        return (10, path)
    if (
        lower_path.startswith("backend/routers/")
        and name not in CODE_MATERIAL_LOW_PRIORITY_FILENAMES
    ):
        return (20, path)
    if (
        lower_path.startswith("frontend/src/views/")
        and name not in CODE_MATERIAL_LOW_PRIORITY_FILENAMES
    ):
        return (30, path)
    if (
        lower_path.startswith("frontend/src/components/")
        and name not in CODE_MATERIAL_LOW_PRIORITY_FILENAMES
    ):
        return (50, path)
    if name in CODE_MATERIAL_LOW_PRIORITY_FILENAMES:
        return (90, path)
    return (60, path)


def _select_code_material_files(scan: ProjectScan) -> list[FileStat]:
    candidates = [item for item in scan.files if _is_code_material_candidate(item)]
    return sorted(candidates, key=_code_material_rank)


def _source_text(root: Path, item: FileStat) -> str:
    path = root / item.path
    if not _inside(path, root):
        raise ValueError("Unsafe source path")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != item.sha256:
        raise RuntimeError("Source changed during export; rescan required")
    return _decode(data)


def _source_blocks(root: Path, scan: ProjectScan, file_stats: list[FileStat]) -> list[str]:
    return [f"# ===== FILE: {item.path} =====\n{_source_text(root, item).rstrip()}" for item in file_stats]


def build_code_materials(root: str | Path, scan: ProjectScan) -> list[CodeMaterial]:
    root_path = Path(root).resolve()
    selected = _select_code_material_files(scan)
    limit = CODE_PAGE_LIMIT * LINES_PER_PAGE
    markers = scan.source_lines + len(selected) <= 2 * limit
    lines = []
    origins = []
    for item in selected:
        block = _source_text(root_path, item).splitlines()
        if markers:
            block.insert(0, f"# ===== FILE: {item.path} =====")
        lines.extend(block)
        origins.extend([item.path] * len(block))

    def material(label, span):
        return CodeMaterial(label, f"代码-{label}", lines[span], list(dict.fromkeys(origins[span])))

    if len(lines) > 2 * limit:
        return [material("前30页", slice(limit)), material("后30页", slice(-limit, None))]
    return [material("全部", slice(None))] if lines else []


def _build_code_text(scan: ProjectScan, material: CodeMaterial) -> str:
    header = [
        f"软件名称：{scan.project_name}",
        f"材料类型：源代码鉴别材料（{material.label}）",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"代码行数：{len(material.lines)}",
        "",
    ]
    return "\n".join(header + material.lines).rstrip() + "\n"


def build_source_document(
    root: str | Path, scan: ProjectScan, max_lines: int = 3000
) -> str:
    root_path = Path(root).resolve()
    selected_files = _select_code_material_files(scan)
    lines: list[str] = []
    for block in _source_blocks(root_path, scan, selected_files):
        lines.extend(block.splitlines())

    if max_lines <= 0 or len(lines) <= max_lines:
        selected = lines
    else:
        head = max_lines // 2
        tail = max_lines - head
        selected = (
            lines[:head]
            + [
                "",
                "# ===== 中间源码省略：保留首尾连续源码用于登记材料 =====",
                "",
            ]
            + lines[-tail:]
        )

    header = [
        f"软件名称：{scan.project_name}",
        "材料类型：源代码文档",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"统计：全项目 {scan.total_files} 个源码/配置文件，{scan.total_lines} 行；本文档选取 {len(selected_files)} 个核心源码文件",
        "",
    ]
    return "\n".join(header + selected).rstrip() + "\n"


def _set_run_font(run, font_name: str, size: float, bold: bool = False) -> None:
    run.font.name = font_name
    run.font.size = Pt(size)
    run.bold = bold
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.get_or_add_rFonts()
    for key in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        r_fonts.set(qn(key), font_name)


def _set_style_font(style, font_name: str, size: float) -> None:
    style.font.name = font_name
    style.font.size = Pt(size)
    r_pr = style._element.get_or_add_rPr()
    r_fonts = r_pr.get_or_add_rFonts()
    for key in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        r_fonts.set(qn(key), font_name)


def _set_base_page(document: Document) -> None:
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.6)
    section.right_margin = Cm(2.4)


def _clean_inline_markdown(text: str) -> str:
    return text.replace("`", "").replace("**", "").replace("__", "").replace("<br>", "")


def _add_paragraph(
    document: Document,
    text: str,
    font_name: str = "宋体",
    size: float = 10.5,
    bold: bool = False,
    align: int | None = None,
    first_line: bool = True,
    before: float = 0,
    after: float = 4,
):
    paragraph = document.add_paragraph()
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.line_spacing = 1.35
    if first_line:
        fmt.first_line_indent = Cm(0.74)
    if align is not None:
        paragraph.alignment = align
    run = paragraph.add_run(_clean_inline_markdown(text))
    _set_run_font(run, font_name, size, bold)
    return paragraph


def _add_heading_paragraph(document: Document, text: str, level: int) -> None:
    if level == 1:
        _add_paragraph(
            document,
            text,
            font_name="黑体",
            size=16,
            bold=True,
            align=WD_ALIGN_PARAGRAPH.CENTER,
            first_line=False,
            after=14,
        )
    elif level == 2:
        _add_paragraph(
            document,
            text,
            font_name="黑体",
            size=12,
            bold=True,
            first_line=False,
            before=10,
            after=6,
        )
    else:
        _add_paragraph(
            document,
            text,
            font_name="黑体",
            size=10.5,
            bold=True,
            first_line=False,
            before=6,
            after=4,
        )


def _is_markdown_table_separator(row: str) -> bool:
    cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)


def _parse_markdown_table(rows: list[str]) -> list[list[str]]:
    parsed: list[list[str]] = []
    for row in rows:
        if _is_markdown_table_separator(row):
            continue
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        parsed.append(cells)
    return parsed


def _write_table(document: Document, rows: list[str]) -> None:
    parsed = _parse_markdown_table(rows)
    if not parsed:
        return
    column_count = max(len(row) for row in parsed)
    table = document.add_table(rows=0, cols=column_count)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for row_index, row_data in enumerate(parsed):
        row = table.add_row()
        for cell_index in range(column_count):
            cell = row.cells[cell_index]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            text = row_data[cell_index] if cell_index < len(row_data) else ""
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            run = paragraph.add_run(_clean_inline_markdown(text))
            _set_run_font(run, "宋体", 9.5, bold=row_index == 0)
    document.add_paragraph()


def _write_markdown_docx(markdown: str, path: Path) -> None:
    document = Document()
    _set_base_page(document)

    styles = document.styles
    _set_style_font(styles["Normal"], "宋体", 10.5)

    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        raw_line = lines[index]
        line = raw_line.strip()
        if not line:
            index += 1
            continue
        if line.startswith("|"):
            table_rows: list[str] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_rows.append(lines[index].strip())
                index += 1
            _write_table(document, table_rows)
            continue
        if line.startswith("# "):
            _add_heading_paragraph(document, line[2:].strip(), 1)
        elif line.startswith("## "):
            _add_heading_paragraph(document, line[3:].strip(), 2)
        elif line.startswith("### "):
            _add_heading_paragraph(document, line[4:].strip(), 3)
        elif line.startswith("- "):
            _add_paragraph(document, f"• {line[2:].strip()}", first_line=False)
        elif re.match(r"^\d+\.\s+", line):
            _add_paragraph(document, line, first_line=False)
        else:
            _add_paragraph(document, line)
        index += 1

    document.save(path)


def _write_code_docx(
    scan: ProjectScan,
    material: CodeMaterial,
    path: Path,
    version: str,
) -> None:
    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.2)
    section.bottom_margin = Cm(1.2)
    section.left_margin = Cm(1.4)
    section.right_margin = Cm(1.2)
    header = section.header.paragraphs[0]
    header.text = ""
    run = header.add_run(f"{scan.project_name} {version}    {material.label}")
    _set_run_font(run, "宋体", 9)

    styles = document.styles
    _set_style_font(styles["Normal"], "宋体", 7.5)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title.add_run(f"{scan.project_name} 源代码鉴别材料（{material.label}）")
    _set_run_font(title_run, "黑体", 12, bold=True)

    for index, line in enumerate(material.lines, start=1):
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1
        run = paragraph.add_run(f"{index:04d}  {line}")
        _set_run_font(run, "宋体", 7.5)

    document.save(path)


def build_software_description(scan: ProjectScan, metadata: ProjectMetadata) -> str:
    modules = (
        "\n".join(_describe_module(item) for item in scan.module_details)
        or "- 核心业务模块"
    )
    entrypoints = (
        "\n".join(f"- `{item}`" for item in scan.entrypoints) or "- 见项目根目录"
    )
    language_rows = "\n".join(
        f"| {lang} | {lines} |" for lang, lines in scan.languages.items()
    )
    return f"""# {scan.project_name} 软件说明书

## 一、软件基本信息

- 软件名称：{scan.project_name}
- 版本号：{metadata.version}
- 软件分类：{metadata.software_category}
- 著作权人：{metadata.owner}
- 权利取得方式：{metadata.rights_acquisition}
- 开发方式：{metadata.development_method}

## 二、软件概述

本软件面向日常业务管理和分析展示场景，提供登录、数据维护、结果分析、报告查看和系统配置等功能。用户通过浏览器进入系统后，可以在首页查看整体数据情况，再根据左侧菜单进入各业务页面完成数据录入、查询、分析和报告导出。

## 三、主要功能模块

{modules}

## 四、技术结构

主要入口文件：

{entrypoints}

代码规模：

| 类型 | 行数 |
| --- | ---: |
{language_rows}

## 五、运行环境

- 前端：Node.js、Vite/Vue 项目可执行 `npm install` 与 `npm run dev`
- 后端：Python 3.10+ 项目可执行 `pip install -r requirements.txt` 与 `python main.py`
- 数据库：SQLite 或项目内置演示数据
- 访问地址：{metadata.browser_url}

## 六、创新点说明

系统将数据维护、规则计算、图表展示和报告输出放在同一套操作流程中，用户不需要在多个工具之间切换即可完成从数据录入到分析归档的工作。各功能页面之间保持统一的菜单、列表和表单交互方式，便于部署演示和日常使用。
"""


def _describe_module(module: ModuleInfo) -> str:
    visible = "、".join(module.visible_terms[:5])
    suffix = f"，页面包含：{visible}" if visible else ""
    return f"- {module.kind}：{module.title}（{module.path}）{suffix}"


def _manual_feature_summary(scan: ProjectScan) -> str:
    front_modules = [
        item.title.split("（", 1)[0]
        for item in scan.module_details
        if item.kind == "前端页面"
    ]
    if not front_modules:
        return "系统提供登录、首页、数据管理、结果分析、报告查看和系统设置等常用功能。"
    names = "、".join(front_modules[:8])
    return (
        f"系统主要包含{names}等页面。各页面采用统一的顶部内容区和左侧菜单结构，"
        "用户可以按照数据准备、分析处理、结果查看和参数维护的顺序完成日常操作。"
    )


def _startup_text(scan: ProjectScan) -> str:
    if (
        "frontend/package.json" in scan.entrypoints
        and "backend/main.py" in scan.entrypoints
    ):
        return (
            "部署时先启动后端服务，再启动前端页面服务。后端启动后会初始化本地演示数据，"
            "前端启动后通过浏览器访问系统地址即可进入登录页。"
        )
    return "部署时根据项目说明启动服务，启动完成后通过浏览器或对应客户端进入系统。"


def _startup_steps(scan: ProjectScan, metadata: ProjectMetadata) -> str:
    if (
        "frontend/package.json" in scan.entrypoints
        and "backend/main.py" in scan.entrypoints
    ):
        return f"""1. 打开命令行窗口，进入项目后端目录 `backend`。
2. 首次运行时安装后端依赖，确认 Python 版本不低于 3.10。
3. 执行 `python main.py` 启动后端服务，观察窗口中是否出现服务启动成功信息。
4. 新开一个命令行窗口，进入项目前端目录 `frontend`。
5. 首次运行时执行 `npm install` 安装前端依赖。
6. 执行 `npm run dev` 启动前端页面服务。
7. 打开浏览器访问 `{metadata.browser_url}`，页面进入系统登录界面。"""
    return f"""1. 按项目 README 或部署说明启动软件运行环境。
2. 确认控制台或服务窗口未出现启动错误。
3. 打开浏览器或客户端访问 `{metadata.browser_url}`。
4. 若页面无法打开，检查服务端口、访问地址和本地防火墙设置。"""


def _module_operation_steps(module: ModuleInfo) -> str:
    title = module.title
    visible = (
        "、".join(module.visible_terms[:6]) or "查询条件、列表数据、操作按钮和结果区域"
    )

    if "登录" in title or "Login" in title:
        return (
            f"进入登录页后，先确认页面显示{visible}。在用户名输入框填写账号，在密码输入框填写密码，"
            "点击登录按钮。验证成功后系统跳转到首页；验证失败时页面会提示重新输入，用户应检查账号、密码或服务状态。"
        )
    if "仪表盘" in title or "Dashboard" in title or "首页" in title:
        return (
            f"进入{title}后，用户可以查看{visible}。该页面用于快速判断系统当前数据量、任务状态、"
            "趋势图和业务统计是否正常。截图时应保留顶部标题、左侧菜单和主要统计区域。"
        )
    if "设置" in title or "Settings" in title:
        return (
            f"进入{title}后，用户可以查看和维护{visible}。修改参数前应确认字段含义，修改完成后点击保存，"
            "系统会把新的配置用于后续统计、分析、报告或展示流程。"
        )
    if "报告" in title or "Report" in title:
        return (
            f"进入{title}后，用户可以按名称、时间或状态查看报告记录。页面显示{visible}，"
            "用户可打开报告详情，核对分析结果，并在需要归档时执行导出操作。"
        )
    if any(key in title for key in ("任务", "监测", "分析", "评估", "排名", "对比")):
        return (
            f"进入{title}后，用户先查看已有记录和筛选条件，再按页面提示选择对象、时间范围或分析参数。"
            f"点击执行、分析、刷新或生成按钮后，系统根据内置规则计算结果，并在{visible}中展示处理状态和结果。"
        )
    return (
        f"进入{title}后，页面展示{visible}。用户可以根据列表字段查看已有数据，通过新增、编辑、删除、"
        "查询或导出等按钮完成日常维护。完成操作后，应确认页面提示成功且列表数据同步更新。"
    )


def _manual_module_sections(modules: list[ModuleInfo]) -> str:
    sections: list[str] = []
    for index, module in enumerate(modules[:12], start=1):
        sections.append(f"""### {index}. {module.title}

{_module_operation_steps(module)}

操作步骤：

1. 在左侧菜单或页面入口点击“{module.title}”。
2. 查看页面标题、查询条件、列表或图表区域是否加载完整。
3. 根据业务需要输入查询条件或选择演示数据。
4. 点击页面中的主要操作按钮，等待系统返回结果。
5. 核对结果区域、提示信息和列表变化，确认本次操作完成。

截图建议：截取完整浏览器窗口，保留地址栏、页面标题、左侧菜单和当前页面主要数据区。""")
    return "\n\n".join(sections)


def build_operation_manual(scan: ProjectScan, metadata: ProjectMetadata) -> str:
    user_modules = [
        item for item in scan.module_details if item.kind == "前端页面"
    ] or scan.module_details[:12]
    module_steps = _manual_module_sections(user_modules)
    return f"""# {scan.project_name} 操作手册

## 一、相关文档

| 文档名称 | 说明 |
| --- | --- |
| 软件说明书 | 说明软件用途、功能模块和运行环境 |
| 操作手册 | 说明普通用户如何登录和使用各业务页面 |
| 源代码鉴别材料 | 展示软件主要源程序内容 |

## 二、软件版本

{scan.project_name} {metadata.version}

## 三、启动方式

{_startup_text(scan)}

## 四、运行环境

本系统适用于普通办公电脑或本地服务器环境。推荐使用 Windows 10/11、macOS 或主流 Linux 系统运行，后端环境为 Python 3.10 及以上版本，前端环境为 Node.js 与现代浏览器。系统默认使用本地数据库或项目内置演示数据，便于在本地完成演示、验收和材料截图。

## 五、启动步骤

{_startup_steps(scan, metadata)}

## 六、登录方式

系统默认管理员账号为 {metadata.login_account}，密码由申请人现场填写/脱敏处理。用户打开登录页后输入账号密码并点击登录，验证通过后进入首页。若页面长时间无响应，应先确认后端服务是否正常运行，再确认前端访问地址和端口是否填写正确。

## 七、常用操作流程

{_manual_feature_summary(scan)}

通常操作时，用户先登录系统，在首页查看整体数据情况；随后进入数据维护页面补充或查看演示数据；再进入分析页面执行计算、匹配、评估或生成任务；最后在报告页面查看结果并导出归档。需要调整参数时，可进入系统设置页面修改配置。

完整流程可按以下顺序进行：

1. 打开登录页，输入管理员账号和密码。
2. 进入首页，确认统计卡片、图表和菜单正常显示。
3. 进入数据维护类页面，查看系统内置演示数据。
4. 进入任务或分析页面，选择演示对象并执行分析。
5. 进入结果或报告页面，查看生成结果并导出归档。
6. 进入系统设置页面，检查软件名称、默认参数和阈值配置。

## 八、功能操作说明

{module_steps}

## 九、截图插入说明

操作手册中建议在登录页、首页、核心业务页面、分析结果页面、报告页面和系统设置页面后插入对应截图。网页类软件截图应保留浏览器地址栏、页面标题、左侧菜单和主要内容区域，不建议只截取页面中间的一小块。截图中如出现软件名称、版本号、日期、账号或主体名称，应与申请表、说明书和代码材料保持一致。

## 十、常见问题

1. 页面无法打开：检查前端服务是否启动，访问地址是否为 `{metadata.browser_url}`，端口是否被其他程序占用。
2. 登录失败：确认账号为 `{metadata.login_account}`，密码填写正确，并确认后端服务正在运行。
3. 首页没有统计数据：刷新页面，或重新启动后端服务，等待演示数据初始化完成。
4. 图表区域为空：确认当前页面有演示数据，必要时先进入数据维护页面补充记录。
5. 分析任务无结果：检查是否选择了有效对象、时间范围或分析参数，再重新执行任务。
6. 报告无法导出：确认报告记录已生成，浏览器未拦截下载，并检查本地下载目录。
7. 截图页面信息不一致：重新核对软件名称、版本号和浏览器地址，必要时先修改系统设置后再截图。
8. Word 转 PDF 后版式变化：先检查字体、页边距和图片尺寸，再导出 PDF。

## 十一、验收检查

1. 登录页可以正常打开，并能使用管理员账号进入系统。
2. 首页能够显示统计数据、图表或业务概览。
3. 主要业务页面可以查看演示数据，并能完成查询、分析或报告操作。
4. 系统设置页面可以查看基础配置。
5. 前端页面和后端服务能够在本地环境中稳定运行。
6. 操作手册、截图说明、源代码材料中的软件名称和版本号保持一致。
"""


def build_screenshot_checklist(scan: ProjectScan, metadata: ProjectMetadata) -> str:
    screenshot_modules = [
        item for item in scan.module_details if item.kind == "前端页面"
    ] or scan.module_details[:12]
    module_items = "\n".join(
        f"- {index:02d}-{module.title}.png：列表页、详情页或分析结果页完整浏览器截图一张。"
        for index, module in enumerate(screenshot_modules, start=1)
    )
    return f"""# {scan.project_name} 截图清单

## 必备截图

- 登录页：显示软件名称、账号密码输入框。
- 首页仪表盘：显示核心统计卡片、图表或业务概览。
- 左侧菜单：显示完整功能模块。
- 数据管理页：显示演示数据列表和新增/编辑入口。
- 分析结果页：显示算法、评分、趋势或报告结果。
- 报告导出页：显示报告生成或导出按钮。
- 系统设置页：显示基础配置或账号信息。

## 模块截图建议

{module_items}

## 截图要求

- 网页类软件截图应保留完整浏览器窗口，包含浏览器地址栏。
- 地址栏建议使用 `{metadata.browser_url}` 或本地地址，不建议出现无关真实域名。
- 截图中软件名称、版本号、日期、账号和主体名称应与申请资料一致。
- 不截取开发工具、命令行窗口、空白页、报错页和局部碎片图。
- 截图文件名建议按 `01-登录页.png`、`02-首页仪表盘.png` 顺序命名。
"""


def _screenshot_row(index: int, title: str, focus: str, purpose: str) -> str:
    return f"| {index:02d} | {title} | {focus} | {purpose} |"


def _screenshot_focus(module: ModuleInfo) -> tuple[str, str]:
    title = module.title
    terms = "、".join(module.visible_terms[:4])
    visible = terms or "页面标题、列表数据、主要按钮和结果区域"

    if "登录" in title:
        return (
            "显示软件名称、用户名输入框、密码输入框和登录按钮",
            "证明软件具备独立入口和用户登录界面",
        )
    if "仪表盘" in title or "首页" in title:
        return (
            f"显示{visible}，画面中保留左侧菜单",
            "证明系统进入后能够展示总体业务数据",
        )
    if "设置" in title:
        return (
            f"显示{visible}，保留保存或配置项区域",
            "证明系统具备基础参数维护功能",
        )
    if "报告" in title:
        return (
            f"显示{visible}，保留查看、生成或导出按钮",
            "证明系统具备结果归档和报告管理功能",
        )
    if any(key in title for key in ("分析", "详情", "排名", "高价值")):
        return (
            f"显示{visible}，保留分析结果、评分、趋势或排名数据",
            "证明系统具备核心计算和结果展示功能",
        )
    return (
        f"显示{visible}，至少包含一条业务数据记录和页面操作按钮",
        "证明系统具备业务数据维护和查询功能",
    )


def build_screenshot_guide(scan: ProjectScan, metadata: ProjectMetadata) -> str:
    modules = [
        item for item in scan.module_details if item.kind == "前端页面"
    ] or scan.module_details[:12]

    rows: list[str] = [
        "| 序号 | 截图名称 | 画面要求 | 说明用途 |",
        "| --- | --- | --- | --- |",
    ]
    for index, module in enumerate(modules[:12], start=1):
        focus, purpose = _screenshot_focus(module)
        rows.append(_screenshot_row(index, module.title, focus, purpose))

    module_table = "\n".join(rows)
    return f"""# {scan.project_name} 截图说明

## 一、软件版本

{scan.project_name} {metadata.version}

## 二、截图用途

本说明用于整理软件著作权登记材料中的系统运行截图。截图应覆盖登录入口、首页概览、主要业务页面、核心分析结果、报告导出和系统设置等功能，能够证明软件已经形成可运行的界面和完整操作流程。

## 三、截图准备

1. 先启动后端服务，再启动前端页面服务。
2. 使用浏览器访问系统地址 `{metadata.browser_url}`，登录账号为 {metadata.login_account}，密码由申请人现场填写/脱敏处理。
3. 浏览器缩放建议保持 100%，窗口宽度建议不低于 1366 像素。
4. 截图时保留完整浏览器界面，特别是地址栏、页面标题、左侧菜单、主要数据区域和操作按钮。
5. 不要截取开发工具、命令行窗口、空白页面、错误提示页面或被弹窗遮挡的页面。
6. 若地址栏出现软件名、版本号、日期或域名，应与申请表和说明书保持一致；无法确认备案主体时优先使用 localhost 或 127.0.0.1。

## 四、截图明细

{module_table}

## 五、文件命名建议

截图文件建议按页面顺序命名，例如 `01-登录页.png`、`02-首页仪表盘.png`、`03-数据管理页.png`。同一页面如果需要展示不同状态，可在文件名后补充状态说明，例如 `05-来源分析-结果页.png`。

## 六、审核前检查

1. 截图中的软件名称、页面标题与申请的软件名称保持一致。
2. 每张截图都能看出该页面属于本系统，不使用空白或无数据页面。
3. 核心业务页面至少展示一条业务数据或一组分析结果。
4. 操作手册中提到的主要页面，截图材料中应尽量覆盖。
5. 若截图中出现日期、账号或主体名称，应与申请资料保持一致。
6. 截图粘贴到操作手册后，图片下方应补充“图X 页面名称”形式的图题，并按顺序连续编号。
"""


def build_application_info(scan: ProjectScan, metadata: ProjectMetadata) -> str:
    return f"""# {scan.project_name} 申请信息占位表

| 字段 | 待填写内容 |
| --- | --- |
| 软件全称 | {scan.project_name} |
| 软件简称 | 可不填或填写业务简称 |
| 版本号 | {metadata.version} |
| 著作权人 | {metadata.owner} |
| 软件分类 | {metadata.software_category} |
| 开发完成日期 | {metadata.completion_date} |
| 发表状态 | {metadata.publish_status} |
| 首次发表日期 | {metadata.first_publish_date} |
| 开发方式 | {metadata.development_method} |
| 权利取得方式 | {metadata.rights_acquisition} |
| 硬件环境 | 普通 PC 或服务器 |
| 软件环境 | Windows/macOS/Linux、Python 3.10+、Node.js、SQLite |
| 编程语言 | {", ".join(scan.languages.keys())} |
| 源代码行数 | {scan.source_lines} |
| 默认访问地址 | {metadata.browser_url} |
| 默认登录账号 | {metadata.login_account} |

## 人工确认项

- 著作权人名称、证件号码、地址、联系人。
- 开发完成日期不要晚于申请日期。
- 若选择已发表，需要补充首次发表日期和发表地点。
- 软件名称、版本号需与说明书、操作手册、截图保持一致。
- 申请表声明、签章页和上传材料需由申请人按真实情况确认。
"""


def build_submission_issues(
    scan: ProjectScan,
    metadata: ProjectMetadata,
    code_materials: list[CodeMaterial],
) -> list[SubmissionIssue]:
    issues: list[SubmissionIssue] = []
    if not metadata.owner or metadata.owner == "著作权人":
        issues.append(
            SubmissionIssue("待确认", "著作权人", "填写准确的个人或公司主体名称。")
        )
    if metadata.completion_date in ("", "待确认"):
        issues.append(
            SubmissionIssue(
                "待确认", "开发完成日期", "填写真实完成日期，且不要晚于申请日期。"
            )
        )
    if metadata.publish_status != "未发表" and metadata.first_publish_date in (
        "",
        "未发表",
        "待确认",
    ):
        issues.append(
            SubmissionIssue(
                "待确认", "首次发表日期", "已发表软件需要补充首次发表日期和发表地点。"
            )
        )
    if scan.source_lines < 300:
        issues.append(
            SubmissionIssue(
                "提示",
                "代码规模",
                "项目源码较少，提交前确认是否已包含完整前后端核心代码。",
            )
        )
    if not any(item.kind == "前端页面" for item in scan.module_details):
        issues.append(
            SubmissionIssue(
                "提示",
                "截图材料",
                "未识别到前端页面，请人工确认截图是否能覆盖主要功能。",
            )
        )
    if "frontend/package.json" not in scan.entrypoints:
        issues.append(
            SubmissionIssue(
                "提示",
                "前端启动",
                "未识别到 frontend/package.json，请在操作手册中补充实际启动方式。",
            )
        )
    if not any(
        item in scan.entrypoints for item in ("backend/main.py", "backend/app.py")
    ):
        issues.append(
            SubmissionIssue(
                "提示",
                "后端启动",
                "未识别到后端 main/app 入口，请在操作手册中补充实际启动方式。",
            )
        )
    if not code_materials:
        issues.append(SubmissionIssue("风险", "无正式源码", "请补充源程序，配置文件不计入源码。"))
    elif len(code_materials[0].lines) < MIN_CODE_MATERIAL_LINES:
        issues.append(
            SubmissionIssue(
                "提示",
                "源代码材料",
                "代码材料行数偏少，若项目文件遗漏应先补齐后重新生成。",
            )
        )
    return issues


def build_submission_check(
    scan: ProjectScan,
    metadata: ProjectMetadata,
    code_materials: list[CodeMaterial],
    issues: list[SubmissionIssue],
) -> str:
    issue_rows = (
        "\n".join(
            f"| {issue.level} | {issue.item} | {issue.suggestion} |" for issue in issues
        )
        or "| 通过 | 基础检查 | 未发现必须补充项，仍需人工按真实情况复核。 |"
    )
    code_rows = "\n".join(
        f"| {item.label} | {len(item.lines)} | {len(item.source_files)} |"
        for item in code_materials
    )
    return f"""# {scan.project_name} 提交前检查

## 一、申请字段核对

| 字段 | 当前值 |
| --- | --- |
| 软件名称 | {scan.project_name} |
| 版本号 | {metadata.version} |
| 软件分类 | {metadata.software_category} |
| 著作权人 | {metadata.owner} |
| 权利取得方式 | {metadata.rights_acquisition} |
| 开发方式 | {metadata.development_method} |
| 开发完成日期 | {metadata.completion_date} |
| 发表状态 | {metadata.publish_status} |
| 首次发表日期 | {metadata.first_publish_date} |

## 二、代码材料核对

| 材料 | 行数 | 来源文件数 |
| --- | ---: | ---: |
{code_rows}

## 三、自动检查结果

| 级别 | 项目 | 建议 |
| --- | --- | --- |
{issue_rows}

## 四、提交前人工复核

1. 申请表、说明书、操作手册、截图说明和源代码材料中的软件名称、版本号保持一致。
2. 代码材料应来自当前项目源码，提交前确认没有临时文件、无关第三方依赖目录和个人敏感信息。
3. 网页截图应保留浏览器地址栏，避免局部截图、遮挡截图和无数据页面。
4. 操作手册中的截图编号应连续，图题应与正文提到的功能模块一致。
5. 签章页、声明内容和主体信息应由申请人按真实情况确认后再提交。
"""


def _output_path(root: Path, output: str | Path) -> Path:
    destination = Path(output).resolve()
    if not root.is_dir() or destination.is_relative_to(root):
        raise ValueError("Use a valid input directory and place output outside it")
    return destination


_SENSITIVE = {
    "内网 IP": re.compile(r"\b192\.168(?:\.\d{1,3}){2}\b"),
    "个人手机号": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "明文密码/API Token": re.compile(
        r"(?i)(?:password|passwd|pwd|密码|(?:api|access|auth)[_-]?(?:key|token)|token|secret)"
        r"[\"']?\s*[:=]\s*[\"']?[^\s\"'{}]+|\bBearer\s+\S+|\bsk-[\w-]{12,}"
    ),
}


def _security_issues(root: Path, scan: ProjectScan) -> list[SubmissionIssue]:
    findings = []
    for item in scan.files:
        text = _source_text(root, item)
        for label, pattern in _SENSITIVE.items():
            match = pattern.search(text)
            if match:
                number = text.count("\n", 0, match.start()) + 1
                findings.append(SubmissionIssue("风险", label, f"{item.path}:{number}，请核对并脱敏。"))
    return findings


def _style_audit(root: Path, scan: ProjectScan) -> str:
    try:
        from detect_ai import copyright_check
    except ModuleNotFoundError as error:
        if error.name == "detect_ai":
            return "未安装 detect-ai，跳过风格体检"
        return "detect-ai 依赖缺失，风格体检未完成"
    except ImportError:
        copyright_check = None
    try:
        if copyright_check is not None:
            preflight_fn = getattr(copyright_check, "preflight", None)
            if callable(preflight_fn):
                result = preflight_fn(root)
                if isinstance(result, dict):
                    summary = result.get("summary", {})
                    quality = result.get("quality", {})
                    findings = result.get("findings", [])
                    avg = quality.get("average_score") if quality.get("scored_files") else "N/A"
                    return (
                        f"detect-ai v0.2.0 前置体检：扫描源码 {summary.get('files_scanned', 0)} 个文件，"
                        f"非空 {summary.get('nonempty_lines', 0)} 行（建议：{summary.get('recommendation', '待核对')}）；"
                        f"质量有效文件 {quality.get('scored_files', 0)} 个，均分 {avg}，"
                        f"人工复核线索 {len(findings)} 条。"
                    )
                return str(result)
            check = getattr(copyright_check, "check_project", None)
            if callable(check):
                return str(check(root))
            if callable(copyright_check):
                return str(copyright_check(root))
        from detect_ai.analyzer import Analyzer

        analyzer = Analyzer()
        rows = []
        for item in _select_code_material_files(scan):
            if item.language == "Python":
                report = analyzer.analyze_source(_source_text(root, item), item.path)
                result = report.overall_score if report.status == "ok" else report.status
                rows.append(f"- {item.path}: {result}")
        return "detect-ai Analyzer\n" + ("\n".join(rows) or "没有可体检的 Python 源码")
    except (ImportError, AttributeError, OSError, ValueError, RuntimeError, TypeError) as error:
        return f"detect-ai 风格体检失败（{type(error).__name__}）"


def write_material_pack(
    root: str | Path,
    output: str | Path,
    software_name: str | None = None,
    version: str = "V1.0",
    owner: str = "著作权人",
    max_source_lines: int = 3000,
    completion_date: str = "待确认",
    publish_status: str = "未发表",
    first_publish_date: str | None = None,
    development_method: str = "独立开发",
    rights_acquisition: str = "原始取得",
    software_category: str = "应用软件",
    browser_url: str = "http://localhost:5173",
    login_account: str = "admin",
    login_password: str = "",
    metadata: ProjectMetadata | None = None,
    pdf: bool = False,
    duplicates: list[dict[str, str]] | None = None,
    _scan: ProjectScan | None = None,
) -> dict[str, str]:
    root_path = Path(root).resolve()
    output_path = _output_path(root_path, output)
    if output_path.exists() and any(output_path.iterdir()):
        raise ValueError("Choose an empty output directory to avoid overwriting materials")
    draft_path = output_path / "草稿"
    formal_path = output_path / "正式资料"
    output_path.mkdir(parents=True, exist_ok=True)
    draft_path.mkdir(parents=True, exist_ok=True)
    formal_path.mkdir(parents=True, exist_ok=True)

    metadata = _resolve_metadata(
        root_path.name,
        metadata=metadata,
        software_name=software_name,
        version=version,
        owner=owner,
        completion_date=completion_date,
        publish_status=publish_status,
        first_publish_date=first_publish_date,
        development_method=development_method,
        rights_acquisition=rights_acquisition,
        software_category=software_category,
        browser_url=browser_url,
        login_account=login_account,
        login_password=login_password,
    )
    scan = _scan or scan_project(root_path, metadata.software_name)
    source_doc = build_source_document(root_path, scan, max_source_lines)
    description = build_software_description(scan, metadata)

    def redact(value: str) -> str:
        if metadata.login_password:
            return value.replace(metadata.login_password, "由申请人现场填写/脱敏处理")
        return value

    manual = redact(build_operation_manual(scan, metadata))
    application_info = build_application_info(scan, metadata)
    screenshot_checklist = redact(build_screenshot_checklist(scan, metadata))
    screenshot_guide = redact(build_screenshot_guide(scan, metadata))
    code_materials = build_code_materials(root_path, scan)
    issues = build_submission_issues(scan, metadata, code_materials)
    issues.extend(_security_issues(root_path, scan))
    for duplicate in duplicates or []:
        detail = f"{duplicate['file']} ↔ {duplicate['project']}/{duplicate['other_file']} ({duplicate['sha256']})"
        issues.append(SubmissionIssue("风险", "跨项目 SHA-256 重复", detail))
    submission_check = build_submission_check(scan, metadata, code_materials, issues)
    submission_check += "\n## 五、风格体检\n\n" + _style_audit(root_path, scan) + "\n"
    safe_name = _safe_file_name(scan.project_name)

    written: dict[str, str] = {}
    pdf_info = None
    if pdf and code_materials:
        from .pdf_exporter import export_source_pdf

        selected = _select_code_material_files(scan)
        destination = formal_path / f"{safe_name}-源程序.pdf"
        pdf_info = export_source_pdf(
            destination, scan.project_name, metadata.version,
            (line for item in selected for line in _source_text(root_path, item).splitlines()),
            {item.path: item.sha256 for item in selected},
        )
        written[f"正式资料/{destination.name}"] = str(destination)
    public_metadata = asdict(metadata)
    public_metadata.pop("login_password")
    if pdf_info:
        for key in ("first_line", "last_line"):
            if any(pattern.search(pdf_info[key]) for pattern in _SENSITIVE.values()):
                pdf_info[key] = "已脱敏"
    manifest = {
        "scan": asdict(scan),
        "metadata": public_metadata,
        "pdf": pdf_info,
        "duplicates": duplicates or [],
        "code_materials": [
            {"label": part.label, "source_files": part.source_files} for part in code_materials
        ],
        "issues": [asdict(issue) for issue in issues],
    }

    def redact_fields(value):
        if isinstance(value, dict):
            return {key: redact_fields(item) for key, item in value.items()}
        if isinstance(value, list):
            return [redact_fields(item) for item in value]
        if isinstance(value, str) and not re.fullmatch(r"[a-f0-9]{64}", value):
            return redact(value)
        return value

    root_files = {
        "00-材料清单.md": _build_checklist(scan, metadata),
        "03-源代码文档.txt": source_doc,
        "05-截图清单.md": screenshot_checklist,
        "05-截图说明.md": screenshot_guide,
        "06-申请信息占位表.md": application_info,
        "07-提交前检查.md": submission_check,
        "manifest.json": json.dumps(
            redact_fields(manifest) if metadata.login_password else manifest,
            ensure_ascii=False, indent=2,
        ),
    }
    draft_files = {
        "01-软件说明书.md": description,
        "02-操作手册.md": manual,
        "05-截图清单.md": screenshot_checklist,
        "05-截图说明.md": screenshot_guide,
        "06-申请信息占位表.md": application_info,
        "07-提交前检查.md": submission_check,
    }
    formal_files = {
        "申请表信息.txt": application_info,
        "生成报告.md": _build_report(scan, metadata, code_materials, issues),
    }

    for name, content in root_files.items():
        (output_path / name).write_text(content, encoding="utf-8")
        written[name] = str(output_path / name)

    for name, content in draft_files.items():
        (draft_path / name).write_text(content, encoding="utf-8")
        written[f"草稿/{name}"] = str(draft_path / name)

    for name, content in formal_files.items():
        (formal_path / name).write_text(content, encoding="utf-8")
        written[f"正式资料/{name}"] = str(formal_path / name)

    csv_path = output_path / "04-项目结构与代码统计.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["文件路径", "类型", "行数", "大小字节"])
        for item in scan.files:
            writer.writerow([item.path, item.language, item.lines, item.size_bytes])
    written[csv_path.name] = str(csv_path)

    _write_markdown_docx(description, formal_path / f"{safe_name}_软件说明书.docx")
    written[f"正式资料/{safe_name}_软件说明书.docx"] = str(
        formal_path / f"{safe_name}_软件说明书.docx"
    )
    _write_markdown_docx(manual, formal_path / f"{safe_name}_操作手册.docx")
    written[f"正式资料/{safe_name}_操作手册.docx"] = str(
        formal_path / f"{safe_name}_操作手册.docx"
    )
    _write_markdown_docx(screenshot_guide, formal_path / f"{safe_name}_截图说明.docx")
    written[f"正式资料/{safe_name}_截图说明.docx"] = str(
        formal_path / f"{safe_name}_截图说明.docx"
    )

    for material in code_materials:
        code_text = _build_code_text(scan, material)
        draft_code = draft_path / f"{material.filename_stem}.txt"
        draft_code.write_text(code_text, encoding="utf-8")
        written[f"草稿/{draft_code.name}"] = str(draft_code)

        formal_code = formal_path / f"{safe_name}-{material.filename_stem}.docx"
        _write_code_docx(scan, material, formal_code, metadata.version)
        written[f"正式资料/{formal_code.name}"] = str(formal_code)

    return written


def write_batch_material_packs(
    root: str | Path,
    output: str | Path,
    version: str = "V1.0",
    owner: str = "著作权人",
    max_source_lines: int = 3000,
    completion_date: str = "待确认",
    publish_status: str = "未发表",
    first_publish_date: str | None = None,
    development_method: str = "独立开发",
    rights_acquisition: str = "原始取得",
    software_category: str = "应用软件",
    browser_url: str = "http://localhost:5173",
    login_account: str = "admin",
    login_password: str = "",
    config: str | Path | MaterialConfig | None = None,
    pdf: bool = False,
) -> dict[str, dict[str, str]]:
    root_path = Path(root).resolve()
    output_path = _output_path(root_path, output)
    projects = [
        child for child in sorted(root_path.iterdir()) if _include_dir(child, root_path) and _looks_like_project(child)
    ]
    fallback = ProjectMetadata(
        version=version,
        owner=owner,
        completion_date=completion_date,
        publish_status=publish_status,
        first_publish_date=first_publish_date
        or ("未发表" if publish_status == "未发表" else "待确认"),
        development_method=development_method,
        rights_acquisition=rights_acquisition,
        software_category=software_category,
        browser_url=browser_url,
        login_account=login_account,
        login_password=login_password,
    )
    if isinstance(config, MaterialConfig):
        material_config = config
    elif config is not None:
        material_config = load_material_config(config, fallback)
    else:
        material_config = MaterialConfig(defaults=fallback, projects={})

    results: dict[str, dict[str, str]] = {}
    summary_rows: list[dict[str, Any]] = []
    scans = {}
    metadata_by_project = {}
    by_hash: dict[str, list[tuple[str, str]]] = {}
    for project in projects:
        metadata = _metadata_for_project(project, material_config)
        metadata_by_project[project] = metadata
        scans[project] = scan_project(project, metadata.software_name)
        for item in _select_code_material_files(scans[project]):
            by_hash.setdefault(item.sha256, []).append((project.name, item.path))
    for project in projects:
        metadata = metadata_by_project[project]
        scan = scans[project]
        duplicates = [
            {"file": item.path, "sha256": item.sha256, "project": other, "other_file": filename}
            for item in _select_code_material_files(scan)
            for other, filename in by_hash[item.sha256] if other != project.name
        ]
        base = _safe_dir_name(metadata.software_name or project.name)
        target = output_path / base
        suffix = 1
        while target.exists() or target.is_symlink():
            suffix += 1
            target = output_path / f"{base}-{suffix}"
        target.mkdir(parents=True)
        results[project.name] = write_material_pack(
            project,
            target,
            max_source_lines=max_source_lines,
            metadata=metadata,
            pdf=pdf,
            duplicates=duplicates,
            _scan=scan,
        )
        manifest_path = Path(results[project.name]["manifest.json"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        summary_rows.append(
            {
                "project_dir": project.name,
                "software_name": metadata.software_name or project.name,
                "version": metadata.version,
                "owner": metadata.owner,
                "completion_date": metadata.completion_date,
                "files": str(manifest["scan"]["total_files"]),
                "lines": str(scan.source_lines),
                "duplicates": duplicates,
                "issues": str(len(manifest["issues"])),
                "output": str(target),
            }
        )

    output_path.mkdir(parents=True, exist_ok=True)
    summary_csv = output_path / "批量生成汇总.csv"
    summary_json = output_path / "批量生成汇总.json"
    if any(path.is_symlink() or path.resolve().parent != output_path for path in (summary_csv, summary_json)):
        raise ValueError("Unsafe summary path")
    with summary_csv.open("w", newline="", encoding="utf-8-sig") as handle:
        fieldnames = [
            "project_dir",
            "software_name",
            "version",
            "owner",
            "completion_date",
            "files",
            "lines",
            "issues",
            "output",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(summary_rows)

    summary_json.write_text(
        json.dumps(summary_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return results


def _build_report(
    scan: ProjectScan,
    metadata: ProjectMetadata,
    code_materials: list[CodeMaterial],
    issues: list[SubmissionIssue],
) -> str:
    code_rows = "\n".join(
        f"- {material.label}：{len(material.lines)} 行，来源文件 {len(material.source_files)} 个"
        for material in code_materials
    )
    issue_rows = (
        "\n".join(
            f"- {issue.level}｜{issue.item}：{issue.suggestion}" for issue in issues
        )
        or "- 基础检查未发现必须补充项。"
    )
    return f"""# {scan.project_name} 生成报告

## 生成结果

- 软件名称：{scan.project_name}
- 版本号：{metadata.version}
- 著作权人：{metadata.owner}
- 源码/配置文件数：{scan.total_files}
- 源码/配置总行数：{scan.total_lines}
- 主要语言：{", ".join(scan.languages.keys())}
- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## 代码材料

{code_rows}

## 提交前检查提示

{issue_rows}

## 注意事项

- 代码材料来自本地项目源码，并优先选取业务逻辑、业务接口和业务页面；完整文件统计见项目结构 CSV。
- 提交前仍需人工核对软件名称、版本号、著作权人和日期。
- 操作手册已生成基础版 Word，可按实际截图和页面内容继续补图。
- 官网提交通常需要把 Word 文档另存或导出为 PDF。
"""


def _build_checklist(scan: ProjectScan, metadata: ProjectMetadata) -> str:
    modules = "\n".join(f"- {item}" for item in scan.modules[:20])
    return f"""# {scan.project_name} 软著材料清单

## 已生成材料

- `01-软件说明书.md`
- `02-操作手册.md`
- `03-源代码文档.txt`
- `04-项目结构与代码统计.csv`
- `05-截图清单.md`
- `05-截图说明.md`
- `06-申请信息占位表.md`
- `07-提交前检查.md`
- `manifest.json`

## 申请字段

- 软件名称：{scan.project_name}
- 版本号：{metadata.version}
- 著作权人：{metadata.owner}
- 开发完成日期：{metadata.completion_date}
- 发表状态：{metadata.publish_status}

## 项目统计

- 源码/配置文件数：{scan.total_files}
- 源码/配置总行数：{scan.total_lines}
- 主要语言：{", ".join(scan.languages.keys())}

## 模块清单

{modules}

## 还需人工补充

- 软件著作权登记申请表中的主体信息。
- 软件首次发表日期、开发完成日期。
- 系统运行截图和登录截图。
- 著作权人营业执照或身份证明材料。
"""
