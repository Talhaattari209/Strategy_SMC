# Scenario Engine

The Scenario Engine converts raw market structure and zone states into actionable trade candidates.

## Primary Scenarios

### 1. Liquidity Sweep Reversal
- **Condition**: Price sweeps a significant structural high (SH) or low (SL) or an Equal High/Low (EQH/EQL).
- **Confirmation**: A displacement candle or rejection wick occurs within a fresh or tapped HTF zone.
- **Entry**: On rejection confirmation.

### 2. Level Respect Continuation
- **Condition**: Price returns to a fresh Order Block or FVG in alignment with the current structural bias (BOS/CHoCH).
- **Confirmation**: Price taps the zone and shows immediate momentum in the trend direction.
- **Entry**: On first touch or LTF confirmation.

### 3. Break and Retest
- **Condition**: A structural level or zone is broken with high displacement.
- **Confirmation**: Price returns to retest the broken level (often a flip from supply to demand or vice-versa).

## Candidate Generation Process

1.  **Context Check**: Verify HTF bias and session timing.
2.  **Scenario Matching**: Check if current price action fits any defined scenario templates.
3.  **Reasoning Chain**: Every candidate must have an explicit "Reasoning Chain" (e.g., "Swept London high + Rejecting H4 Supply + HTF Bearish Bias").
4.  **Risk Gates**: Apply exposure and cooldown filters.
