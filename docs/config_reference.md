# Configuration Reference

The system is configured via `src/config/default_config.yaml`.

## Global Settings

| Parameter | Description | Default |
| :--- | :--- | :--- |
| `symbol` | Trading pair | `BTCUSD` |
| `timeframes` | List of timeframes to monitor | `[D1, H4, H1]` |
| `risk_per_trade` | % of equity to risk | `0.01` |

## Market Model Settings

| Parameter | Description | Default |
| :--- | :--- | :--- |
| `fractal_period` | Number of bars for swing point detection | `3` |
| `displacement_ratio` | Body size relative to avg for impulse | `1.5` |
| `liquidity_tolerance` | Pip tolerance for EQH/EQL | `0.0001` |

## Zone Engine Settings

| Parameter | Description | Default |
| :--- | :--- | :--- |
| `decay_bars` | Bars before a zone is invalidated | `500` |
| `mitigation_threshold` | Penetration % to mark mitigated | `0.5` |

## ML Pipeline Settings

| Parameter | Description | Default |
| :--- | :--- | :--- |
| `meta_threshold` | Minimum probability to accept trade | `0.6` |
| `embargo_bars` | Bars to gap between train/test | `100` |
