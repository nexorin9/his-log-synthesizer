# HIS Interface Synthesized Log Generator

**HIS-Log-Synthesizer** — Automatically generates syntactically correct and business-semantically reasonable synthesized log sequences based on interface schemas and business semantic constraints.

## Core Features

- **Schema Parsing**: Supports parsing interface definitions in JSON Schema and XSD/XML Schema formats
- **Business Constraint Engine**: Built-in HIS business causality chain constraints (Registration → Consultation → Billing → Dispensing → Examination → Report), with support for custom constraint rules
- **Synthesized Log Generation**: Generates log entries conforming to business semantics based on schemas and constraint rules, supporting multi-patient concurrent trajectories
- **Fault Injection**: Supports field-level faults (null values, type errors, value range violations) and semantic-level faults (time reversal, logical contradictions)
- **Quality Report**: Generates post-generation validation reports to assess coverage, constraint satisfaction, and fault injection ratio

## Technical Architecture

- **Python Core Engine**: Schema parsing, constraint engine, log generation, fault injection
- **Node.js/TypeScript CLI**: Command-line interface, subprocess calls to Python engine
- **Output Formats**: JSON, JSON Lines, CSV, XML

## Quick Start

### Installation

```bash
# Python dependencies
pip install -r requirements.txt

# Node.js CLI
cd cli && npm install
```

### Generate Synthesized Logs

```bash
# Python quick generation
python -m his_log_synthesizer generate --schema data/schemas/outpatient_register.json --count 100 --output logs.jsonl

# Node.js CLI
cd cli && node dist/index.js generate --schema ../data/schemas/outpatient_register.json --count 100 --output logs.jsonl
```

### Validate Schema

```bash
python -m his_log_synthesizer validate --schema data/schemas/outpatient_register.json --constraints data/constraints/default.yaml
```

### Fault Injection

```bash
python -m his_log_synthesizer fault-inject --input logs.jsonl --output fault_logs.jsonl --scenario time-reversal
```

## Project Structure

```
his-log-synthesizer/
├── src/                    # Python core engine
│   ├── models.py           # Data model definitions
│   ├── schema_parser.py    # Schema parser
│   ├── constraint_engine.py # Business constraint engine
│   ├── log_generator.py    # Log generator
│   ├── fault_injector.py    # Fault injector
│   └── cli.py              # Python CLI
├── cli/                    # Node.js CLI
│   ├── src/
│   │   ├── index.ts        # CLI entry point
│   │   └── commands/       # Subcommands
│   └── package.json
├── data/                   # Sample data
│   ├── schemas/            # Interface schema examples
│   └── constraints/        # Business constraint rules
└── tests/                 # Unit tests
```

## Use Cases

- **Interface Monitoring Testing**: Generate specification-compliant test data to verify monitoring systems
- **Anomaly Detection Model Training**: Inject fault data for training anomaly detection models
- **Fault Scenario Drills**: Simulate fault scenarios such as time reversal and data inconsistency
- **Interface Contract Testing**: Verify system handling capabilities for abnormal data

## Tech Stack

- Python 3.10+
- TypeScript / Node.js
- JSON Schema, XSD
- Faker, PyYAML, jsonschema

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
