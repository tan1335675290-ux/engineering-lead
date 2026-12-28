# Engineering Lead · 工程负责人

A Codex skill that turns a software request into a testable change. It looks for a counterexample, checks the actual build, and reports what remains unverified.

让 Codex 接手一次软件迭代。先找一个能暴露问题的例子，再实现、回归、交付。日常技术取舍由它处理，只有目标、授权或无法代定的业务规则才交回给你。

**[工作流](SKILL.md) · [验收方法](references/acceptance.md) · [检查工具](scripts/check_build.py) · [回归测试](tests/test_check_build.py) · [MIT](LICENSE)**

## 一个会骗过测试的错误

有人把加法写成了减法。只测试 `add(2, 0)`，两种实现都返回 2。再试 `add(2, 3)`，结果就分成了 −1 和 5。

| 运行情况 | 只看命令退出码 | 同时要求两个用例通过 |
| --- | --- | --- |
| 只运行第一个用例，退出码为 0 | 成功 | 拒绝，缺少关键用例 |
| 第二个用例失败，命令却返回 0 | 成功 | 拒绝，报告中有失败 |
| 修复后两个用例都通过，退出码为 0 | 成功 | 两项通过，仍需核对断言与目标 |

在刚克隆的仓库根目录运行 `python -B -m unittest discover -s tests -v` 即可复现。需要 Python 3.9 或更新版本，只使用标准库。macOS 可将 `python` 换为 `python3`，Windows 可使用 `py -3`。测试在临时目录写入示例，结束后自动清理。

## 安装

使用前先读 [SKILL.md](SKILL.md) 和你准备运行的脚本。安装到用户目录后可以跨项目使用。若同名目录已存在，先检查来源和本地改动，避免重复安装。

**macOS / Linux**

```sh
git clone https://github.com/tan1335675290-ux/engineering-lead.git "$HOME/.agents/skills/engineering-lead"
```

**Windows PowerShell**

```powershell
git clone https://github.com/tan1335675290-ux/engineering-lead.git "$HOME\.agents\skills\engineering-lead"
```

在 Codex 新会话中输入 `$engineering-lead`。只想在单个项目使用，可将仓库文件放入该项目的 `.agents/skills/engineering-lead/`，保留子目录结构和许可。不同安装位置见 [Codex 文档](https://learn.chatgpt.com/docs/build-skills)。需要更新时先检查差异，在克隆目录执行 `git pull --ff-only`。

## 两种用法

**交给它修复**

> $engineering-lead 修复 CSV 重复导入导致的重复计费。来源和单号同时相同才算同一单。先证明旧版在哪里出错，保留不同来源同号的反例，再检查合计和导出。最终给我一版推荐结果和未验证的部分。

**只读评审**

> $engineering-lead 只读检查这次导入功能的改动。按影响列出能复现的问题和最短反例，区分已观察到的故障与推测。不要改文件。

一个合格的交付说明会说清楚哪些结论可以复查。例如，重复导入 A-7 两次，每次金额 10，再导入 B-7 一次，金额 20。预期两条、合计 30。若只验证了本地文件导入，结论就不覆盖多端并发写入。

## 它能验证到哪一步

- `SKILL.md` 提供工作流程。执行依赖当前模型、工具、项目和权限。安装不会训练模型，也不会自动启用后台任务或仓库合并限制。
- 项目若已有自动化检查，优先复用。可选脚本会比对指定文件在命令前后的指纹。启用 `--junit` 和 `--require-test` 可进一步核对本轮 JUnit XML 及必测用例。参见[完整用法](references/acceptance.md#可选的本地核对工具)。
- 脚本按当前用户权限运行你指定的命令，不提供沙箱。只运行你信任的命令。它无法替你判断断言是否充分，也无法把模拟结果变成实机证据。

## 参考与许可

[参考资料与应用边界](references/acceptance.md#进一步阅读)列出了需求追踪、模块设计、重构、测试和代码审查的公开来源。文中的做法和示例由本项目整理。第三方书籍与外部资料各自保留原有权利。

本仓库的原创内容采用 [MIT License](LICENSE)。
