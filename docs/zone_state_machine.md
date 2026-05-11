# Zone State Machine

The Zone Engine manages a strictly defined lifecycle for Order Blocks (OB) and Fair Value Gaps (FVG).

## State Definitions

| State | Description |
| :--- | :--- |
| `FRESH` | Newly detected zone. Price has not returned to it yet. |
| `TAPPED` | Price has entered the zone for the first time. |
| `MITIGATED` | Price has penetrated significantly (typically >50%) or reacted and moved away. |
| `BROKEN` | Price has closed beyond the zone's boundary. |
| `INVALID` | Zone is discarded due to time decay or being superseded by a newer, higher-priority zone. |

## State Transitions

1.  **Fresh -> Tapped**: Triggered when a candle high/low enters the zone boundaries.
2.  **Tapped -> Mitigated**: Triggered when price penetrates more than 50% of the zone or remains within the zone for a specific duration before exiting.
3.  **Tapped/Fresh -> Broken**: Triggered by a candle close beyond the zone.
4.  **Any -> Invalid**: Triggered by the "Time Decay" rule (default 500 bars) or if a higher timeframe zone overlaps and takes precedence.

## Multi-timeframe Precedence

The engine ranks zones based on their originating timeframe. 
- **Priority 1**: Daily (D1)
- **Priority 2**: 4-Hour (H4)
- **Priority 3**: 1-Hour (H1)

Setup evaluation always checks for HTF zone alignment before considering LTF entries.
