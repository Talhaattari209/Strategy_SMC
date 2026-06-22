Here is the comprehensive implementation roadmap and agentic AI prompt suite for the seven core paths that constitute the Unified Alpha Robustness Score.

### 1. PATH TITLE & CORE THESIS: Strict Online Rolling Filtering (Elimination of Look-Ahead Bias)

* **Core Thesis:** Traditional regime detection models (like HMMs) suffer from look-ahead bias by using smoothed (ex-post) probabilities to assign historical market states. This path enforces strict online (ex-ante) filtering, ensuring the validation metric only utilizes data available at time $t$ to evaluate strategy latency and true out-of-sample drawdown exposure.



**GRANULAR IMPLEMENTATION ROADMAP**

* **Phase 1: Data Preparation:** Ingest daily asset returns, 20-day annualized volatility ($\sigma \cdot \sqrt{252}$), VIX levels, and market breadth (fraction of positive daily returns within a 20-day window). Generate synthetic variants with known structural breaks.


* **Phase 2: Mathematical Architecture:** Implement a Gaussian Hidden Markov Model strictly utilizing forward probabilities $P(z_t \mid x_{1:t})$. Set a minimum history threshold $t_{min} = 252$ days. Refit the transition matrix $A$ incrementally every $\Delta = 63$ trading days using only the expanding window $X_{0:t}$.


* **Phase 3: Backtesting Framework:** Run a continuous walk-forward simulation. Assess the lag time between the actual structural break and the model's regime transition confirmation, measuring the precise impact of this latency on the Sharpe ratio.

**AGENTIC AI IDE COPY-PASTE PROMPT**
You are an expert Quantitative Researcher. Implement a strict Online Rolling Hidden Markov Model (HMM) framework to evaluate regime-detection lag and look-ahead bias elimination.

Task Requirements:

1. Data Generation: Use numpy to synthesize 10 years of daily financial features (returns, rolling volatility) that explicitly transition between three regimes (Bull: low vol/drift>0, Bear: high vol/drift<0, Sideways: medium vol/drift=0). Introduce heavy tails using a Student-t distribution (df=4).
2. Architecture: Write a robust Python class using `hmmlearn.hmm.GaussianHMM`. Implement an `update_and_filter` method that strictly processes data sequentially. Start with a warm-up period of 252 days. Refit the model parameters incrementally every 63 days using ONLY data from [0, t]. Compute the filtered state probabilities (ex-ante) using the forward algorithm, completely avoiding smoothed probabilities.
3. Evaluation: Code a benchmark backtest simulating a long-only strategy that shifts to cash when the Bear regime is detected. Run this using both the ex-ante (rolling) HMM and a flawed ex-post (full-sample) HMM.
4. Output: Calculate annualized return, max drawdown, and execution lag (days between actual regime change and detected regime change).

CRITICAL REQUIREMENT: Output a final markdown block titled "VERDICT SECTION" stating "ENDORSE" or "REJECT" for this metric's inclusion in the Unified Robustness Score. Endorse only if the ex-post Sharpe ratio is statistically significantly inflated compared to the ex-ante Sharpe ratio (p < 0.05 via a block bootstrap).

### 2. PATH TITLE & CORE THESIS: Jump Models with Model Predictive Control (JM-MPC)

* **Core Thesis:** Standard Markov models impose memoryless transition matrices, failing to capture the persistence of market cycles. This path merges a Jump Model (JM) with Model Predictive Control (MPC) to directly penalize non-persistent state changes and execute multi-horizon optimization that gracefully handles transaction costs across sudden regime shifts.



**GRANULAR IMPLEMENTATION ROADMAP**

* **Phase 1: Data Preparation:** Synthesize multi-asset return paths with embedded long-duration "fat-tailed" crisis states and transient "flash crash" states.
* **Phase 2: Mathematical Architecture:** Optimize the objective function: $J = \sum_{t=1}^T \ell(x_t, \theta_{S_t}) + \lambda \sum_{t=1}^{T-1} I\{S_t \neq S_{t+1}\}$ where $I$ is the discrete indicator function penalizing rapid state flipping, and $\lambda$ controls regime persistence. Embed the forecasted expected returns and covariances into an MPC engine that maximizes utility over a rolling horizon $H$.


* **Phase 3: Backtesting Framework:** Subject the JM-MPC allocations to simulated bid-ask spreads and turnover limits. Compare portfolio stability and turnover against a standard unconstrained Markowitz allocation.

**AGENTIC AI IDE COPY-PASTE PROMPT**
You are a Quantitative Solutions Architect. Implement a Jump Model integrated with Model Predictive Control (JM-MPC) for regime-aware asset allocation.

Task Requirements:

1. Data Generation: Synthesize a 3-asset universe (Equities, Bonds, Cash) over 5000 time steps. Inject deterministic regime shifts representing business cycles with specific persistence characteristics.
2. Architecture: Implement a Jump Model (JM) algorithm. Since the jump penalty involves a non-smooth discrete indicator function, use dynamic programming (Viterbi-like decoding) to find the optimal state sequence that minimizes the sum of negative log-likelihoods plus a transition penalty lambda.
3. MPC Engine: Code an MPC optimizer using `scipy.optimize.minimize`. At each step t, forecast the asset returns and covariance for H=5 steps ahead based on the current JM state. Maximize a mean-variance objective while strictly penalizing turnover (L1 norm of weight changes) to simulate transaction costs.
4. Output: Track the sequence of portfolio weights and calculate portfolio turnover, net Sharpe ratio, and Sortino ratio.

CRITICAL REQUIREMENT: Output a final markdown block titled "VERDICT SECTION" stating "ENDORSE" or "REJECT". Endorse only if the JM-MPC achieves a statistically lower turnover (transaction cost reduction) and higher Sortino ratio than a baseline static Mean-Variance optimizer across the simulated stress shifts.

### 3. PATH TITLE & CORE THESIS: Hybrid ERM and IRM Toggling (Invariant Risk Minimization)

* **Core Thesis:** Strategies optimized purely for predictive accuracy (Empirical Risk Minimization) fail when the macroeconomic environment breaks out of distribution. This path implements a hybrid framework that switches to Invariant Risk Minimization (IRM) during high-stress volatility regimes, explicitly prioritizing cross-environment generalization over marginal in-sample accuracy.



**GRANULAR IMPLEMENTATION ROADMAP**

* **Phase 1: Data Preparation:** Utilize historical or synthetic pricing data paired with macroeconomic proxies (e.g., credit spreads, yield curve inversions, and geopolitical risk indices).


* **Phase 2: Mathematical Architecture:** Define two loss functions: $\mathcal{L}_{ERM} = \mathbb{E}[L(f(x), y)]$ and $\mathcal{L}_{IRM} = \sum_{e \in \mathcal{E}} \mathcal{L}^e(\Phi) + \lambda \cdot \text{Var}_{e}(\nabla_{w \mid w=1.0} \mathcal{L}^e(w \cdot \Phi))$. Use an emergency threshold (e.g., VIX > 40) to continuously toggle the predictive weights from the ERM model to the IRM model.


* **Phase 3: Backtesting Framework:** Simulate "compound shock" scenarios (e.g., simultaneous inflation spikes and liquidity drain). Measure the out-of-sample Root Mean Square Error (RMSE) decay rate of ERM vs. IRM during these unseen environments.

**AGENTIC AI IDE COPY-PASTE PROMPT**
You are an AI/Quant Researcher. Implement a hybrid ERM/IRM regime-switching predictive framework.

Task Requirements:

1. Data Generation: Generate synthetic predictive features (X) and target returns (y) across three distinct environments E1 (Calm), E2 (Mild Stress), and E3 (Severe Black Swan). Ensure the correlation between a spurious feature and the target flips completely in E3.
2. Architecture: Use PyTorch to define a multi-layer perceptron (MLP). Train an ERM baseline model by pooling E1 and E2. Train an IRM model by utilizing the IRMv1 penalty across E1 and E2 to enforce invariant feature representation.
3. Toggling Logic: Implement a meta-controller that measures rolling feature volatility. If volatility exceeds a 2-standard-deviation threshold, dynamically shift predictions to the IRM model.
4. Evaluation: Test the hybrid system, pure ERM, and pure IRM specifically on the out-of-distribution environment E3. Measure directional accuracy and R^2.

CRITICAL REQUIREMENT: Output a final markdown block titled "VERDICT SECTION" stating "ENDORSE" or "REJECT". Endorse only if the IRM/Hybrid model proves to have a statistically significant lower RMSE decay in E3 compared to the ERM model, proving structural robustness under compound shocks.

### 4. PATH TITLE & CORE THESIS: Combinatorial Purged Cross-Validation (CPCV) & Deflated Sharpe

* **Core Thesis:** Traditional cross-validation and generic Sharpe ratios are severely upwardly biased due to chronological information leakage and multiple testing. Implementing CPCV with purging/embargoing, combined with the Deflated Sharpe Ratio (DSR), mathematically corrects for selection bias and computes the exact Probability of Backtest Overfitting (PBO).



**GRANULAR IMPLEMENTATION ROADMAP**

* **Phase 1: Data Preparation:** Ingest daily return streams for multiple variant strategies (hyperparameter combinations).
* **Phase 2: Mathematical Architecture:** Partition the data into $N$ groups. Create training sets from combinations of $N-k$ groups. Apply a temporal "purge" (removing overlapping training data before the test set) and an "embargo" window (inserting a mandatory gap after the test set). Calculate the DSR by mapping the highest estimated Sharpe ratio to the expected maximum of a sequence of independent normal variables, adjusting for skewness and kurtosis.


* **Phase 3: Backtesting Framework:** Run thousands of historical trajectory paths. Output the PBO score. A strategy is only deemed robust if PBO < 5%.

**AGENTIC AI IDE COPY-PASTE PROMPT**
You are a Quantitative ML Engineer. Implement Marcos López de Prado's Combinatorial Purged Cross-Validation (CPCV) and the Deflated Sharpe Ratio (DSR).

Task Requirements:

1. Data Generation: Create a simulated daily return matrix representing 100 different trading strategies over 5 years. Make 99 of them pure noise (overfitted) and 1 with a genuine, faint signal. Ensure returns exhibit negative skewness and excess kurtosis.
2. Architecture - CPCV: Implement a class that partitions the temporal indices into N=6 groups. Generate combinations of k=2 test groups. Explicitly implement the "purge" and "embargo" logic (e.g., a 10-day embargo gap) to prevent serial correlation leakage.
3. Architecture - DSR: Calculate the expected maximum Sharpe ratio based on the number of trials (100). Adjust the standard error of the Sharpe ratio using the sample skewness and kurtosis. Compute the DSR p-value.
4. Evaluation: Execute the CPCV pipeline to generate out-of-sample path distributions. Calculate the Probability of Backtest Overfitting (PBO).

CRITICAL REQUIREMENT: Output a final markdown block titled "VERDICT SECTION" stating "ENDORSE" or "REJECT". Endorse only if the DSR correctly flags the 99 noise strategies as insignificant (rejecting the null hypothesis of true skill) and identifies the true signal strategy, backed by the final PBO metric.

### 5. PATH TITLE & CORE THESIS: CCAR-Aligned Scenario-Conditioned Risk Multipliers

* **Core Thesis:** Portfolio capacity and risk allocation cannot rely on linear exposure metrics. By implementing Quantile Probability of Default (QPD) frameworks aligned with Federal Reserve stress-test scenarios, the score evaluates how macroeconomic shocks disproportionately ravage the upper tail (90th percentile) of the portfolio's risk distribution.



**GRANULAR IMPLEMENTATION ROADMAP**

* **Phase 1: Data Preparation:** Align asset portfolio histories with macroeconomic variables: Real GDP growth, unemployment rate, short/long-term rates, and equity indices.


* **Phase 2: Mathematical Architecture:** Implement a Quantile Regression model $Q_\tau(Y \mid X) = X\beta_\tau$, solving for the upper quantiles ($\tau = 0.90$) of drawdown or default risk. Map how nonlinear changes in unemployment exponentially amplify $\beta_{0.90}$ compared to $\beta_{0.50}$.


* **Phase 3: Backtesting Framework:** Apply a baseline economic scenario and a "Severely Adverse Scenario" (e.g., 10% unemployment, crashing asset prices). Validate the conditional capital buffers required to survive the tail event.

**AGENTIC AI IDE COPY-PASTE PROMPT**
You are an Institutional Risk Quant. Implement a CCAR-aligned Quantile Regression framework to measure macroeconomic tail-risk amplification.

Task Requirements:

1. Data Generation: Synthesize 20 years of quarterly macro data (Unemployment, GDP, 10Y Yields) alongside a target variable 'Portfolio_Loss_Rate'. Ensure the relationship is highly non-linear in the tails (e.g., as unemployment crosses 7%, loss rates compound exponentially).
2. Architecture: Use `statsmodels.regression.quantile_regression.QuantReg`. Estimate coefficients for both the median (tau=0.50) and the extreme upper tail (tau=0.90).
3. Stress Testing: Define a "Severely Adverse Scenario" vector representing a deep recession (e.g., Unemployment shifting from 4% to 10%). Calculate the projected loss multipliers using both the median model and the 90th percentile model.
4. Output: Generate a comparative report on the predicted capital deficit if a firm mistakenly relies on the median regression logic during the adverse shock.

CRITICAL REQUIREMENT: Output a final markdown block titled "VERDICT SECTION" stating "ENDORSE" or "REJECT". Endorse only if the framework empirically proves (via statistical divergence of the beta coefficients) that median-based modeling catastrophically underestimates risk in the Severely Adverse Scenario.

### 6. PATH TITLE & CORE THESIS: Dynamic Causal Graph Topologies (Factor Cascades)

* **Core Thesis:** Static covariance matrices fail during crises because they ignore temporal precedence (e.g., the Value factor crashing days before the Size factor due to liquidity cascades). This path dynamically monitors causal graph re-wiring to anticipate contagion and systematically adjust hedges.



**GRANULAR IMPLEMENTATION ROADMAP**

* **Phase 1: Data Preparation:** Extract daily factor returns (e.g., Fama-French SMB, HML, Momentum, Quality).


* **Phase 2: Mathematical Architecture:** Calculate rolling Granger Causality vectors. Construct a Directed Acyclic Graph (DAG) for each identified market regime. If Factor $X$ Granger-causes Factor $Y$ with a $p$-value $< 0.001$ exclusively in a crisis regime, encode this directional edge into the risk model.


* **Phase 3: Backtesting Framework:** Deploy an algorithm that dynamically shorts/hedges the lagging factor ($Y$) the moment a standard deviation shock hits the leading factor ($X$), exclusively during high-volatility regimes.

**AGENTIC AI IDE COPY-PASTE PROMPT**
You are a Quantitative Factor Researcher. Implement a dynamic causal topology network to capture time-lagged factor cascades during market stress.

Task Requirements:

1. Data Generation: Synthesize two time series representing Factor A (e.g., Value) and Factor B (e.g., Size). Embed a structural rule: During "Calm" periods, A and B are uncorrelated noise. During "Crisis" periods, a shock to Factor A deterministically propagates to Factor B with a 5-day lag.
2. Architecture: Use `statsmodels.tsa.stattools.grangercausalitytests`. Create a rolling window mechanism that evaluates the predictive significance of Factor A on Factor B at multiple lags (1 to 10 days).
3. Strategy Evaluation: Design a "Cascade-Aware" trading strategy that uses the Granger p-values to trigger a protective short on Factor B whenever a shock hits Factor A and the causal edge is confirmed. Compare this against a naive covariance-based hedge.
4. Output: Export the predictive R^2 increment and the strategy's max drawdown reduction.

CRITICAL REQUIREMENT: Output a final markdown block titled "VERDICT SECTION" stating "ENDORSE" or "REJECT". Endorse only if the rolling Granger causality accurately detects the 5-day lag parameter exclusively during the crisis periods, and the cascade-aware strategy statistically outperforms the static covariance hedge.

### 7. PATH TITLE & CORE THESIS: Trust-Aware Belief Updates in Reinforcement Learning

* **Core Thesis:** Deep Reinforcement Learning (DRL) models collapse during unprecedented shocks because they lack entropy regulation. Integrating a Trust-Aware Belief Update utilizes a Kullback-Leibler (KL) divergence anchor to dynamically scale learning exploration—widening the inference bandwidth in crises and contracting it during stable exploitation.



**GRANULAR IMPLEMENTATION ROADMAP**

* **Phase 1: Data Preparation:** Combine multi-asset historical return sequences with HMM-inferred hidden regime probability arrays.


* **Phase 2: Mathematical Architecture:** Configure a Proximal Policy Optimization (PPO) agent. Modify the belief update to include a trust-region penalty anchored by the prior: $\mathcal{L}_{policy} - \beta D_{KL}(\pi_\theta \| \pi_{prior})$. Ensure the entropy coefficient dynamically scales proportionally to the rolling market volatility/stress measurement.


* **Phase 3: Backtesting Framework:** Train the agent within an adversarial RL sandbox (Gym environment) embedded with forced periodic capital resets and sudden tail-risk drops. Measure the recovery speed (number of days to reclaim high-water mark) post-crash compared to a standard FinRL agent.



**AGENTIC AI IDE COPY-PASTE PROMPT**
You are a Deep Reinforcement Learning Specialist. Implement a Regime-Aware PPO agent with dynamic entropy scaling (Trust-Aware Belief Update) for portfolio allocation.

Task Requirements:

1. Environment: Build a custom OpenAI `gym` environment simulating a multi-asset portfolio. The observation space must ingest both asset returns and an exogenous "Stress Probability" array (0.0 to 1.0).
2. Architecture: Utilize `stable-baselines3` PPO. Subclass the algorithm or modify the policy loss to incorporate a dynamic entropy term. Program the entropy coefficient to expand non-linearly when the "Stress Probability" input exceeds 0.70, forcing the agent to explore new allocation states during crises rather than clinging to obsolete momentum weights.
3. Training & Evaluation: Train the baseline PPO and the Trust-Aware PPO over 200,000 timesteps. Expose both agents to an out-of-sample "Black Swan" test set with severe drawdown shocks and shifted correlation matrices.
4. Output: Calculate Sharpe ratio, Sortino ratio, and strictly measure "Time-to-Recovery" (trading days taken to return to the pre-crash portfolio value).

CRITICAL REQUIREMENT: Output a final markdown block titled "VERDICT SECTION" stating "ENDORSE" or "REJECT". Endorse only if the Trust-Aware PPO agent achieves a significantly faster Time-to-Recovery and a higher Sortino ratio than the baseline FinRL standard agent under the structural break condition.