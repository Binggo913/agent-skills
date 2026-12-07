# agent-skills

[English](README.md) | [简体中文](README.zh-CN.md)

面向编码智能体（Codex、Antigravity、Claude Code 等兼容客户端）的可复用 [Agent Skills](https://agentskills.io/specification) 技能集。每个技能独立封装为标准目录，包含精炼的 `SKILL.md` 入口说明、按需加载的参考文档、可执行脚本与自动化单测。

## 技能列表

| 技能 | 适用环境 | 功能简介 |
|---|---|---|
| [`termius-vault`](termius-vault/SKILL.md) | Windows + WSL | 在 Termius 桌面端与 OpenSSH `.ssh` 配置目录之间双向迁移 SSH 主机与关联密钥，支持导出本地保险库 JSON 及排查主机密钥绑定关系。 |
| [`tmux-agents`](tmux-agents/SKILL.md) | Linux / WSL | 并行编排 `tmux codex` 与 `tmux agy` 工作会话，提供独立 Git Worktree 零冲突隔离、持久化会话台账管理与秒级响应式事件唤醒。 |

## 安装与使用

1. 克隆本仓库：
   ```bash
   git clone https://github.com/Binggo913/agent-skills.git "$HOME/agent-skills"
   ```
2. 将所需技能目录挂载到对应客户端的技能目录中（推荐使用软链接以便随仓库同步更新；若客户端不支持软链接，可直接复制对应子目录）：
   ```bash
   # 将 <skill> 替换为具体技能名（如 tmux-agents 或 termius-vault），按需选择目标目录：
   ln -s "$HOME/agent-skills/<skill>" "$HOME/.codex/skills/<skill>"          # Codex CLI
   ln -s "$HOME/agent-skills/<skill>" "$HOME/.gemini/config/skills/<skill>"  # Antigravity CLI
   ln -s "$HOME/agent-skills/<skill>" "$HOME/.claude/skills/<skill>"         # Claude Code
   ln -s "$HOME/agent-skills/<skill>" "<repo>/.agents/skills/<skill>"        # 项目级共享目录
   ```
3. 后续同步更新：
   ```bash
   git -C "$HOME/agent-skills" pull --ff-only
   ```

各技能的运行环境与依赖相互独立，使用前请先查阅对应目录下的 `SKILL.md`。

## 目录规范

每个技能位于独立的顶层子目录，采用**渐进式披露（Progressive Disclosure）**结构以节约上下文开销：

- `SKILL.md` —— 必需入口：定义适用场景、核心执行流程与安全边界。
- `scripts/` —— 可执行辅助脚本，支持由 Agent 调用或手动在命令行运行。
- `references/` 与 `resources/` —— 进阶排障手册、数据格式说明与任务模板，仅在需要时按需读取。
- `tests/` —— 针对脚本与解析逻辑的独立单元测试。

## 许可证

MIT —— 详见 [LICENSE](LICENSE)。
