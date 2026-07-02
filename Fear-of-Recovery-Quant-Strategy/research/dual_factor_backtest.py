"""
双因子协同模型 - 回本恐慌因子回测
======================================
因子A: 成本偏差因子 (120天换手率加权成本)
因子B: 套牢补偿因子 (深套天数 × 深度)

仅做多信号：
  - 成本偏差 ∈ [-5%, 0%] (进入回本区)
  - 套牢补偿高 → 补偿效应 → 做多信号 (惜售逻辑)
  - 套牢补偿低 → 解套效应 → 无信号 (卖压大)

Author: 预期收集者
Date: 2026-06
"""

import pandas as pd
import numpy as np
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

# =========================================================
# 参数配置
# =========================================================
DATA_PATH = Path(r'E:\一致性预期\data\stock_daily.csv')
OUTPUT_PATH = Path(r'E:\回本恐慌\results')
OUTPUT_PATH.mkdir(parents=True, exist_ok=True)

# 因子参数
COST_WINDOW = 120          # 成本估算窗口
DEEP_DRAWDOWN_THRESHOLD = 0.15  # 深套阈值 -15%
BREAKEVEN_ZONES = [-0.05, -0.03]  # 两个备选阈值
BREAKEVEN_UPPER = 0.0     # 成本区间上限
HOLD_DAYS = 20             # 信号持有天数

# =========================================================
# Step 1: 加载数据
# =========================================================
print(">>> 加载日频数据...")
df = pd.read_csv(DATA_PATH, parse_dates=['trade_date'])
df = df.sort_values(['ts_code', 'trade_date']).reset_index(drop=True)
print(f"    行数: {len(df):,}, 股票数: {df['ts_code'].nunique()}, 日期: {df['trade_date'].min().date()} ~ {df['trade_date'].max().date()}")

# =========================================================
# Step 2: 逐股计算因子
# =========================================================
print("\n>>> 逐股计算双因子...")

def calc_dual_factors(stock_df):
    """对单只股票计算因子A和因子B"""
    if len(stock_df) < COST_WINDOW + 10:
        return None
    
    stock = stock_df.copy()
    stock = stock.sort_values('trade_date')
    
    n = len(stock)
    factor_a = np.full(n, np.nan)  # 成本偏差
    factor_b = np.full(n, np.nan)  # 套牢补偿
    
    # 滚动状态变量
    peak_high = np.full(n, np.nan)
    in_drawdown = np.full(n, False)   # 是否处于>15%回撤状态
    drawdown_days = np.full(n, 0)      # 连续深套天数
    max_drop_depth = np.full(n, 0.0)   # 本轮最大回撤深度
    
    closes = stock['close'].values
    turnover = stock['turnover_rate'].values
    
    # Factor A: 120天换手率加权成本
    for t in range(COST_WINDOW, n):
        w = turnover[t-COST_WINDOW:t]  # 换手率权重
        w_sum = w.sum()
        if w_sum > 0:
            cost = np.sum(closes[t-COST_WINDOW:t] * w) / w_sum
            factor_a[t] = (closes[t] - cost) / cost
    
    # Factor B: 套牢补偿 - 滚动跟踪高点回撤
    running_peak = 0.0
    running_peak_idx = 0
    dd_days = 0
    dd_max_depth = 0.0
    active_drawdown = False
    
    for t in range(1, n):
        # 更新滚动高点
        if closes[t] > running_peak:
            running_peak = closes[t]
            running_peak_idx = t
            # 创新高时重置回撤状态
            if not active_drawdown:
                dd_days = 0
                dd_max_depth = 0.0
        
        # 计算当前回撤
        drawdown = (running_peak - closes[t]) / running_peak
        
        if drawdown > DEEP_DRAWDOWN_THRESHOLD and not active_drawdown:
            # 首次跌破-15%阈值
            active_drawdown = True
            dd_days = 1
            dd_max_depth = drawdown
        elif active_drawdown:
            if drawdown > DEEP_DRAWDOWN_THRESHOLD:
                # 持续深套
                dd_days += 1
                dd_max_depth = max(dd_max_depth, drawdown)
            else:
                # 反弹回到-15%以内，深套结束
                active_drawdown = False
        
        # 记录
        peak_high[t] = running_peak
        in_drawdown[t] = active_drawdown
        drawdown_days[t] = dd_days
        max_drop_depth[t] = dd_max_depth
        
        # Factor B = 持续天数 × 深度 (仅在深套结束后保留)
        if not active_drawdown and dd_days > 0:
            factor_b[t] = dd_days * dd_max_depth
        elif active_drawdown:
            # 深套期间也用当前值
            factor_b[t] = dd_days * dd_max_depth
    
    stock['factor_a'] = factor_a
    stock['factor_b'] = factor_b
    stock['peak_high'] = peak_high
    stock['in_drawdown'] = in_drawdown
    stock['drawdown_days'] = drawdown_days
    stock['max_drop_depth'] = max_drop_depth
    
    return stock

# 逐股处理
results = []
for code, grp in df.groupby('ts_code', sort=False):
    res = calc_dual_factors(grp)
    if res is not None:
        results.append(res)
    
    if len(results) % 100 == 0:
        print(f"    已处理 {len(results)} 只股票...")

df_all = pd.concat(results, ignore_index=True)
print(f"    完成! 共处理 {len(results)} 只股票, {len(df_all):,} 行数据")

# =========================================================
# Step 3: 生成信号
# =========================================================
print("\n>>> 生成做多信号...")

# 分别测试两个阈值
for zone_lower in BREAKEVEN_ZONES:
    tag = f'z{abs(int(zone_lower*100))}'
    
    # 信号条件:
    # 1. 进入回本区: factor_a ∈ [zone_lower, 0]
    # 2. 套牢补偿高 (factor_b > 0, 且处于深套后的恢复期)
    signal_col = f'signal_{tag}'
    
    in_breakeven = (df_all['factor_a'] >= zone_lower) & (df_all['factor_a'] <= BREAKEVEN_UPPER)
    has_compensation = df_all['factor_b'] > 0  # 有套牢补偿效应的股票
    
    # 组合信号
    df_all[signal_col] = 0
    df_all.loc[in_breakeven & has_compensation, signal_col] = 1
    
    signal_count = df_all[signal_col].sum()
    print(f"    阈值 {zone_lower*100:.0f}%: 共 {signal_count} 个信号日")

# 双重验证：对于[-3%,0%]信号，也要求[-5%,0%]成立
df_all['signal_z3'] = 0
in_z3 = (df_all['factor_a'] >= -0.03) & (df_all['factor_a'] <= 0.0)
has_comp = df_all['factor_b'] > 0
df_all.loc[in_z3 & has_comp, 'signal_z3'] = 1

df_all['signal_z5'] = 0
in_z5 = (df_all['factor_a'] >= -0.05) & (df_all['factor_a'] <= 0.0)
df_all.loc[in_z5 & has_comp, 'signal_z5'] = 1

print(f"    [-3%,0%] 信号数: {df_all['signal_z3'].sum()}")
print(f"    [-5%,0%] 信号数: {df_all['signal_z5'].sum()}")

# =========================================================
# Step 4: 信号分组分析
# =========================================================
print("\n>>> 信号分组分析...")

def calc_forward_returns(df, signal_col, hold_days=HOLD_DAYS):
    """计算信号后的持有期收益"""
    # 先排序
    df = df.sort_values(['ts_code', 'trade_date']).reset_index(drop=True)
    
    # 找信号位置
    signal_idx = df.index[df[signal_col] == 1].values
    if len(signal_idx) == 0:
        return None
    
    # 获取后续收益
    fwd_returns = []
    for idx in signal_idx:
        code = df.loc[idx, 'ts_code']
        date = df.loc[idx, 'trade_date']
        entry_close = df.loc[idx, 'close']
        
        # 找到同一股票在hold_days后的价格
        future = df[(df['ts_code'] == code) & (df['trade_date'] > date)].head(hold_days)
        if len(future) >= hold_days:
            exit_close = future.iloc[hold_days-1]['close']
            ret = (exit_close - entry_close) / entry_close
        elif len(future) > 0:
            exit_close = future.iloc[-1]['close']
            ret = (exit_close - entry_close) / entry_close
        else:
            ret = np.nan
        
        fwd_returns.append({
            'ts_code': code,
            'entry_date': date,
            'entry_close': entry_close,
            'exit_close': exit_close if len(future) > 0 else np.nan,
            'hold_return': ret,
            'factor_a': df.loc[idx, 'factor_a'],
            'factor_b': df.loc[idx, 'factor_b'],
            'drawdown_days': df.loc[idx, 'drawdown_days'],
            'max_drop_depth': df.loc[idx, 'max_drop_depth'],
        })
    
    return pd.DataFrame(fwd_returns)

# 分析两个信号的收益
for signal_col in ['signal_z3', 'signal_z5']:
    tag = signal_col.split('_')[1]
    fwd = calc_forward_returns(df_all, signal_col)
    
    if fwd is not None and len(fwd) > 0:
        print(f"\n--- 信号 {tag} (hold={HOLD_DAYS}天) ---")
        print(f"    信号次数: {len(fwd)}")
        print(f"    平均收益: {fwd['hold_return'].mean()*100:.2f}%")
        print(f"    中位收益: {fwd['hold_return'].median()*100:.2f}%")
        print(f"    胜率: {(fwd['hold_return'] > 0).mean()*100:.1f}%")
        print(f"    标准差: {fwd['hold_return'].std()*100:.2f}%")
        print(f"    Sharpe: {fwd['hold_return'].mean()/fwd['hold_return'].std()*np.sqrt(252/HOLD_DAYS):.3f}" if fwd['hold_return'].std() > 0 else "    Sharpe: N/A")
        print(f"    最大收益: {fwd['hold_return'].max()*100:.2f}%")
        print(f"    最小收益: {fwd['hold_return'].min()*100:.2f}%")
        
        # 保存结果
        fwd.to_csv(OUTPUT_PATH / f'signal_{tag}_details.csv', index=False)
        
        # Factor B 分档分析
        fwd['fb_bucket'] = pd.qcut(fwd['factor_b'].rank(method='first'), q=5, labels=['Q1_Low', 'Q2', 'Q3', 'Q4', 'Q5_High'])
        print(f"\n    Factor B (套牢补偿) 分档收益:")
        for bucket in ['Q1_Low', 'Q2', 'Q3', 'Q4', 'Q5_High']:
            sub = fwd[fwd['fb_bucket'] == bucket]
            n = len(sub)
            mean_ret = sub['hold_return'].mean()
            win_rate = (sub['hold_return'] > 0).mean()
            print(f"      {bucket}: n={n:4d}  avg_ret={mean_ret*100:+.2f}%  win_rate={win_rate*100:.0f}%")

# =========================================================
# Step 5: 全样本回测（等权组合）
# =========================================================
print("\n>>> 全样本等权组合回测...")

def portfolio_backtest(df, signal_col, hold_days=HOLD_DAYS):
    """等权组合回测：每个信号日买入，持有hold_days，等权持仓"""
    df = df.sort_values(['ts_code', 'trade_date']).reset_index(drop=True)
    dates = sorted(df['trade_date'].unique())
    
    daily_returns = []
    positions = {}  # {code: expiry_date}
    
    for current_date in dates:
        daily_df = df[df['trade_date'] == current_date]
        
        # 新增信号
        new_signals = daily_df[daily_df[signal_col] == 1]
        for _, row in new_signals.iterrows():
            positions[row['ts_code']] = {
                'entry': row['close'],
                'entry_date': current_date,
                'expiry': current_date + pd.Timedelta(days=hold_days)
            }
        
        # 移除过期持仓
        positions = {k: v for k, v in positions.items() if v['expiry'] >= current_date}
        
        if len(positions) == 0:
            daily_returns.append({'date': current_date, 'portfolio_return': 0.0, 'n_positions': 0})
            continue
        
        # 计算组合当日收益
        returns = []
        to_remove = []
        for code, pos in positions.items():
            today_data = df[(df['ts_code'] == code) & (df['trade_date'] == current_date)]
            if len(today_data) > 0:
                ret = (today_data.iloc[0]['close'] - pos['entry']) / pos['entry']
                returns.append(ret)
            else:
                to_remove.append(code)
        
        for code in to_remove:
            del positions[code]
            if len(positions) == 0:
                returns = [0.0]
        
        if len(returns) > 0:
            portfolio_ret = np.mean(returns)
        else:
            portfolio_ret = 0.0
        
        daily_returns.append({
            'date': current_date,
            'portfolio_return': portfolio_ret,
            'n_positions': len(positions)
        })
    
    return pd.DataFrame(daily_returns)

for signal_col in ['signal_z3', 'signal_z5']:
    tag = signal_col.split('_')[1]
    print(f"\n    回测 {tag} 等权组合...")
    bt = portfolio_backtest(df_all, signal_col)
    bt.to_csv(OUTPUT_PATH / f'backtest_{tag}.csv', index=False)
    
    # 统计
    total_ret = (1 + bt['portfolio_return']).prod() - 1
    daily_std = bt['portfolio_return'].std()
    daily_mean = bt['portfolio_return'].mean()
    
    print(f"      累计收益: {total_ret*100:.2f}%")
    print(f"      日均收益: {daily_mean*100:.4f}%")
    print(f"      日均波动: {daily_std*100:.4f}%")
    print(f"      年化收益: {daily_mean*252*100:.2f}%")
    print(f"      年化波动: {daily_std*np.sqrt(252)*100:.2f}%")
    print(f"      夏普: {daily_mean/daily_std*np.sqrt(252):.3f}" if daily_std > 0 else "      夏普: N/A")
    print(f"      最大回撤: {-(bt['portfolio_return'].cumsum().cummax() - bt['portfolio_return'].cumsum()).max()*100:.2f}%")
    print(f"      平均持仓数: {bt['n_positions'].mean():.1f}")
    print(f"      最大持仓数: {bt['n_positions'].max()}")

print(f"\n>>> 结果已保存至: {OUTPUT_PATH}")
print(">>> 回测完成!")
