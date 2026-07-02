# Fear of Recovery — A-Share Quantitative Strategy

> **Dual-factor synergy model + MA60 regime filter + DingFengBo1 intraday timing**

A quantitative strategy for China A-shares based on behavioral finance. Captures the predictable price pressure when investors approach their breakeven point after a prolonged drawdown.

## Core Logic

**Factor A — Cost Bias:**
120-day turnover-weighted average cost vs current price: `(close - cost) / cost`

**Factor B — Entrapment Compensation:**
Duration of deep drawdown × maximum drawdown depth. Triggered when price falls >15% from peak.

**Synergy:**
- Factor A ∈ [-5%, 0%] → stock enters breakeven zone
- Factor B ≥ top 20% percentile (Q5) → strongest retention psychology
- → Reduced selling pressure → higher probability of continuation

## Strategy Architecture (4 Layers)

### Layer 1: Regime Filter (Monthly)
- **BULL** (SH Index > MA60×1.02) → Trade enabled
- **BEAR** (SH Index < MA60×0.98) → Trade enabled  
- **NEUTRAL** → No trading

### Layer 2: Stock Selection (Monthly, first trading day)
- Breakeven zone + Q5 compensation + low volatility (<3%)
- Exclude ST, delisted, Beijing Stock Exchange stocks
- Equal-weight allocation

### Layer 3: DingFengBo1 Intraday Timing (Daily, 09:55)
- Early market decline breadth > 40% → Go to cash
- Early market decline breadth ≤ 40% → Stay invested

### Layer 4: Month-End Liquidation
- Close all positions on last trading day

## Performance Summary (Feb 2023 — May 2026)

| Metric | Strategy + Timing | CSI 300 |
|--------|:---------------:|:-------:|
| **Total Return** | **+176.78%** | +17.00% |
| **Annualized Return** | **+40.33%** | +7.91% |
| **Sharpe Ratio** | **1.961** | 0.498 |
| **Max Drawdown** | **-8.93%** | -24.44% |
| **Calmar Ratio** | **4.52** | 0.32 |

## Project Structure

```
fear-of-recovery/
├── research/
│   ├── dual_factor_backtest.py    # Factor calculation & backtesting
│   └── daily_signal.py            # Daily signal generation
├── docs/
│   └── STRATEGY.md                # Full strategy documentation (English)
├── results/
│   └── tearsheet_full.html        # Interactive performance tearsheet
├── .gitignore
└── README.md
```

## Requirements

- Python 3.10+
- pandas, numpy, plotly
- RiceQuant rqdatac (for DingFengBo1 signal computation)

## Quick Start

```bash
# 1. Compute factors and generate backtest
python research/dual_factor_backtest.py

# 2. Generate daily signals
python research/daily_signal.py
```

---

**Author: Yifan** | Built for A-share quantitative research
"# Fear-of-Recovery-Quant-Strategy" 
