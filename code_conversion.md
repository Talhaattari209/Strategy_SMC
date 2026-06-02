Yes — professionals are increasingly doing exactly this: wiring AI coding agents to external tooling so the agent can compile, test, inspect logs, and self-correct automatically. But most retail implementations are still immature. The serious setups are usually:

* AI IDE (Cursor / Windsurf / Antigravity / Claude Code)
* * MCP server or custom bridge
* * CLI automation
* * deterministic compile/test loop
* * structured logs
* * sandboxed execution

For your case, the target architecture should be:

```text
Antigravity Agent
        ↓
MCP / Local Automation Bridge
        ↓
MetaEditor.exe CLI
        ↓
Compile EA / Indicators
        ↓
MT5 Terminal
        ↓
Logs / Strategy Tester / Journal
        ↓
Agent parses errors → fixes code → recompiles
```

This is absolutely achievable.

The key insight:
MetaEditor already supports command-line compilation. The missing piece is the orchestration layer between your AI IDE and MetaTrader.

Professionals solve this using:

* MCP servers
* PowerShell automation
* filesystem watchers
* structured log parsers
* subprocess execution loops
* agentic “run-review-fix” workflows ([arXiv][1])

Here’s the exact implementation roadmap you should give your agent.

---

# MASTER PROMPT FOR ANTIGRAVITY

(Production-grade Python → MQL5 → ONNX → Auto-Debugging Pipeline)

OBJECTIVE:

Build a fully automated local development pipeline that converts a Python quantitative trading strategy into a production-grade MQL5 Expert Advisor with ONNX inference support and autonomous compile/debug loops.

The system MUST:

1. Verify MetaEditor automation access first
2. Automatically compile MQL5 code
3. Parse compile errors
4. Read MT5 logs/journal/tester outputs
5. Auto-fix compilation/runtime issues
6. Integrate ONNX inference into MQL5
7. Maintain deterministic behavior
8. Avoid hallucinated MQL5 APIs
9. Support iterative AI-agent debugging

This is a quantitative trading production system.

---

## PHASE 1 — VERIFY METAEDITOR AUTOMATION

FIRST TASK:

Detect whether MetaEditor and MT5 are installed.

Search common Windows paths:

* C:\Program Files\MetaTrader 5\
* C:\Program Files\MetaTrader 5 IC Markets\
* C:\Program Files\MetaTrader 5 OANDA\
* C:\Users<USER>\AppData\Roaming\MetaQuotes\Terminal\

Locate:

* terminal64.exe
* metaeditor64.exe

Then create:
tools/test_metatrader_connection.py

This script must:

1. Detect MetaEditor path
2. Verify executable exists
3. Run:
   metaeditor64.exe /?
4. Capture stdout/stderr
5. Save results into:
   logs/metaeditor_probe.log

Then test command-line compilation.

Create:
sandbox/TestCompileEA.mq5

Minimal EA:

* OnInit
* OnTick
* Print statements

Compile using:
metaeditor64.exe /compile:<path_to_file> /log:<path_to_log>

Capture:

* compiler output
* return codes
* generated EX5 existence

Save results into:
logs/compile_test.log

If compilation succeeds:
RETURN:
"METAEDITOR AUTOMATION VERIFIED"

If not:

* diagnose paths
* fix command syntax
* retry automatically

DO NOT CONTINUE UNTIL VERIFIED.

---

## PHASE 2 — BUILD MQL5 AUTONOMOUS COMPILE LOOP

Create:
tools/mql5_build_system.py

This system must:

1. Watch these directories:

* MQL5/Experts/
* MQL5/Include/

2. On file change:

* compile automatically
* parse compiler logs

3. Extract:

* line numbers
* warnings
* undeclared identifiers
* type conversion errors
* array bounds
* invalid handles
* ONNX API issues

4. Convert compiler logs into structured JSON:

{
"file": "",
"line": 0,
"severity": "",
"message": ""
}

5. Save:
   logs/structured_compile_errors.json

6. Retry compile after fixes.

7. Add max retry limits.

---

## PHASE 3 — MT5 TERMINAL AUTOMATION

Build:
tools/mt5_terminal_bridge.py

Requirements:

1. Launch MT5 terminal
2. Open specific profiles
3. Attach EA to chart
4. Enable algo trading if possible
5. Monitor:

   * Experts logs
   * Journal logs
   * Tester logs

Detect log directories automatically.

Parse:

* trade execution errors
* invalid stops
* no prices
* array out of range
* ONNX runtime errors
* indicator buffer failures
* insufficient memory
* model load failures

Convert all logs into structured JSON.

---

## PHASE 4 — PYTHON → ONNX EXPORT

Build:
models/export_to_onnx.py

Requirements:

Input:

* trained PyTorch CNN/LSTM model

Output:

* production-grade ONNX model

Requirements:

1. dynamic batch support
2. float32 only
3. opset compatibility
4. shape validation
5. deterministic inference
6. fixed sequence length support

Validate using:
onnxruntime

Perform:

* output parity testing
* tensor shape checks
* NaN detection
* latency benchmarking

Save:
models/model.onnx

---

## PHASE 5 — MQL5 ONNX WRAPPER

Create:
MQL5/Include/OnnxModelWrapper.mqh

Requirements:

1. Load ONNX model
2. Create inference session
3. Allocate tensors
4. Normalize inputs
5. Run inference
6. Return confidence score

Support:

* CNN/LSTM sequence inputs
* rolling window buffers
* feature vectors

Implement:

* shape checks
* NaN guards
* invalid output protection
* inference timing metrics

Add extensive logging.

---

## PHASE 6 — STRATEGY PORTING

Port Python strategy logic to MQL5 EXACTLY.

Required components:

* SMC logic
* FVG detection
* MSS
* liquidity sweeps
* session boundaries
* ATR stops
* risk engine
* dynamic targets
* confidence gating
* cooldown logic

RULE:
NO REINTERPRETATION OF STRATEGY.

Port mathematically identical logic.

Validate parity between:

* Python outputs
* MQL5 outputs

Generate:
validation/parity_report.json

---

## PHASE 7 — BACKTEST VALIDATION

Create:
tools/run_mt5_backtest.py

Capabilities:

1. Launch Strategy Tester
2. Execute historical backtests
3. Export reports
4. Parse:

   * net pnl
   * sharpe
   * drawdown
   * expectancy
   * winrate
   * trade logs

Compare against Python backtest.

Alert if:

* metrics diverge > threshold
* execution mismatch
* slippage anomaly
* missing trades

---

## PHASE 8 — EXECUTION EDGE VALIDATION

Implement institutional-grade validation checks.

MANDATORY:

1. Monte Carlo trade reshuffling
2. Walk-forward validation
3. Purged K-fold validation
4. Latency stress tests
5. Spread/slippage perturbation
6. Execution delay simulation
7. Broker sensitivity analysis
8. Regime segmentation
9. Feature importance analysis
10. SHAP/LIME interpretability

Reject strategy if:

* Sharpe collapses under slippage
* edge disappears after costs
* ONNX inference unstable
* sensitivity too high
* feature drift detected

---

## PHASE 9 — INTERPRETABILITY

Before any live deployment:

Implement:

1. SHAP importance
2. Feature contribution ranking
3. Regime attribution
4. Confidence calibration
5. Drift detection
6. Prediction distribution analysis
7. False positive clustering

Generate:
reports/model_interpretability.md

Show:

* which SMC features drive decisions
* when model confidence fails
* which sessions perform best
* where edge degrades

---

## PHASE 10 — AI AGENT SELF-DEBUGGING

Implement autonomous run-review-fix loop.

Workflow:

1. compile
2. parse errors
3. fix code
4. rerun
5. launch tester
6. parse logs
7. fix runtime issues
8. repeat

Store memory:
.ai_memory/

Track:

* failed fixes
* successful patches
* recurring bugs
* MQL5 API caveats

---

## IMPORTANT ENGINEERING RULES

1. NEVER hallucinate MQL5 APIs
2. Verify every function against official MQL5 docs
3. Prefer deterministic code
4. Avoid hidden global state
5. Minimize latency
6. Avoid unnecessary dynamic allocations
7. Log every inference
8. Use structured logging
9. Use modular architecture
10. Keep Python and MQL5 mathematically aligned

---

## IMPORTANT RESEARCH TASK

Research and integrate best practices from:

* HFT execution systems
* quantitative trading infra
* MT5 institutional workflows
* MCP-based AI agent systems
* autonomous compile-debug loops

Specifically investigate:

* MetaEditor CLI automation
* MT5 MCP servers
* AI-assisted MQL5 development pipelines
* ONNX in MetaTrader 5
* automated tester orchestration

---

## FINAL OUTPUT

Deliverables required:

1. Fully compiling MQL5 EA
2. ONNX inference working in MT5
3. Autonomous compile/debug system
4. Structured logs
5. Backtest parity report
6. Interpretability report
7. Production deployment checklist
8. AI-agent memory system
9. Monte Carlo robustness validation
10. Latency/slippage robustness report

The system must be robust enough for institutional-style forward testing.

A few important realities before you deploy this:

Your reported metrics are statistically suspicious.

An 84–87% win rate with Sharpe 9–12 and max drawdown near 1% across multiple volatile assets usually indicates at least one of:

* leakage,
* execution fantasy,
* optimistic fills,
* target contamination,
* over-adaptation,
* hidden lookahead,
* or insufficient transaction-cost realism.

Professionals would immediately stress-test:

* slippage sensitivity,
* delayed fills,
* spread widening,
* walk-forward decay,
* live tick replay,
* regime instability,
* and feature leakage.

That’s why the “prove edge is real” phase matters more than MQL5 conversion.

The good news: your architecture direction is actually aligned with modern quant workflows:

* feature-engineered microstructure inputs,
* sequence models,
* adaptive retraining,
* execution-aware logic,
* confidence gating,
* and hybrid deterministic + ML execution.

That part is genuinely sophisticated.

The dangerous part is believing the backtest too early.

The professionals who survive are usually paranoid about their own results.


