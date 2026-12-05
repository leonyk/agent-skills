# Agent Skills

[English](README.md) | 简体中文

此仓库收录可分享给 AI agent 使用的技能、模板与指引。

## Codex 技能

| 技能 | 用途 | 运行依赖 |
| --- | --- | --- |
| [pstack-paseo](skills/pstack-paseo/skills/pstack-paseo/SKILL.md) | 在 Paseo 中运行 pstack 的 Arena 和 Interrogate 面板 | Paseo CLI 与 MCP、pstack、Python 3 |

添加公开 marketplace 并安装插件。

```sh
codex plugin marketplace add leonyk/agent-skills
codex plugin add pstack-paseo@agent-skills
```

开启启用了 Paseo 工具的 Codex 会话，调用 `$pstack-paseo:pstack-paseo`，并指定 Arena 或 Interrogate 任务。适配器读取 Codex 配置目录中的 `pstack-models.md`。如果角色表使用 `grok-4.7` 或 `grok-4.6`，对应的 Grok 目录需要提供 `oci-grok-47` 或 `oci-grok-46`。

## 模板

| 模板套件 | 用途 | 安装器环境 |
| --- | --- | --- |
| [Oracle PPT 模板](templates/oracle-ppt-template/README.md) | 在 PPT Master 安装并注册 Oracle Brand、Oracle Layout 和 Baseline Style | macOS、Python 3.11+、Git |

分享时，把[安装指引和可复制提示词](templates/oracle-ppt-template/README.md#让-ai-agent-安装三种模板)发给接收方。
