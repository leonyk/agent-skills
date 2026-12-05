# Agent Skills

English | [简体中文](README.zh-CN.md)

This repository contains skills, templates, and guides you can share with AI agents.

## Codex skills

| Skill | Purpose | Requirements |
| --- | --- | --- |
| [pstack-paseo](skills/pstack-paseo/skills/pstack-paseo/SKILL.md) | Run pstack Arena and Interrogate panels in Paseo | Paseo CLI and MCP, pstack, Python 3 |

Add the public marketplace and install the plugin.

```sh
codex plugin marketplace add leonyk/agent-skills
codex plugin add pstack-paseo@agent-skills
```

Start a Codex session with Paseo tools enabled. Invoke `$pstack-paseo:pstack-paseo` and specify the Arena or Interrogate task. The adapter reads `pstack-models.md` from your Codex configuration directory. If the role sheet uses `grok-4.7` or `grok-4.6`, the Grok model catalog must include `oci-grok-47` or `oci-grok-46`, respectively.

## Templates

| Template bundle | Purpose | Installer requirements |
| --- | --- | --- |
| [Oracle PPT templates](templates/oracle-ppt-template/README.md) | Install and register Oracle Brand, Oracle Layout, and Baseline Style in PPT Master | macOS, Python 3.11+, Git |

To share the bundle, send the recipient the [installation guide and ready-to-copy prompt](templates/oracle-ppt-template/README.md#让-ai-agent-安装三种模板).
