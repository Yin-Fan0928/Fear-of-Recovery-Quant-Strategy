# Fear of Recovery — Full Strategy Documentation

> **Dual-Factor Synergy Model + MA60 Regime Filter + DingFengBo1 Timing**

---

## 1. Core Philosophy

When a stock drops from a high and then rebounds, as its price approaches the average cost basis of holders, those holders face a psychological dilemma: *"Should I sell at breakeven, or hold for more?"*

This creates a predictable behavioral effect: **The longer and deeper investors have been trapped, the more reluctant they are to sell at breakeven → lower selling pressure → higher probability of continued upside.**

### Factor A — Cost Bias

```
factor_a = (close - cost) / cost
cost = 120-day turnover-weighted average cost
```

| Value | Meaning |
|:----:|:--------|
| -10% | Deeply underwater |
| **-5% ~ 0%** | **Breakeven zone ← Entry signal** |
| 0%+ | In profit, out of breakeven zone |

### Factor B — Entrapment Compensation

```
factor_b = drawdown_days × max_drawdown_depth
```

- Triggered when price falls > **15%** from its peak
- Each additional day in deep drawdown increments the counter
- Depth = max drawdown from peak to trough
- **Q5** = top 20% of all stocks (threshold ~320+)

### Dual-Factor Synergy

```
A ∈ [-5%, 0%]  → Stock enters breakeven zone, holder faces sell/hold decision
B ≥ Q5         → Deepest/longest entrapment → strongest hold psychology
→ Reduced selling pressure → higher probability of further gains → LONG signal
```

---

## 2. Strategy Architecture (4 Layers)

### Layer 1: Regime Filter (Monthly)

Check Shanghai Composite Index vs MA60 on the first trading day of each month:

| Condition | Regime | Action |
|:---------|:-----:|:-------|
| Close > MA60 × 1.02 | **BULL** | ✅ Trade this month |
| Close < MA60 × 0.98 | **BEAR** | ✅ Trade this month |
| Otherwise | **NEUTRAL** | ❌ Cash, no trading |

### Layer 2: Stock Selection (Monthly)

**Entry conditions (all three must be met):**
1. **Factor A ∈ [-5%, 0%]** — Breakeven zone
2. **Factor B ≥ Q5 (top 20%)** — Strongest compensation effect
3. **20-day volatility < 3%** — Exclude lottery-type high-volatility stocks

**Exclusions:** ST/*ST stocks, delisted stocks, Beijing Stock Exchange (767 eligible stocks)

**Positioning:** Equal-weight allocation across all qualifying stocks

### Layer 3: DingFengBo1 Intraday Timing (Daily)

Check market-wide early-session decline breadth at **09:55 CST** each trading day:

| Early Decline Breadth | Signal | Action |
|:--------------------:|:-----:|:-------|
| ≤ 40% | S=1 (Invested) | Hold all positions |
| > 40% | S=0 (Cash) | Liquidate all positions |

Signal computed from 09:55 price vs open price across all A-shares (ex-ST/new/suspended). **No look-ahead bias.**

### Layer 4: Month-End Liquidation

Force-close all positions on the last trading day of the month. The next month starts fresh from Layer 1.

---

## 3. Trading Rules Summary

| Rule | Detail |
|:----|:-------|
| Rebalance Frequency | Monthly (buy 1st trading day, sell last) |
| Intraday Timing | DingFengBo1 daily at 09:55 (cash/hold toggle) |
| Suspension Handling | Hold for 3 more trading days after resumption |
| Position Sizing | Equal-weight, dynamically computed from available cash |
| Transaction Cost | 0.08% per side |
| Universe | All A-shares excluding ST/delisted/BSE (~767 stocks) |

---

## 4. Backtest Performance

### Full Period (Feb 2023 — May 2026, ~3.3 years)

| Metric | Monthly Only | **+ DingFengBo1** | CSI 300 |
|:-------|:-----------:|:-----------------:|:-------:|
| **Total Return** | +79.04% | **+176.78%** | +17.00% |
| **Annualized Return** | +16.64% | **+40.33%** | +7.91% |
| **Sharpe Ratio** | 1.368 | **1.961** | 0.498 |
| **Max Drawdown** | -10.86% | **-8.93%** | -24.44% |
| **Calmar Ratio** | 1.53 | **4.52** | 0.32 |
| Monthly Win Rate | 59% | 59% | — |
| Active Months | 27/41 | 27/41 | — |

> 14 NEUTRAL months skipped (no trading).

### 2026 Jan — May

| Month | Regime | Stocks | Monthly Only | **+ DingFengBo1** | SH Index |
|:----:|:-----:|:-----:|:-----------:|:-----------------:|:--------:|
| Jan | BULL | 59 | +6.76% | **+4.95%** | +2.35% |
| Feb | NEUTRAL | Cash | 0% | 0% | +3.66% |
| Mar | BULL | 43 | -7.88% | **+1.49%** | -6.95% |
| Apr | BEAR | 42 | +6.18% | **+8.75%** | +4.14% |
| May | BULL | 44 | -1.04% | **-0.63%** | -2.20% |
| **Cumulative** | | | **+3.33%** | **+15.10%** | +0.55% |

---

## 5. DingFengBo1 Signal Summary

| Period | Total Days | Invested Days | Invested % |
|:------|:---------:|:------------:|:----------:|
| 2015-2025 (full) | 2,674 | 905 | 34% |
| 2026 | 114 | 35 | **31%** |

**2026 monthly signal breakdown:**

| Month | Trading Days | Invested Days | Hold Rate |
|:----:|:-----------:|:-------------:|:---------:|
| Jan | 20 | 7 | 35% |
| Feb | 14 | 6 | 43% |
| Mar | 22 | 7 | 32% |
| Apr | 21 | 7 | 33% |
| May | 18 | 4 | **22%** |
| Jun | 19 | 4 | 21% |

---

## 6. Project Files

| File | Description |
|:----|:------------|
| `research/dual_factor_backtest.py` | Factor computation & full backtest |
| `research/daily_signal.py` | Daily signal generation script |
| `results/tearsheet_full.html` | Interactive performance tearsheet ★ |
| `README.md` | Project overview |

---

**Author: Yifan** | Built for A-share quantitative research
