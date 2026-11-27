# 在现有 PPT Master 中安装模板

以本文件所在目录为安装包根目录。安装、验证和恢复使用 `scripts/install.py`。 [命令参考](references/cli.md)

1. **确认范围。** 分别确认 PPT Master 和模板库使用全局还是项目范围。沿用用户已明确给出的选择。两者须一致；项目范围还需项目的绝对路径。
2. **检查 PPT Master。** 读取入口的 `--help`，运行 `inspect`。如果没有找到目标，或探测返回 `runtime_action: install`，提示用户先安装 PPT Master，等用户完成后再重新检查。找到多个不同的真实目录时，让用户选择具体目标。 [PPT Master 安装说明](https://github.com/hugohe3/ppt-master)
3. **生成注册计划。** 对选定的 PPT Master 运行 `plan`，使用其绑定的解释器。对没有绑定的安装，传入该运行时使用的 Python。只对 `runtime_action: reuse` 的计划继续。如果兼容探测失败，报告原因。如果计划要求先安装运行时，按第 2 步处理。
4. **应用计划。** 无冲突且范围明确时运行 `apply`。有同名冲突时，展示完整差异、备份位置和计划摘要，等用户确认这份计划，再传入对应的 `--confirm`。现场变化后重新生成计划。
5. **核对结果。** 检查 `apply` 的结果和回执，确认 Brand `oracle`、Layout `oracle` 和 Style `baseline` 均已注册。报告目标目录、模板动作和回执路径。中断后保留工作目录，按命令参考运行 `recover`。
