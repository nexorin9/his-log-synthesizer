# HIS 接口合成日志生成器

**HIS-Log-Synthesizer** — 基于接口 Schema 和业务语义约束，自动生成语法正确且业务语义合理的合成日志序列。

## 核心功能

- **Schema 解析**：支持 JSON Schema 和 XSD/XML Schema 格式的接口定义解析
- **业务约束引擎**：内置 HIS 业务因果链约束（挂号→就诊→收费→发药→检查→报告），支持自定义约束规则
- **合成日志生成**：基于 Schema 和约束规则生成符合业务语义的日志条目，支持多患者并发轨迹
- **故障注入**：支持字段级故障（空值、类型错误、值域越界）和语义级故障（时间倒流、逻辑矛盾）注入
- **质量报告**：生成后验证报告，评估覆盖率、约束满足度、故障注入比例

## 技术架构

- **Python 核心引擎**：Schema 解析、约束引擎、日志生成、故障注入
- **Node.js/TypeScript CLI**：命令行交互界面，subprocess 调用 Python 引擎
- **输出格式**：JSON、JSON Lines、CSV、XML

## 快速开始

### 安装

```bash
# Python 依赖
pip install -r requirements.txt

# Node.js CLI
cd cli && npm install
```

### 生成合成日志

```bash
# Python 快速生成
python -m his_log_synthesizer generate --schema data/schemas/outpatient_register.json --count 100 --output logs.jsonl

# Node.js CLI
cd cli && node dist/index.js generate --schema ../data/schemas/outpatient_register.json --count 100 --output logs.jsonl
```

### 验证 Schema

```bash
python -m his_log_synthesizer validate --schema data/schemas/outpatient_register.json --constraints data/constraints/default.yaml
```

### 故障注入

```bash
python -m his_log_synthesizer fault-inject --input logs.jsonl --output fault_logs.jsonl --scenario time-reversal
```

## 项目结构

```
his-log-synthesizer/
├── src/                    # Python 核心引擎
│   ├── models.py           # 数据模型定义
│   ├── schema_parser.py    # Schema 解析器
│   ├── constraint_engine.py # 业务约束引擎
│   ├── log_generator.py    # 日志生成器
│   ├── fault_injector.py   # 故障注入器
│   └── cli.py              # Python CLI
├── cli/                    # Node.js CLI
│   ├── src/
│   │   ├── index.ts        # CLI 入口
│   │   └── commands/       # 子命令
│   └── package.json
├── data/                   # 示例数据
│   ├── schemas/            # 接口 Schema 示例
│   └── constraints/        # 业务约束规则
└── tests/                 # 单元测试
```

## 使用场景

- **接口监控测试**：生成符合规范的测试数据，验证监控系统
- **异常检测模型训练**：注入故障数据用于训练异常检测模型
- **故障场景演练**：模拟时间倒流、数据不一致等故障场景
- **接口契约测试**：验证系统对异常数据的处理能力

## 技术栈

- Python 3.10+
- TypeScript / Node.js
- JSON Schema, XSD
- Faker, PyYAML, jsonschema

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |