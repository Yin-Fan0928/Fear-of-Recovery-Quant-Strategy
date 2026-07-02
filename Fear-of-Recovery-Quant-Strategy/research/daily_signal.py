# -*- coding: utf-8 -*-
"""
回本恐慌因子 + 定风波1择时 - 每日信号生成脚本
=============================================
完整策略：三层架构

第一层 - 环境过滤器（月频）：
  BULL (上证 > MA60×1.02) 或 BEAR (< MA60×0.98) 时交易，NEUTRAL空仓

第二层 - Q5选股（月频，每月初）：
  因子A ∈ [-5%,0%] + 因子B ≥ Q5 + vol20 < 3%
  排除ST/退市/北交所，等权买入

第三层 - 定风波择时（日频，09:55执行）：
  全市场早盘下跌宽度 > 40% → 当日空仓，否则持仓

交易规则：
  - 每月初按信号买入，月底清仓
  - 仅BULL/BEAR环境交易
  - 当月持仓期间，按定风波信号每日调仓（持仓/空仓）
  - 临时停牌：复牌后继续持有3个交易日再卖出

输入：stock_daily.csv（一致性预期数据目录）
输出：daily_signals.csv + full_factors.csv
定风波信号：由 dingfengbo1 脚本独立生成（09:55运行）
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
import sqlite3
import warnings
warnings.filterwarnings('ignore')

# =============================================
# 配置
# =============================================
STOCK_DATA = Path(r'E:\一致性预期\data\stock_daily.csv')
INDEX_DATA = Path(r'E:\低延迟趋势线（LLT）\data\sh_index.csv')
DB_PATH = r'E:\一致性预期\data\factor_data.db'
OUTPUT_DIR = Path(r'E:\回本恐慌\signals')
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# 因子参数
COST_WINDOW = 120           # 成本估算窗口（交易日）
DEEP_DD_THRESHOLD = 0.15    # 深套阈值
FB_QUANTILE = 0.8           # Q5分位数阈值
FA_LOWER = -0.05            # 成本偏差下限
FA_UPPER = 0.0              # 成本偏差上限

# 环境参数
MA60_WINDOW = 60
MA60_BULL = 1.02            # BULL: close > MA60 * 1.02
MA60_BEAR = 0.98            # BEAR: close < MA60 * 0.98

# 排除规则
EXCLUDE_ST = True           # 排除ST/*ST股票
EXCLUDE_DELISTED = True     # 排除已退市股票
EXCLUDE_BJ = True           # 排除北交所股票

# 波动率过滤
VOL_CAP = 0.03              # 20日波动率上限（3%）

# =============================================
# Step 1: 加载数据
# =============================================
print("[1/5] 加载日线数据...")
df = pd.read_csv(STOCK_DATA, parse_dates=['trade_date'])
df = df.sort_values(['ts_code', 'trade_date']).reset_index(drop=True)

print(f"      股票数: {df['ts_code'].nunique()}")
print(f"      日期范围: {df['trade_date'].min().date()} ~ {df['trade_date'].max().date()}")

# =============================================
# 过滤：排除ST/退市/北交所
# =============================================
if EXCLUDE_ST or EXCLUDE_DELISTED or EXCLUDE_BJ:
    print(f"\n[1.5/5] 排除ST/退市/北交所...")
    conn = sqlite3.connect(DB_PATH)
    basic = pd.read_sql("SELECT DISTINCT ts_code, name, status, market FROM stock_basic", conn)
    conn.close()
    basic['short'] = basic['ts_code'].str.split('.').str[0]
    df['short'] = df['ts_code'].str.split('.').str[0]
    merged = df[['short']].drop_duplicates().merge(basic, on='short', how='left')
    
    exclude_mask = pd.Series([False] * len(df))
    if EXCLUDE_ST:
        st_mask = merged['name'].str.contains('ST|\\*ST', na=False) | (merged['status'] == 'ST')
        st_codes = set(merged.loc[st_mask, 'short'].tolist())
        exclude_mask |= df['short'].isin(st_codes)
        print(f"      排除ST/*ST: {len(st_codes)} 只")
    if EXCLUDE_DELISTED:
        delist_mask = merged['status'] == 'Delisted'
        delist_codes = set(merged.loc[delist_mask, 'short'].tolist())
        exclude_mask |= df['short'].isin(delist_codes)
        print(f"      排除已退市: {len(delist_codes)} 只")
    if EXCLUDE_BJ:
        bj_mask = merged['market'].str.contains('BJ|北交', na=False) | merged['ts_code'].str.startswith('8')
        bj_codes = set(merged.loc[bj_mask, 'short'].tolist())
        exclude_mask |= df['short'].isin(bj_codes)
        print(f"      排除北交所: {len(bj_codes)} 只")
    
    df = df[~exclude_mask].reset_index(drop=True)
    print(f"      过滤后: {df['ts_code'].nunique()} 只股票, {len(df):,} 行")
    del merged, basic

print("\n[2/5] 加载上证指数...")
sh = pd.read_csv(INDEX_DATA, parse_dates=['trade_date'])
sh = sh.sort_values('trade_date').reset_index(drop=True)

# =============================================
# Step 2: 计算MA60环境分类
# =============================================
print("[3/5] 计算MA60环境...")
sh['ma60'] = sh['close'].rolling(MA60_WINDOW).mean()

regime_map = {}
for _, row in sh.iterrows():
    d = row['trade_date']
    c = row['close']
    m60 = row['ma60']
    if pd.isna(m60):
        continue
    if c > m60 * MA60_BULL:
        regime_map[d] = 'BULL'
    elif c < m60 * MA60_BEAR:
        regime_map[d] = 'BEAR'
    else:
        regime_map[d] = 'NEUTRAL'

regime_counts = pd.Series(list(regime_map.values())).value_counts()
for r in ['BULL', 'BEAR', 'NEUTRAL']:
    print(f"      {r}: {regime_counts.get(r, 0)} 天")

# =============================================
# Step 3: 逐股计算因子A和因子B
# =============================================
print("\n[4/5] 逐股计算因子...")

def calc_factors(stock_df):
    """返回添加了因子列的DataFrame"""
    if len(stock_df) < COST_WINDOW + 10:
        return None
    
    s = stock_df.copy().sort_values('trade_date')
    n = len(s)
    fa = np.full(n, np.nan)
    fb = np.full(n, np.nan)
    
    closes = s['close'].values
    turnovers = s['turnover_rate'].values
    
    # Factor A: 120天换手率加权成本
    for t in range(COST_WINDOW, n):
        w = turnovers[t-COST_WINDOW:t]
        ws = w.sum()
        if ws > 0:
            cost = np.sum(closes[t-COST_WINDOW:t] * w) / ws
            fa[t] = (closes[t] - cost) / cost
    
    # Factor B: 套牢补偿
    peak = 0.0
    dd_days = 0
    dd_depth = 0.0
    active_dd = False
    
    for t in range(1, n):
        if closes[t] > peak:
            peak = closes[t]
            if not active_dd:
                dd_days = 0
                dd_depth = 0.0
        
        drawdown = (peak - closes[t]) / peak
        
        if drawdown > DEEP_DD_THRESHOLD and not active_dd:
            active_dd = True
            dd_days = 1
            dd_depth = drawdown
        elif active_dd:
            if drawdown > DEEP_DD_THRESHOLD:
                dd_days += 1
                dd_depth = max(dd_depth, drawdown)
            else:
                active_dd = False
        
        fb[t] = dd_days * dd_depth
    
    s['factor_a'] = fa
    s['factor_b'] = fb
    
    # 计算20日波动率（日收益率标准差）
    rets = s['close'].pct_change()
    s['vol20'] = rets.rolling(20).std()
    
    return s

results = []
codes = list(df['ts_code'].unique())
for i, (code, grp) in enumerate(df.groupby('ts_code', sort=False)):
    res = calc_factors(grp)
    if res is not None:
        results.append(res)
    if (i + 1) % 200 == 0:
        print(f"      已处理 {i+1}/{len(codes)} 只...")

df_all = pd.concat(results, ignore_index=True)
print(f"      完成! {len(results)} 只股票, {len(df_all):,} 行")

# =============================================
# Step 4: 生成信号
# =============================================
print("\n[5/5] 生成信号...")

# 加入环境分类
df_all['regime'] = df_all['trade_date'].map(regime_map)

# 计算Q5阈值（全量数据）
fb_top20 = df_all['factor_b'].quantile(FB_QUANTILE)

# 信号条件
in_breakeven = (df_all['factor_a'] >= FA_LOWER) & (df_all['factor_a'] <= FA_UPPER)
is_compensated = df_all['factor_b'] >= fb_top20
is_tradable = df_all['regime'].isin(['BULL', 'BEAR'])
is_stable = df_all['vol20'] < VOL_CAP  # 波动率过滤

# 生成信号
df_all['signal'] = 0
df_all.loc[in_breakeven & is_compensated & is_tradable & is_stable, 'signal'] = 1

# 输出
output = df_all[['ts_code', 'trade_date', 'close', 'factor_a', 'factor_b', 'vol20', 'regime', 'signal']].copy()

# 输出每日信号清单（只保留signal=1的，便于月度建仓）
signal_days = output[output['signal'] == 1].sort_values(['trade_date', 'ts_code'])
signal_days.to_csv(OUTPUT_DIR / 'daily_signals.csv', index=False)

# 输出全量因子数据
output.to_csv(OUTPUT_DIR / 'full_factors.csv', index=False)

# 输出最近交易日的持仓建议
latest_date = df_all['trade_date'].max()
latest_regime = regime_map.get(latest_date, 'UNKNOWN')
latest_signals = signal_days[signal_days['trade_date'] == latest_date]

print(f"\n      Q5阈值 (factor_b >= {fb_top20:.2f})")
print(f"      波动率上限 (vol20 < {VOL_CAP:.2f})")
print(f"      总信号数: {signal_days['signal'].sum():,}")
print(f"      日均有信号股票: {signal_days.groupby('trade_date').size().mean():.1f} 只")
print(f"      最近交易日: {latest_date.date()}")
print(f"      最近环境: {latest_regime}")
if latest_regime in ['BULL', 'BEAR']:
    print(f"      今日信号: {len(latest_signals)} 只")
    print(f"      股票列表:")
    for _, r in latest_signals.iterrows():
        print(f"        {r['ts_code']}  close={r['close']:.2f}  fa={r['factor_a']:.4f}  fb={r['factor_b']:.1f}  vol20={r['vol20']:.4f}")
else:
    print(f"      当前NEUTRAL环境，空仓")

print(f"\n      输出文件:")
print(f"        {OUTPUT_DIR / 'daily_signals.csv'}")
print(f"        {OUTPUT_DIR / 'full_factors.csv'}")
print(f"\n完成!")
