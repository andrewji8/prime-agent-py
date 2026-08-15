# Prime Agent Python — 总结 / Summary

## 项目定位

Prime Agent Python 是 **PrimeIntellect/prime-agent** 的**纯 Python 重构版**：一个**自改进的 RLM（递归语言模型）Agent 框架**，用**持久的 IPython REPL** 作为模型与环境的交互媒介，用 **SQLite 后端的 Continual Harness** 实现跨会话的持久化状态（记忆、技能、提示笔记、精化日志）。

## 一句话概括

让 LLM "在代码里干活、把学到的东西存下来、不断自我优化" —— 通过 `rlm(task, name=...)` 原生生成子 Agent，`/refine` 分析轨迹写入证据支撑的改进。

## 本次完成的工作

1. **项目可运行**：`python -m prime_agent --help`、`agents`、`status` 均正常；34 项 pytest 全部通过
2. **默认模型已调整**：`gpt-4o` → `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free`（OpenRouter 免费模型），并已用真实 key 验证 LLM 调用成功（返回 `Hello!`）
3. **依赖已补齐**：为走真实模型调用，安装了 `litellm 1.96.2`
4. **文档已编写**（位于 `prime-agent-py/docs/`）：
   - `安装与使用说明_中文.md` — 中文安装与使用说明
   - `INSTALLATION_GUIDE_EN.md` — 英文安装与使用说明
   - `SUMMARY.md` — 本文档（总结）

## 安装要点

```bash
python -m venv .venv && .venv\Scripts\activate   # Windows
pip install -e ".[dev]"                           # 含测试/静态检查依赖
python -m pytest -q                               # 34 项全通过
```

环境要求：**Python >= 3.11**；真实模型调用需配置 Provider 密钥（默认 OpenRouter：`OPENROUTER_API_KEY`）。

## 使用要点

- `prime-agent [提示]`：单次或交互式运行
- `prime-agent agents` / `status` / `shutdown`：会话与后台管理
- 交互命令：`/help` `/goal` `/refine` `/agents` `/clear` `/quit`
- 模型：`--model` > 环境变量 `PRIME_AGENT_MODEL` > 内置默认
  （`openrouter/nvidia/nemotron-3-ultra-550b-a55b:free`；OpenRouter 模型需带 `openrouter/` 前缀）
- 状态存储：`~/.prime/agent/` 下（sessions.json、transcript.jsonl、harness_local.db / harness_global.db）

## 关键注意事项

- 用裸模型名（如 `nvidia/...`）会让 litellm 报 `LLM Provider NOT provided`；OpenRouter 必须写全 `openrouter/前缀`
- 未装 `litellm` 或未配密钥时，走 `[SIMULATED]` 模拟响应（不报错但不真实）
- 常见 Provider：OpenAI / Anthropic / OpenRouter / Google / 本地 Ollama

## 后续可做

- 程序化把文档内容接入 README
- 用真实 LLM 会话跑一次 LiYing 代码库分析（消耗额度）
- 补充 agent/tui/cli 模块的单元测试覆盖

## 致谢 / 参考

- 上游：https://github.com/PrimeIntellect-ai/prime-agent
- 本文档基于对 `d:\aistudypython\prime-agent-py` 源码（`pyproject.toml`、`README.md`、`cli/`、`agent/`、`harness/`、`daemon/`、`rlm/`）的核对编写。