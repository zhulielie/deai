"""Web UI for deai — dual-engine (AST + AI) with ZIP batch support."""

from __future__ import annotations

import io
import os
import random
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path

# Allow imports from project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    send_file,
)

from deai.languages.python import humanize_python
from deai.styles import STYLES, pick_style

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 36 * 1024 * 1024
MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024


@app.errorhandler(500)
def internal_error(_error):
    return jsonify(ok=False, error="Processing failed"), 500


@app.errorhandler(413)
def too_large(_error):
    return jsonify(ok=False, error="Upload too large"), 413


def _resolve_style(style_name: str, seed: int | None):
    rng = random.Random(seed)
    if style_name == "random" or style_name not in STYLES:
        return pick_style(rng)
    return STYLES[style_name]


@app.route("/")
def index():
    return render_template("index.html", styles=list(STYLES.keys()))


@app.route("/api/humanize", methods=["POST"])
def api_humanize():
    data = request.get_json(force=True)
    if not isinstance(data, dict) or not isinstance(data.get("source"), str):
        return jsonify(ok=False, error="Source string required"), 400
    source = data["source"]
    style_name = data.get("style", "random")
    seed = data.get("seed")
    engine = data.get("engine", "ast")

    if seed is not None:
        try:
            seed = int(seed)
        except (ValueError, TypeError):
            seed = None

    style = _resolve_style(style_name, seed)

    try:
        result = _humanize_source(source, style, engine, seed, data)
        return jsonify({"ok": True, "result": result, "style_used": style.name})
    except SyntaxError as e:
        return jsonify({"ok": False, "error": f"Syntax error: {e}"}), 400
    except (ValueError, RuntimeError, ImportError, OSError):
        return internal_error(None)


def _humanize_source(source: str, style, engine: str, seed, config_dict):
    if engine == "ai":
        from deai.ai_humanizer import humanize_with_ai

        return humanize_with_ai(
            source,
            style,
            api_key=config_dict.get("api_key") or None,
            base_url=config_dict.get("base_url") or None,
            model=config_dict.get("model") or None,
            provider=config_dict.get("provider") or None,
        )
    return humanize_python(source, style, seed)


def _safe_extract_zip(archive: zipfile.ZipFile, destination: Path) -> None:
    root = Path(destination).resolve()
    entries = archive.infolist()
    if len(entries) > 500:
        raise ValueError("Too many files")
    total = 0
    seen = set()
    for entry in entries:
        if entry.flag_bits & 1:
            raise ValueError("Encrypted ZIP is unsupported")
        name = entry.orig_filename.replace("\\", "/")
        parts = name.removesuffix("/").split("/")
        if any(
            not part
            or part.endswith((".", " "))
            or ":" in part
            or "\0" in part
            or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", part)
            for part in parts
        ):
            raise ValueError("Unsafe ZIP path")
        target = root.joinpath(*parts)
        key = name.casefold().rstrip("/")
        if (
            key in seen
            or not target.resolve().is_relative_to(root)
            or stat.S_ISLNK(entry.external_attr >> 16)
        ):
            raise ValueError("Unsafe ZIP entry")
        seen.add(key)
        total += entry.file_size
        if (
            entry.file_size > MAX_FILE
            or total > MAX_TOTAL
            or entry.file_size > 50 * entry.compress_size
        ):
            raise ValueError("ZIP size or ratio exceeds limits")
        if entry.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(entry) as source, target.open("xb") as output:
            data = source.read(MAX_FILE + 1)
            if len(data) != entry.file_size:
                raise ValueError("ZIP size mismatch")
            output.write(data)


def _process_folder(root, options):
    seed = int(options["seed"]) if options.get("seed") not in (None, "") else None
    style = _resolve_style(options.get("style", "random"), seed)
    processed = skipped = 0
    errors = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in (".py", ".pyw") or "__pycache__" in path.parts:
            skipped += 1
            continue
        try:
            result = _humanize_source(
                path.read_text(encoding="utf-8-sig"),
                style,
                options.get("engine", "ast"),
                seed,
                options,
            )
            compile(result, "<deai>", "exec")
        except (SyntaxError, UnicodeError):
            errors.append(
                {"file": str(path.relative_to(root)), "error": "Invalid Python source"}
            )
            continue
        path.write_text(result, encoding="utf-8")
        processed += 1
    return {"processed": processed, "skipped": skipped, "errors": errors}


def _pack(root, destination):
    with zipfile.ZipFile(
        destination, "x" if isinstance(destination, Path) else "w", zipfile.ZIP_DEFLATED
    ) as archive:
        for path in root.rglob("*"):
            archive.write(path, path.relative_to(root))


@app.post("/api/batch")
def api_batch():
    upload = request.files.get("zip") or request.files.get("file")
    files = request.files.getlist("files[]")
    if not upload and not files:
        return jsonify(ok=False, error="ZIP upload required"), 400
    try:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stream = upload.stream if upload else io.BytesIO()
            if not upload:
                with zipfile.ZipFile(stream, "w") as archive:
                    for item in files:
                        archive.writestr(item.filename, item.read(MAX_FILE + 1))
            with zipfile.ZipFile(stream) as archive:
                _safe_extract_zip(archive, root)
            _process_folder(root, request.form)
            output = io.BytesIO()
            _pack(root, output)
        output.seek(0)
        return send_file(
            output,
            mimetype="application/zip",
            as_attachment=True,
            download_name="deai.zip",
        )
    except (ValueError, OSError, zipfile.BadZipFile, NotImplementedError):
        return jsonify(ok=False, error="Invalid ZIP or processing options"), 400


@app.post("/api/local")
def api_local():
    if os.getenv("DEAI_ALLOW_LOCAL_PATHS") != "1":
        return jsonify(ok=False, error="Local paths disabled"), 403
    data = request.get_json()
    if not isinstance(data, dict) or not data.get("source") or not data.get("target"):
        return jsonify(ok=False, error="Source and a new output path are required"), 400
    source = Path(data["source"]).resolve()
    target = Path(data["target"]).absolute()
    if (
        target.exists()
        or target.is_symlink()
        or target.resolve().is_relative_to(source)
    ):
        return jsonify(ok=False, error="Choose a new path outside the source"), 400
    try:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "project"
            root.mkdir()
            if source.is_dir():
                for path in source.rglob("*"):
                    if path.is_symlink() or not path.resolve().is_relative_to(source):
                        raise ValueError("Unsafe path")
                    if path.is_file():
                        destination = root / path.relative_to(source)
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(path, destination)
            else:
                with zipfile.ZipFile(source) as archive:
                    _safe_extract_zip(archive, root)
            summary = _process_folder(root, data)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.suffix.lower() == ".zip":
                _pack(root, target)
            else:
                shutil.copytree(root, target)
        return jsonify(ok=True, target=str(target), in_place=False, **summary)
    except (ValueError, OSError, zipfile.BadZipFile, NotImplementedError):
        return jsonify(ok=False, error="Invalid local source or destination"), 400


if __name__ == "__main__":
    app.run(
        host=os.getenv("DEAI_HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000"))
    )
