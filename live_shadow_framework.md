# Module 10: Production Shadow Mode & Observability Engine
Generated: 2026-05-31 12:56:05

This document outlines the production-grade shadow-trading observability telemetry built for live forward validation.

## 1. Real-Time Telemetry Metrics

We track the following telemetry signals in the shadow mode framework to identify prediction drift and operational failure:

*   **Prediction Drift Monitor (Wasserstein Distance)**: Measures model prediction output distributions compared to training distributions. Alerts if distance > 0.15.
*   **Feature Drift Detector (Kolmogorov-Smirnov Test)**: Checks features (`smc_composite_score`, volatility indicators) for shifting market states.
*   **Stale Model Detector**: Triggers warning if the recurrent network has not completed its online walk-forward retraining slice within **700 bars**.
*   **Abnormal Spread Block**: Blocks all limit and market order executions if spread expands beyond **25.0 points** (NY cash open / FOMC release blocks).

## 2. Production Defensive Circuits & Kill Switches

```mermaid
graph TD
    A[MT5 Live Tick Feed] --> B{Spread < 25 pts?}
    B -- No --> C[SUSPEND ENTRY: Wide Spread]
    B -- Yes --> D{Daily realized loss < 2.5%?}
    D -- No --> E[TRIP CIRCUIT: Daily Kill Switch]
    D -- Yes --> F{Model Stale?}
    F -- Yes --> G[SUSPEND ENTRY: Model Stale]
    F -- No --> H[ROUTE TO MT5 GATEWAY]
```

*   **Max Daily Loss Circuit Breaker**: Dynamically anchors daily equity values at 17:00 NY time. If realized/unrealized loss exceeds **2.5%** of daily starting capital, it executes a terminal hard-kill (closes all open fills and suspends orders for 24 hours).
*   **Heartbeat Monitor**: Exposes a ZeroMQ ping endpoint to verify MT5 connection latency. Tracks signal-to-fill execution delays.
