# T3 Pack

[![Windows CI](https://github.com/LKC218/-t3-code-pack/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/LKC218/-t3-code-pack/actions/workflows/ci.yml)

T3 Pack 是一款 Windows 本地打包工具。可从 T3 Code V2 中勾选一个或多个项目，将项目文件、Git 历史、对话和附件打包为可校验的 ZIP。支持可选的独立数据库、AES 加密和按项目组合连续编号。

本工具为非官方项目。所有打包操作由用户手动启动，无自动备份、账号同步或云端上传。

## 快速开始

在 Windows x64 上使用 Python 3.12，在仓库根目录运行以下命令。首次运行会通过 pip 安装所需的依赖。

```
python 脚本/build_t3pack.py --test
python 脚本/build_t3pack.py --dev
```

如需生成免安装的 EXE，运行以下命令。输出位于 `交付物/开发工具/`。

```
python 脚本/build_t3pack.py
```

## 创建打包文件

1. 打开 T3 Pack，确认数据源。默认读取环境变量 `T3CODE_HOME` 或用户目录下的 `.t3`。手动选择时指定包含 `userdata` 的文件夹。
2. 勾选项目和需要保留的内容。保存正在编辑的文件，暂停构建与写入。建议退出 T3 Code 后制作正式备份。
3. 可选填包版本并设置加密密码。输出位置应在所选项目和 T3 数据目录之外。版本号和加密密码分别管理，密码不会随包保存。
4. 估算容量后开始打包。工具会回读 ZIP 并逐项核对 SHA-256，成功后保留最终文件。检查结果中的警告和排除项。
5. 到「验包与解包」选择 ZIP。解包会创建新文件夹。保留解包后的相对目录结构，便于直接阅读 Markdown 对话和打开附件。

## 包版本

设置 `1.2.3` 并确认后，本次打包使用 `1.2.3`。打包成功后，下次版本更新为 `1.2.4`。取消、失败、估算、验包和解包都不会递增。清除版本号可恢复时间戳命名。

本机按数据源和项目 ID 组合分别记忆版本。重新打开工具并勾选原组合即可恢复，勾选顺序不限。版本偏好位于 `%LOCALAPPDATA%\T3 Pack\package-versions.sqlite3`。它只保存组合哈希值和版本号。

## 数据与恢复

- 备份可能包含被 Git 忽略的文件、未提交的源码、私有配置、对话及附件。加密 ZIP 仍会显示文件名。请勿提交真实备份、配置、数据库或含个人项目的截图。
- 默认会跳过常见缓存。独立工作树、目录联接和外部依赖请结合 `manifest.json` 和迁移说明检查。文件与数据库的备份时间可能不同。
- 独立数据库是实验性功能，按所选项目导出 T3 Code V2 数据。本机曾使用 T3 Code 0.1.18 进行隔离读取验证。请在独立空白环境中测试，保留原始数据，避免覆盖或合并现有数据库。原生续聊仍需在目标环境确认。
- 只打开可信来源的包。完整性校验不能证明来源可信。

## 任务管理

- [提交缺陷或需求](https://github.com/LKC218/-t3-code-pack/issues/new/choose) · [全部待办](https://github.com/LKC218/-t3-code-pack/issues) · [v1.3.x 维护计划](https://github.com/LKC218/-t3-code-pack/milestone/1)
- [紧急](https://github.com/LKC218/-t3-code-pack/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22priority%3AP0%22) · [进行中](https://github.com/LKC218/-t3-code-pack/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22status%3Ain-progress%22) · [待验收](https://github.com/LKC218/-t3-code-pack/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22status%3Areview%22) · [受阻](https://github.com/LKC218/-t3-code-pack/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22status%3Ablocked%22)
- [协作与验收](CONTRIBUTING.md) · [自动化助手须知](AGENTS.md) · [安全反馈](SECURITY.md)
- [Windows 自动检查](https://github.com/LKC218/-t3-code-pack/actions/workflows/ci.yml) · [手动构建](https://github.com/LKC218/-t3-code-pack/actions/workflows/build.yml)

公开工单只使用虚构的项目和脱敏后的错误信息。发现数据泄露、误覆盖等安全风险时，请使用[私密漏洞报告](https://github.com/LKC218/-t3-code-pack/security/advisories/new)。

## 维护

- `python 脚本/build_t3pack.py --version` 查看工具版本，`--history` 查看[版本记录](文档/T3%20Pack%20版本记录.md)。
- `python 脚本/build_t3pack.py --bump minor --note "更新说明"` 更新工具版本。可用 `major`、`minor` 或 `patch`，与包版本互相独立。
- `python 脚本/build_t3pack.py --release` 在本地测试、构建并归档新版本，同版本无法重复归档。
- 单元和界面测试使用临时样例数据。构建依赖和临时文件位于 `中间产物/`，不纳入源码。

## 项目结构

- [桌面界面](脚本/t3pack_app.py) 使用 PySide6，布局参考 [FlClash](https://github.com/chen08209/FlClash)。
- [打包引擎](脚本/t3pack_core.py) 负责筛选、导出、校验和解包。
- [版本模块](脚本/t3pack_version.py) 负责工具版本、包版本和本地持久化。
- [测试](脚本/test_t3pack.py) 与[构建脚本](脚本/build_t3pack.py)。
