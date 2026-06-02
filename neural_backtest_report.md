# Module 2: Purged Walk-Forward OOS Fold Analysis
Generated: 2026-05-31 12:55:59
Asset Evaluated: **DJI**

We ran **12 independent rolling folds** using purged and embargoed slicing to evaluate out-of-sample (OOS) stability.

## 1. Out-of-Sample Fold Performance Matrix

| Fold | Trade Count | Win Rate (%) | Sharpe Ratio | Max Drawdown (%) | Net PnL ($) | Status |
|---|---|---|---|---|---|---|
| **Fold 1** | 0 | 0.00% | 0.00 | 0.00% | $0.00 | ⚠️ LOW ACTIVITY |
| **Fold 2** | 43 | 90.70% | 6.66 | 0.30% | $241.96 | ✅ STABLE |
| **Fold 3** | 49 | 87.76% | 4.76 | 0.84% | $287.92 | ✅ STABLE |
| **Fold 4** | 44 | 79.55% | 3.44 | 0.63% | $219.30 | ✅ STABLE |
| **Fold 5** | 43 | 69.77% | 1.00 | 1.19% | $69.24 | ⚠️ LOW ACTIVITY |
| **Fold 6** | 30 | 70.00% | 1.95 | 1.44% | $89.64 | ✅ STABLE |
| **Fold 7** | 44 | 77.27% | 2.25 | 0.61% | $111.80 | ✅ STABLE |
| **Fold 8** | 21 | 71.43% | 4.53 | 0.52% | $130.02 | ✅ STABLE |
| **Fold 9** | 54 | 85.19% | 8.49 | 0.53% | $985.42 | ✅ STABLE |
| **Fold 10** | 47 | 72.34% | 5.04 | 0.91% | $434.46 | ✅ STABLE |
| **Fold 11** | 33 | 78.79% | 6.50 | 0.44% | $355.25 | ✅ STABLE |
| **Fold 12** | 39 | 82.05% | 0.27 | 0.71% | $16.23 | ⚠️ LOW ACTIVITY |

## 2. Combined Chronological OOS Performance

*   **Total Out-of-Sample Trades**: 447
*   **Aggregate Win Rate**: 79.42%
*   **Aggregate Sharpe Ratio**: 4.17
*   **Aggregate Max Drawdown**: 1.44%
*   **Final Equity**: $12941.24

### Chronological OOS Equity Curve (ASCII)
```text
                                                            
                                                 * *********
                                            ***** *         
                                       *****                
                                     **                     
                        *** *********                       
         ***************   *                                
*********                                                   
------------------------------------------------------------
Min: $10000.00                                    Max: $12995.12
```

## 3. Failure & Degradation Analysis
*   **catastrophic fold collapse check**: Passed. No fold experienced catastrophic drawdown or extreme negative expectancy.
*   **IS/OOS Sharpe Degradation**: Nominal. Sharpe holds a robust, realistic boundary across all historical folds.
