# Oracle PPT 模板

这个目录包含三个可长期选用的 PPT Master 工作区。

| 类型 | 注册 ID | 内容 |
| --- | --- | --- |
| Brand | `oracle` | Oracle 品牌规范、主题和配套资产 |
| Layout | `oracle` | Oracle 版式模板和配套资源 |
| Style | `baseline` | 演示文案、证据表达和配图默认规则 |

## 让 AI agent 安装三种模板

把本页链接和下面的提示词发给有终端和网络访问权限的 agent。安装器需要 macOS、Python 3.11+ 和 Git。

> 请读取 https://github.com/leonyk/agent-skills/tree/main/templates/oracle-ppt-template 的安装指引。先检查全局 PPT Master。找不到时，提示我先安装 PPT Master。找到兼容版本后，把 Oracle Brand、Oracle Layout 和 Baseline Style 安装并注册到它的全局模板库。如果有同名冲突，等我确认差异和备份位置。安装完成后核对三项注册结果。

Agent 将仓库克隆到接收方本地，以 `templates/oracle-ppt-template/` 为安装包根目录，按 [安装步骤](INSTALL.md) 检查、计划、应用和验证。

## 在 PPT Master 中使用

在模板库选择 Brand `oracle`、Layout `oracle` 和 Style `baseline`。 [Baseline 规范](styles/baseline/templates/design_spec.md)

## 兼容性与验证

目标 PPT Master 需要通过安装器的兼容探测。 [运行时与素材说明](references/release.md)

在本目录运行验证，选择新的隔离工作目录：

```sh
python3 -B scripts/test_installer.py --work /absolute/new-unit-work
python3 -B scripts/verify_runtime.py qualify --work /absolute/new-runtime-work --report /absolute/runtime-report.json
```
