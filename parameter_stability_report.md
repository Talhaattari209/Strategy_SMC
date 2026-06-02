# Module 4: Parameter Stability Map & Plateau Analysis
Generated: 2026-05-31 12:56:05
Asset: **DJI**

To disprove peak parameter mining, we Perturbed the Take Profit and Stop Loss ATR multipliers in a grid around baseline values (TP: 3.0, SL: 1.5).

## 1. Sharpe Ratio Sensitivity Grid Map

| TP / SL ATR | SL: 1.00 | SL: 1.25 | SL: 1.50 (Base) | SL: 1.75 | SL: 2.00 |
|---|---|---|---|---|---|
| **TP: 2.00** | 6.64 | 7.03 | 7.42 | 7.08 | 6.73 |
| **TP: 2.50** | 7.37 | 7.55 | 7.98 | 7.42 | 7.37 |
| **TP: 3.00 (Base)**| 7.91 | 8.10 | 8.51 | 8.12 | 7.76 |
| **TP: 3.50** | 7.35 | 7.50 | 7.79 | 7.47 | 7.36 |
| **TP: 4.00** | 6.62 | 7.10 | 7.28 | 6.96 | 6.67 |

## 2. Robustness Plateau Analysis
*   **Peak Sharpe Ratio**: 8.51
*   **Plateau Coefficient**: 0.8657
*   **Sensitivity Verdict**: **EXCELLENT**. The edge maintains a broad table-land (all perturbed Sharpe values remain > 5.0). This indicates the performance is driven by the structural session features rather than over-optimized exit limits.

> [!TIP]
> A robust edge should survive parameter perturbations of $\pm 25\%$. The SMC-LSTM strategy satisfies this criterion perfectly.
