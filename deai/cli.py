"""Command-line interface for deai."""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from .git_forger import generate_commits, write_forge_script
from .languages.python import humanize_python
from .softcopyright import write_batch_material_packs, write_material_pack
from .styles import STYLES, pick_style


def _resolve_style(style_arg: str | None, rng):
    if style_arg is None or style_arg == "random":
        return pick_style(rng)
    if style_arg not in STYLES:
        raise ValueError(
            f"Unknown style '{style_arg}'. Choose from: {', '.join(STYLES.keys())}"
        )
    return STYLES[style_arg]


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(argv)
    except SystemExit as error:
        return int(error.code or 0)
    except (ValueError, SyntaxError, OSError, TypeError, ImportError) as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1


def _stdin(args) -> int:
    data = json.loads(getattr(sys.stdin, "buffer", sys.stdin).read())
    if not isinstance(data, dict) or not isinstance(data.get("source"), str):
        raise TypeError("Expected a JSON object with a source string")
    seed = data.get("seed", args.seed)
    style = _resolve_style(data.get("style", args.style), random.Random(seed))
    source = data["source"]
    engine = data.get("engine", "ast")
    if engine == "ai":
        from .ai_humanizer import humanize_with_ai

        options = {
            key: data.get(key) or None
            for key in ("api_key", "base_url", "model", "provider")
        }
        try:
            result = humanize_with_ai(source, style, **options)
            compile(result, "<deai>", "exec")
        except Exception as error:
            raise RuntimeError("AI transformation failed") from error
    elif engine == "ast":
        result = humanize_python(source, style, seed)
    else:
        raise ValueError("Unknown engine")
    print(json.dumps({"output": result}))
    return 0


def _failed(outputs: dict[str, str]) -> bool:
    manifest = json.loads(Path(outputs["manifest.json"]).read_text(encoding="utf-8"))
    return not manifest["code_materials"] or any(
        issue["level"] == "风险" for issue in manifest["issues"]
    )


def _run(argv: list[str] | None) -> int:
    parser = argparse.ArgumentParser(
        prog="deai",
        description="Generate project documentation and software copyright material packs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # humanize command
    humanize = sub.add_parser("humanize", help="Humanize source files")
    humanize.add_argument("--stdin", action="store_true", help="Read JSON, write JSON")
    humanize.add_argument("input", nargs="?", help="Input file or directory")
    humanize.add_argument("-o", "--output", help="Output file or directory")
    humanize.add_argument(
        "--style",
        choices=list(STYLES.keys()) + ["random"],
        default="random",
        help="Developer persona to simulate",
    )
    humanize.add_argument("--seed", type=int, default=None, help="Random seed")
    humanize.add_argument(
        "--in-place", action="store_true", help="Overwrite input files"
    )

    # git forge command
    forge = sub.add_parser(
        "forge-git",
        help="[Deprecated / Research Only] Generate a git script",
        description="[Deprecated / Research Only]",
    )
    forge.add_argument("--start", required=True, help="Start date YYYY-MM-DD")
    forge.add_argument("--end", required=True, help="End date YYYY-MM-DD")
    forge.add_argument("--count", type=int, default=30)
    forge.add_argument("--seed", type=int, default=None)
    forge.add_argument("--repo", default=".")
    forge.add_argument("-o", "--output", default="forge_commits.sh")

    # softcopy command
    softcopy = sub.add_parser(
        "softcopy",
        help="Generate software copyright material pack from a project",
    )
    softcopy.add_argument("input", help="Project directory")
    softcopy.add_argument("-o", "--output", required=True, help="Output directory")
    softcopy.add_argument("--name", help="Software name")
    softcopy.add_argument("--version", default="V1.0", help="Software version")
    softcopy.add_argument("--owner", default="著作权人", help="Copyright owner")
    softcopy.add_argument("--completion-date", default="待确认", help="Completion date")
    softcopy.add_argument("--publish-status", default="未发表", help="Publish status")
    softcopy.add_argument("--first-publish-date", help="First publish date")
    softcopy.add_argument(
        "--development-method", default="独立开发", help="Development method"
    )
    softcopy.add_argument(
        "--rights-acquisition", default="原始取得", help="Rights acquisition"
    )
    softcopy.add_argument(
        "--software-category", default="应用软件", help="Software category"
    )
    softcopy.add_argument(
        "--browser-url",
        default="http://localhost:5173",
        help="Browser URL used in screenshots",
    )
    softcopy.add_argument(
        "--login-account", default="admin", help="Default login account"
    )
    softcopy.add_argument(
        "--login-password", default="", help="Deprecated; omitted from documentation"
    )
    softcopy.add_argument(
        "--max-source-lines",
        type=int,
        default=3000,
        help="Maximum lines in source-code document",
    )

    # softcopy-batch command
    softcopy_batch = sub.add_parser(
        "softcopy-batch",
        help="Generate material packs for each project under a directory",
    )
    softcopy_batch.add_argument("input", help="Directory containing project folders")
    softcopy_batch.add_argument(
        "-o", "--output", required=True, help="Output directory"
    )
    softcopy_batch.add_argument("--version", default="V1.0", help="Software version")
    softcopy_batch.add_argument("--owner", default="著作权人", help="Copyright owner")
    softcopy_batch.add_argument(
        "--completion-date", default="待确认", help="Completion date"
    )
    softcopy_batch.add_argument(
        "--publish-status", default="未发表", help="Publish status"
    )
    softcopy_batch.add_argument("--first-publish-date", help="First publish date")
    softcopy_batch.add_argument(
        "--development-method", default="独立开发", help="Development method"
    )
    softcopy_batch.add_argument(
        "--rights-acquisition", default="原始取得", help="Rights acquisition"
    )
    softcopy_batch.add_argument(
        "--software-category", default="应用软件", help="Software category"
    )
    softcopy_batch.add_argument(
        "--browser-url",
        default="http://localhost:5173",
        help="Browser URL used in screenshots",
    )
    softcopy_batch.add_argument(
        "--login-account", default="admin", help="Default login account"
    )
    softcopy_batch.add_argument(
        "--login-password", default="", help="Deprecated; omitted from documentation"
    )
    softcopy_batch.add_argument(
        "--config", help="JSON config with defaults and per-project metadata"
    )
    softcopy_batch.add_argument(
        "--max-source-lines",
        type=int,
        default=3000,
        help="Maximum lines in each source-code document",
    )

    for command in (softcopy, softcopy_batch):
        command.add_argument(
            "--pdf", action="store_true", help="Export paginated source PDF"
        )
    args = parser.parse_args(argv)

    if args.command == "humanize":
        if args.stdin:
            if args.input or args.output or args.in_place:
                parser.error("--stdin cannot be combined with file arguments")
            return _stdin(args)
        if not args.input:
            parser.error("Provide input or --stdin")

        rng = random.Random(args.seed)
        style = _resolve_style(args.style, rng)
        input_path = Path(args.input)

        if input_path.is_file():
            source = input_path.read_text(encoding="utf-8")
            # Language dispatch (only Python today)
            result = humanize_python(source, style, args.seed)
            if args.in_place:
                input_path.write_text(result, encoding="utf-8")
                print(f"Overwritten: {input_path}")
            elif args.output:
                out = Path(args.output)
                out.write_text(result, encoding="utf-8")
                print(f"Written: {out}")
            else:
                print(result)
        elif input_path.is_dir():
            files = list(input_path.rglob("*.py"))
            if not files:
                print("No .py files found.", file=sys.stderr)
                return 2
            for f in files:
                # Per-file style if requested random
                file_style = _resolve_style(args.style, rng)
                source = f.read_text(encoding="utf-8")
                result = humanize_python(source, file_style, args.seed)
                if args.in_place:
                    f.write_text(result, encoding="utf-8")
                else:
                    base = Path(args.output) if args.output else Path("deai_output")
                    out = base / f.relative_to(input_path)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(result, encoding="utf-8")
            target = input_path if args.in_place else (args.output or "deai_output")
            print(f"Processed {len(files)} files -> {target}")
        else:
            print(f"Input not found: {input_path}", file=sys.stderr)
            return 2

    elif args.command == "forge-git":
        import datetime

        start = datetime.date.fromisoformat(args.start)
        end = datetime.date.fromisoformat(args.end)
        if end < start or args.count < 1:
            parser.error("Invalid date range or count")
        commits = generate_commits(start, end, args.count, args.seed)
        script = write_forge_script(commits, args.output, args.repo)
        print(f"Wrote {len(commits)} commit entries to {script}")

    elif args.command == "softcopy":
        outputs = write_material_pack(
            args.input,
            args.output,
            software_name=args.name,
            version=args.version,
            owner=args.owner,
            max_source_lines=args.max_source_lines,
            completion_date=args.completion_date,
            publish_status=args.publish_status,
            first_publish_date=args.first_publish_date,
            development_method=args.development_method,
            rights_acquisition=args.rights_acquisition,
            software_category=args.software_category,
            browser_url=args.browser_url,
            login_account=args.login_account,
            login_password=args.login_password,
            pdf=args.pdf,
        )
        print(f"Generated {len(outputs)} files:")
        for label, path in outputs.items():
            print(f"- {label}: {path}")
        return int(_failed(outputs))

    elif args.command == "softcopy-batch":
        results = write_batch_material_packs(
            args.input,
            args.output,
            version=args.version,
            owner=args.owner,
            max_source_lines=args.max_source_lines,
            completion_date=args.completion_date,
            publish_status=args.publish_status,
            first_publish_date=args.first_publish_date,
            development_method=args.development_method,
            rights_acquisition=args.rights_acquisition,
            software_category=args.software_category,
            browser_url=args.browser_url,
            login_account=args.login_account,
            login_password=args.login_password,
            pdf=args.pdf,
            config=args.config,
        )
        if not results:
            return 1
        print(f"Generated material packs for {len(results)} projects:")
        for project_name, outputs in results.items():
            print(f"- {project_name}: {len(outputs)} files")
        return int(any(_failed(pack) for pack in results.values()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
