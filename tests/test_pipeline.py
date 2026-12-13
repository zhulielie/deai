import ast
import builtins
import datetime
import io
import json
import keyword
import runpy
import shlex
import sys
from types import ModuleType
from zipfile import ZipFile

import pytest

from deai.cli import main
from deai.git_forger import write_forge_script
from deai.languages.python import PYTHON_NAME_POOLS, humanize_python, normalize_python
from deai.softcopyright import (
    build_code_materials,
    load_material_config,
    scan_project,
    write_batch_material_packs,
    write_material_pack,
)
from deai.styles import STYLES


@pytest.mark.parametrize("style", STYLES.values(), ids=STYLES.keys())
def test_bindings_and_operators(style, tmp_path):
    source = """from dataclasses import dataclass
counter = 0
@dataclass
class Item:
    label: str
    value: int = 4
class Empty:
    'doc'
def empty():
    'doc'
def run(flag, /, name='foo', *args, step=1, **kwargs) -> int:
    global counter
    counter += 1
    count: int = 1
    count += step
    if flag:
        value = count << 2
    else:
        value = count ** 3
    assert (same := value >> 1) == 4 and same != 3 and 1 <= same >= 2
    return Item(name, value // 2), counter, args, kwargs
def closure():
    total = 1
    def update():
        nonlocal total
        total += 2
    update()
    return total
"""
    for seed in range(12):
        script = tmp_path / "example.py"
        script.write_text(humanize_python(source, style, seed), encoding="utf8")
        namespace = runpy.run_path(str(script))
        for flag in (True, False):
            item, count, args, kwargs = namespace["run"](flag, "ok", 7, step=1, key=2)
            assert (item.label, item.value, args, kwargs) == ("ok", 4, (7,), {"key": 2})
            assert count == (1 if flag else 2)
        assert namespace["closure"]() == 3
        assert namespace["empty"]() is None


def test_normalize_preserves_literals_and_comments():
    source = 'def show(name: str):  \r\n    # 中文说明  \r\n    return """abc  \n\n\n\n中文"""\n\n\n\n'
    result = normalize_python(source)
    assert ast.dump(ast.parse(result)) == ast.dump(ast.parse(source))
    assert "# 中文说明\n" in result and "\r" not in result and result.endswith('"""\n')
    assert normalize_python(result) == result
    for pool in PYTHON_NAME_POOLS.values():
        assert not any(
            keyword.iskeyword(name) or hasattr(builtins, name) for name in pool
        )


def test_cli_and_shell(tmp_path, monkeypatch, capsys):
    assert main([]) == 2
    assert main(["humanize", str(tmp_path / "missing")]) == 2
    assert main(["humanize", "--help"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"source": "print('中文')", "api_key": "hidden"})),
    )
    assert main(["humanize", "--stdin"]) == 0
    output = json.loads(capsys.readouterr().out)["output"]
    assert "中文" in output and "hidden" not in output
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert main(["humanize", "--stdin"]) == 2
    target = tmp_path / "commands.sh"
    message = "a' ; $(echo unsafe) `date`"
    write_forge_script(
        [{"message": message, "datetime": datetime.datetime(2020, 1, 1)}],
        str(target),
        message,
    )
    assert target.read_text(encoding="utf-8").count(shlex.quote(message)) == 2


@pytest.mark.parametrize("size", [2951, 3000, 3001])
def test_exact_source_boundary(tmp_path, size):
    (tmp_path / "a.py").write_text("a = 1\n" * 1500)
    (tmp_path / "b.py").write_text("b = 2\n" * (size - 1500))
    materials = build_code_materials(tmp_path, scan_project(tmp_path))
    if size <= 3000:
        assert [part.label for part in materials] == ["全部"]
    else:
        assert [part.source_files for part in materials] == [["a.py"], ["b.py"]]
        assert all(len(part.lines) == 1500 for part in materials)


def test_pruning_encodings_and_dedup(tmp_path):
    root = tmp_path / "src"
    root.mkdir()
    for name in (
        "Vendor",
        "THIRD_PARTY",
        "Node_Modules",
        "OUT",
        "build",
        ".Venv",
        "_Baseline_2",
        "miniprogram_npm",
        "dist",
    ):
        (root / name).mkdir()
        (root / name / "bad.py").write_text("ignore")
    for name in ("a.MIN.js", "b.bundle.JS"):
        (root / name).write_text("ignore")
    (root / "notes.txt").write_text("not code")
    (root / "config.json").write_text("{}", encoding="utf-8-sig")
    assert not build_code_materials(root, scan_project(root))
    assert load_material_config(root / "config.json").defaults.login_password == ""
    for name in ("one.pyw", "two.pyw"):
        (root / name).write_text("# 中文", encoding="utf-8-sig")
    (root / "code.kt").write_bytes("// 测试".encode("gb18030"))
    scan = scan_project(root)
    assert scan.source_lines == 2 and scan.total_files == 4
    material = build_code_materials(root, scan)[0]
    assert "# 中文" in material.lines and "// 测试" in material.lines
    assert "not code" not in material.lines
    with pytest.raises(ValueError):
        write_material_pack(root, root / "out")
    with pytest.raises(ValueError):
        write_batch_material_packs(root, root / "out")


def test_cross_project_pdf_and_secrets(tmp_path, monkeypatch):
    pytest.importorskip("reportlab")
    monkeypatch.setitem(sys.modules, "detect_ai", None)
    root = tmp_path / "projects"
    output = tmp_path / "packs"
    config = tmp_path / "batch.json"
    secret = "Hidden-123!"
    config.write_text(
        json.dumps(
            {
                "defaults": {"login_password": secret},
                "projects": {
                    name: {"software_name": "同名"} for name in ("first", "second")
                },
            }
        ),
        encoding="utf-8-sig",
    )
    for name in ("first", "second"):
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "main.py").write_text(
            f'password = "{secret}"\n# 192.168.1.2 13812345678\n', encoding="utf8"
        )
    assert (
        main(
            [
                "softcopy-batch",
                str(root),
                "-o",
                str(output),
                "--config",
                str(config),
                "--pdf",
            ]
        )
        == 1
    )
    rows = json.loads((output / "批量生成汇总.json").read_text(encoding="utf8"))
    assert len(rows) == 2 and rows[0]["output"] != rows[1]["output"]
    for row in rows:
        from pathlib import Path

        folder = Path(row["output"])
        assert row["duplicates"][0]["project"] != row["project_dir"]
        report = (folder / "07-提交前检查.md").read_text(encoding="utf8")
        for marker in (
            "跨项目",
            "内网 IP",
            "个人手机号",
            "明文密码",
            "未安装 detect-ai，跳过风格体检",
        ):
            assert marker in report
        manifest = (folder / "manifest.json").read_text(encoding="utf8")
        assert secret not in manifest and secret not in report
        assert (
            json.loads(manifest)["pdf"]["files_sha256"]["main.py"]
            == row["duplicates"][0]["sha256"]
        )
        for name in ("操作手册", "截图说明"):
            with ZipFile(folder / "正式资料" / f"同名_{name}.docx") as document:
                assert secret.encode() not in document.read("word/document.xml")


def test_optional_audit_and_single_cli(tmp_path, monkeypatch):
    module = ModuleType("detect_ai")
    module.copyright_check = lambda root: f"reviewed {root.name}"
    monkeypatch.setitem(sys.modules, "detect_ai", module)
    project = tmp_path / "src"
    project.mkdir()
    (project / "demo.py").write_text("print(1)")
    output = tmp_path / "pack"
    assert main(["softcopy", str(project), "-o", str(output)]) == 0
    assert "reviewed src" in (output / "07-提交前检查.md").read_text(encoding="utf8")


@pytest.mark.parametrize("count", [52, 53, 3120, 3121, 3290])
def test_pdf_physical_pages(tmp_path, count):
    pytest.importorskip("reportlab")
    pymupdf = pytest.importorskip("pymupdf")
    from deai.pdf_exporter import export_source_pdf

    path = tmp_path / "listing.pdf"
    lines = [f"row_{index}  # 中文" for index in range(count)]
    info = export_source_pdf(path, "测试软件", "V1.0", ["", *lines, "  "], {})
    assert info["total_raw_lines"] == count + 2 and info["total_wrapped_lines"] == count
    pages = [lines[start : start + 52] for start in range(0, count, 52)]
    if len(pages) > 60:
        pages = pages[:30] + pages[-30:]
    with pymupdf.open(path) as document:
        assert len(document) == info["pdf_pages"] == len(pages)
        for number, page in enumerate(document, 1):
            assert page.rect.width == pytest.approx(595.28, abs=0.1)
            assert page.rect.height == pytest.approx(841.89, abs=0.1)
            assert page.get_text().splitlines() == [
                "测试软件 V1.0",
                str(number),
                *pages[number - 1],
            ]
    info = export_source_pdf(path, "测试", "V1", ["中" * 300] * 20, {})
    assert info["total_wrapped_lines"] > 52 and info["pdf_pages"] > 1


def test_unsafe_source_and_output(tmp_path, monkeypatch):
    from pathlib import Path

    project = tmp_path / "project"
    project.mkdir()
    excluded = project / "external.py"
    excluded.write_text("outside = True")
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == excluded or original(path))
    assert not scan_project(project).files
    output = tmp_path / "out"
    assert main(["softcopy", str(project), "-o", str(output), "--pdf"]) == 1
    assert not list(output.rglob("*.pdf"))
    assert main(["softcopy", str(project), "-o", str(output)]) == 2


def test_single_pdf_and_token(tmp_path):
    pytest.importorskip("reportlab")
    root = tmp_path / "app"
    root.mkdir()
    (root / "main.py").write_text('api_token = "private_token"')
    output = tmp_path / "output"
    assert main(["softcopy", str(root), "-o", str(output), "--pdf"]) == 1
    assert len(list(output.rglob("*.pdf"))) == 1
    assert "private_token" not in (output / "manifest.json").read_text(encoding="utf8")
    assert "API Token" in (output / "07-提交前检查.md").read_text(encoding="utf8")
