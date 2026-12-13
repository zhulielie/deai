# deai — Project Documentation and Software Copyright Materials

deai generates local documentation packs for software copyright registration preparation. The current focus is repeatable material generation for runnable demo projects: software descriptions, operation manuals, source-code materials, screenshot guides, application-field placeholders, and pre-submission checks.

It does not decide ownership or confirm application declarations. Applicant identity, dates, signature pages, statements, and final submission materials still need manual review against the real situation.

## v0.2.0 export and security defaults

Install `pip install -e ".[pdf]"`. Use `deai softcopy ./project -o ./pack --pdf` or `deai softcopy-batch ./projects -o ./packs --pdf` for Word and A4 PDF. Nonblank source wraps before pagination at 52 rows per page. Up to 60 pages are exported in full; longer listings use the first and last 30 physical pages. `--max-source-lines` only limits the review text.

Keep output outside input. SHA-256 deduplication excludes repeated source; configuration does not count as code. Both project checklists and batch JSON list cross-project matches. Name collisions receive numeric suffixes. Review flagged private IPs, phone numbers and credentials manually: source is not redacted. Never pass credentials on the command line.

Install `pip install -e ".[audit]"` for detect-ai v0.2.0 (`copyright_check`, or Python Analyzer fallback). Missing audits are marked skipped. Web defaults to `127.0.0.1` (`DEAI_HOST` override). Only enable `DEAI_ALLOW_LOCAL_PATHS=1` in trusted environments; targets must be new. ZIP limits: 500 entries, 2 MiB each, 32 MiB total, 50:1 ratio. The extension sends JSON via `humanize --stdin`. `forge-git` is deprecated, research only, not evidence of ownership.

Use an empty or new output folder for single packs. Exit codes: `0` success, `1` failed checks (missing code, potential secrets or cross-project duplicates), `2` invalid input. Flagged packs remain available for review.

## Features

| Feature | Output |
| --- | --- |
| Single-project pack | Description, operation manual, source text, screenshot guide, application placeholders, checklist |
| Batch packs | One directory per project plus `批量生成汇总.csv` and `批量生成汇总.json` |
| Metadata config | JSON defaults and per-project names, owners, dates, URLs, and login accounts |
| Word files | Generated docx files for manuals, guides, and source-code materials |
| Pre-submission check | Warnings for missing owner, dates, screenshots, entry points, and small source sets |

## Install

```bash
pip install -e .
```

## Single Project

```bash
deai softcopy ./project \
  -o ./materials/project-01 \
  --name ExampleSystem \
  --owner ExampleOwner \
  --completion-date 2026-03-18 \
  --browser-url http://localhost:5173
```

## Batch Projects

```bash
deai softcopy-batch ./projects \
  -o ./materials-batch \
  --config material-config.example.json
```

Example config:

```json
{
  "defaults": {
    "owner": "ExampleOwner",
    "version": "V1.0",
    "completion_date": "2026-03-18",
    "publish_status": "未发表",
    "login_account": "admin",
    "login_password": ""
  },
  "projects": {
    "project-folder": {
      "software_name": "ExampleSystem",
      "browser_url": "http://localhost:5173"
    }
  }
}
```

## Common Options

| Option | Meaning |
| --- | --- |
| `--name` | Software name |
| `--version` | Version, defaults to `V1.0` |
| `--owner` | Copyright owner |
| `--completion-date` | Completion date |
| `--publish-status` | Publish status |
| `--browser-url` | URL used in screenshot and manual text |
| `--login-account` | Default login account |
| `--login-password` | Deprecated; omitted from manuals and metadata |
| `--max-source-lines` | Maximum lines in the plain source text |
| `--config` | Batch metadata JSON |

## Screenshot Notes

For web systems, keep the full browser window visible, especially the address bar, page title, side menu, and main data area. Avoid blank pages, error pages, obscured modals, and cropped middle-only screenshots. When screenshots are inserted into the manual, add continuous figure captions such as `Figure 1 Login Page`.

## Legacy Commands

Older experimental commands are still present, but the material workflow only depends on `softcopy` and `softcopy-batch`.

```bash
deai humanize ./src --output ./src-out
deai forge-git --start 2024-01-15 --end 2024-03-20 --count 40 --repo .
```

## Development

```bash
pip install -e ".[dev]"
pytest -q
black --target-version py310 deai/ tests/
```

## License

MIT
