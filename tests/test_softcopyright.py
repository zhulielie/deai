"""Tests for software copyright material generation."""

from pathlib import Path

from deai.softcopyright import (
    build_code_materials,
    scan_project,
    write_batch_material_packs,
    write_material_pack,
)


def _write_sample_project(root: Path) -> None:
    backend = root / "backend"
    frontend_views = root / "frontend" / "src" / "views"
    backend.mkdir(parents=True)
    frontend_views.mkdir(parents=True)

    (backend / "main.py").write_text(
        "from fastapi import FastAPI\n\napp = FastAPI()\n\n@app.get('/api/dashboard')\ndef dashboard():\n    return {'total': 3}\n",
        encoding="utf-8",
    )
    (frontend_views / "Dashboard.vue").write_text(
        "<template><main>Dashboard</main></template>\n<script setup>\nconst title = 'Dashboard'\n</script>\n",
        encoding="utf-8",
    )
    (root / "package.json").write_text(
        '{"scripts":{"dev":"vite"},"dependencies":{"vue":"latest"}}',
        encoding="utf-8",
    )
    (root / "package-lock.json").write_text("should be skipped", encoding="utf-8")


def test_scan_project_collects_core_files(tmp_path):
    _write_sample_project(tmp_path)

    scan = scan_project(tmp_path, "测试系统")

    assert scan.project_name == "测试系统"
    assert scan.total_files == 3
    assert "backend/main.py" in [item.path for item in scan.files]
    assert "package-lock.json" not in [item.path for item in scan.files]
    assert "前端页面：Dashboard" in scan.modules
    assert "backend/main.py" in scan.entrypoints


def test_build_code_materials_returns_all_for_small_project(tmp_path):
    _write_sample_project(tmp_path)
    scan = scan_project(tmp_path)

    materials = build_code_materials(tmp_path, scan)

    assert len(materials) == 1
    assert materials[0].label == "全部"
    assert any("backend/main.py" in line for line in materials[0].lines)


def test_write_material_pack_outputs_formal_docx(tmp_path):
    project = tmp_path / "project"
    output = tmp_path / "materials"
    _write_sample_project(project)

    outputs = write_material_pack(
        project,
        output,
        software_name="测试系统",
        owner="测试公司",
    )

    assert (output / "00-材料清单.md").exists()
    assert (output / "04-项目结构与代码统计.csv").exists()
    assert (output / "草稿" / "01-软件说明书.md").exists()
    assert (output / "草稿" / "05-截图说明.md").exists()
    assert (output / "正式资料" / "测试系统_操作手册.docx").exists()
    assert (output / "正式资料" / "测试系统_截图说明.docx").exists()
    assert any(key.endswith("代码-全部.docx") for key in outputs)


def test_write_batch_material_packs_only_processes_project_dirs(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    first = root / "系统A"
    second = root / "系统B"
    other = root / "普通文件夹"
    _write_sample_project(first)
    _write_sample_project(second)
    other.mkdir()

    results = write_batch_material_packs(root, tmp_path / "out")

    assert set(results) == {"系统A", "系统B"}
