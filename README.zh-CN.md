# deai — 软著材料包与项目文档工具

deai 现在的维护重点是从本地可运行项目生成软著登记前期材料包，方便多个项目批量整理资料、核对字段、补充截图和导出 Word/PDF。

它不会判断权属，也不会替你确认申请声明；申请表、签章页、主体信息、日期和最终提交材料仍需要申请人按真实情况人工确认。

## v0.2.0 出包与安全默认值

安装 `pip install -e ".[pdf]"` 后，`deai softcopy ./project -o ./pack --pdf` 和 `deai softcopy-batch ./projects -o ./packs --pdf` 同时生成 Word 与 A4 源程序 PDF。先按字宽折行、去空行，再按每页 52 行分页；不超过 60 页全量导出，超过时取前后各 30 页。`--max-source-lines` 只影响核对文本。

输出目录必须在输入目录外。源码按 SHA-256 去重，配置文件不计入源码行数；批量汇总 JSON 和双方的 `07-提交前检查.md` 列出跨项目重复源码。同名输出自动加序号。检查报告提示内网 IP、手机号和疑似凭据的位置，不自动改写源码，提交前请人工脱敏。请勿在命令行传入密码。

可选 `pip install -e ".[audit]"` 联动 detect-ai v0.2.0；优先使用 `copyright_check`，仅提供 Analyzer 时检查 Python。未安装会明确标明跳过。Web 默认监听 `127.0.0.1`，可用 `DEAI_HOST` 指定；仅可信环境可显式设置 `DEAI_ALLOW_LOCAL_PATHS=1`，本地输出必须是新路径。ZIP 限 500 项、单项 2 MiB、合计 32 MiB、压缩比 50 倍。扩展使用 `humanize --stdin` 传输 JSON。`forge-git` 已弃用，仅供研究，不得作为权属证据。

单项目请使用新的或空的输出目录。退出码：`0` 成功，`1` 未找到正式源码、发现疑似敏感信息或跨项目重复等检查风险，`2` 输入或参数错误。风险包会保留供复核。

## 主要能力

| 能力 | 输出 |
| --- | --- |
| 单项目材料包 | 软件说明书、操作手册、源代码文档、截图说明、申请信息占位表、提交前检查 |
| 批量材料包 | 每个项目独立目录，外加 `批量生成汇总.csv` 和 `批量生成汇总.json` |
| 元数据配置 | 通过 JSON 批量维护软件名称、版本、著作权人、完成日期、地址和账号 |
| Word 资料 | 自动生成软件说明书、操作手册、截图说明和源代码鉴别材料 docx |
| 提交前检查 | 提示主体、日期、截图、启动入口、代码规模等常见漏项 |

## 安装

```bash
pip install -e .
```

## 单项目生成

```bash
deai softcopy ./维斯特生成式搜索品牌可见性监测系统V1.0 \
  -o ./软著材料/01-品牌可见性 \
  --name 维斯特生成式搜索品牌可见性监测系统 \
  --owner 常州维斯特网络科技有限公司 \
  --completion-date 2026-03-18 \
  --browser-url http://localhost:5173
```

生成目录结构：

```text
材料输出/
  00-材料清单.md
  03-源代码文档.txt
  04-项目结构与代码统计.csv
  05-截图清单.md
  05-截图说明.md
  06-申请信息占位表.md
  07-提交前检查.md
  manifest.json
  草稿/
  正式资料/
```

## 批量生成

```bash
deai softcopy-batch ./软著项目 \
  -o ./软著材料批量输出 \
  --config material-config.example.json
```

配置文件示例：

```json
{
  "defaults": {
    "著作权人": "常州维斯特网络科技有限公司",
    "版本号": "V1.0",
    "开发完成日期": "2026-03-18",
    "发表状态": "未发表",
    "账号": "admin",
    "密码": ""
  },
  "projects": {
    "维斯特生成式搜索品牌可见性监测系统V1.0": {
      "软件名称": "维斯特生成式搜索品牌可见性监测系统",
      "浏览器地址": "http://localhost:5173"
    }
  }
}
```

## 常用参数

| 参数 | 说明 |
| --- | --- |
| `--name` | 软件全称 |
| `--version` | 版本号，默认 `V1.0` |
| `--owner` | 著作权人 |
| `--completion-date` | 开发完成日期 |
| `--publish-status` | 发表状态，默认 `未发表` |
| `--browser-url` | 截图说明和操作手册中使用的访问地址 |
| `--login-account` | 默认登录账号 |
| `--login-password` | 已弃用；密码不写入手册或清单 |
| `--max-source-lines` | 便于核对的源码文本最大行数 |
| `--config` | 批量生成时使用的项目元数据 JSON |

## 截图材料提醒

网页类系统截图建议保留完整浏览器窗口，尤其是地址栏、页面标题、左侧菜单和主要数据区。不要使用空白页、报错页、被弹窗遮挡的页面或只截取中间一块的局部图。截图放入操作手册后，应补充“图X 页面名称”形式的图题，并保持编号连续。

## 历史命令

仓库中仍保留早期的 `humanize`、`forge-git`、Web UI 和 VS Code 扩展代码，主要作为历史实验功能。当前软著材料流程只依赖 `softcopy` 和 `softcopy-batch`。

```bash
deai humanize ./src --output ./src-out
deai forge-git --start 2024-01-15 --end 2024-03-20 --count 40 --repo .
```

## 开发测试

```bash
pip install -e ".[dev]"
pytest -q
black --target-version py310 deai/ tests/
```

## License

MIT
