a few things I learned the hard way building something similar:

1/ defining "structure break" precisely is harder than it sounds. You'll want to parameterize what counts as a valid swing high/low (lookback period, minimum move %, etc.) and test sensitivity across multiple timeframes.

2/ order block identification gets noisy on lower timeframes. I found filtering by volume imbalance at those zones helped a lot.

3/ backtesting SMC logic is tricky because a lot of it is inherently discretionary. The more you can reduce to concrete rules early on, the more useful your backtest results will be.