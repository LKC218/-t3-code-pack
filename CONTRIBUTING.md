# 参与 T3 Pack

## 任务登记

在 [Issues](https://github.com/LKC218/-t3-code-pack/issues) 搜索相同问题。新缺陷写明复现步骤、预期和实际结果，新需求写明使用场景和验收条件。每个工单集中处理一个问题。涉及敏感数据时按[安全说明](SECURITY.md)私密报告。

维护者在分派任务时选择一种优先级、相关模块和适用的里程碑。

| 优先级 | 判断依据 |
| --- | --- |
| `priority:P0` | 数据丢失、误覆盖、泄露或无法恢复，立即排查 |
| `priority:P1` | 核心流程或版本交付受阻，优先安排 |
| `priority:P2` | 一般缺陷、体验或文档改进 |

- `area:archive` 涵盖筛选、项目文件、对话、附件、加密和打包。
- `area:restore` 涵盖验包、解包、独立数据库和迁移。
- `area:version` 涵盖版本管理、持久化和并发。
- `area:ui` 涵盖 Windows 界面、主题和操作反馈。
- `area:build` 涵盖测试环境、依赖、自动检查和构建。

[v1.3.x](https://github.com/LKC218/-t3-code-pack/milestone/1) 用于 1.3 系列的缺陷修复和兼容性维护。关闭里程碑前，核对每项验收记录，把延期任务移到合适的计划并说明原因。

## 协作流程

1. 待办保持开放且无需状态标签。开始工作时指定负责人，加 `status:in-progress`。遇到阻塞改为 `status:blocked`，记录原因和恢复条件。
2. 从最新的 `main` 创建短期分支，例如 `fix/123-version-retry` 或 `docs/124-restore`。用实际工单号替换示例数字。每个分支聚焦同一任务。
3. 提交标题采用类型、英文冒号、空格和中文摘要，例如 `fix: 修复取消打包后版本误增`。类型可用 `feat`、`fix`、`perf`、`refactor`、`docs`、`test` 或 `chore`。正文说明原因及影响。
4. 提交面向 `main` 的拉取请求，关联工单并附验证结果，将工单状态改为 `status:review`。同一时间只保留一个状态标签，解除阻塞时同步更新。
5. 检查 Windows CI 和验收条件。合并后移除状态标签，记录结果并关闭已解决的工单。若合并即满足全部条件，可在拉取请求中写 `Closes #123`。保留共享分支历史。

## 本地验收

使用 Windows x64、Python 3.12，在仓库根目录的 PowerShell 中执行。首次测试需要联网下载依赖。下列设置仅在当前终端中生效，测试后关闭该终端即可。

```powershell
$env:T3CODE_HOME = Join-Path $env:TEMP ("t3pack-test-" + [guid]::NewGuid().ToString("N"))
$env:QT_QPA_PLATFORM = "offscreen"
python -m pip install ruff==0.12.12
python -m ruff check 脚本
python -m ruff format --check 脚本
python -B 脚本/build_t3pack.py --test
git diff --check
git diff --cached --check
git ls-files -ci --exclude-standard
```

最后一条命令应无输出。提交前检查暂存差异，确保没有真实项目、对话、路径、凭据和构建产物。故障修复要有对应回归测试。界面改动还要在可见桌面上用模拟数据检查浅色、深色和小窗口。

## 工具版本与发布

工具版本取自[版本记录](文档/T3%20Pack%20版本记录.md)。用户自定义的包版本独立保存在本机，仓库提交和构建都不应更改它。

1. 在版本分支运行 `python 脚本/build_t3pack.py --bump patch --note "本次修复说明"`，核对变更记录并走正常审查。兼容功能用 `minor`，不兼容调整用 `major`。用 `--version` 核对结果。
2. 在通过检查的提交上运行 `python 脚本/build_t3pack.py --release`，完成测试、EXE 构建、版本检查和启动自检。本地归档位于 `交付物/开发工具/T3 Pack 版本库/`。同版本归档不会覆盖。
3. 也可在 [Windows 构建](https://github.com/LKC218/-t3-code-pack/actions/workflows/build.yml) 选择分支或版本标签，输入不带 `v` 的工具版本号。记录运行对应的提交。产物保留 7 天，下载解压后用 `Get-FileHash -Algorithm SHA256 -LiteralPath .\T3-Pack-v1.3.0-windows-x64.exe` 对照同名 `.sha256` 文件，按实际版本替换文件名。
4. 工作流不会自动创建标签或发行版。正式发布时由维护者确认目标提交，使用 `v主版本.次版本.修订号` 标签，在该提交上构建并复核产物，附更新说明、EXE 和对应的校验文件。
5. 出现回归时暂停分发并标注受影响版本，保留用户原始数据和备份，必要时恢复上一已验证工具。在新分支通过 `git revert` 撤销问题提交或修复后发布新版本，保留旧标签及原有归档。
