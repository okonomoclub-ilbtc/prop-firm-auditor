import pandas as pd
import numpy as np

def audit_account(trades_df: pd.DataFrame, rules_config: dict, initial_balance: float = 100000.0) -> dict:
    if trades_df is None or trades_df.empty:
        return {
            'passed_all': False,
            'failures': ['No trades found in dataset.'],
            'equity_curve': [],
            'metrics': {}
        }
    
    df = trades_df.copy()
    if 'time' not in df.columns and 'date' in df.columns:
        df['time'] = pd.to_datetime(df['date'])
    elif 'time' in df.columns:
        df['time'] = pd.to_datetime(df['time'])
    else:
        df['time'] = pd.date_range(start='2025-01-01', periods=len(df), freq='H')
        
    if 'profit' not in df.columns:
        df['profit'] = df['net_profit'] if 'net_profit' in df.columns else 0.0
            
    df = df.sort_values('time').reset_index(drop=True)
    df['cumulative_profit'] = df['profit'].cumsum()
    df['equity'] = initial_balance + df['cumulative_profit']
    df['date_only'] = df['time'].dt.date
    
    daily_groups = df.groupby('date_only')
    daily_stats = []
    equity_curve = [{'time': df['time'].iloc[0].strftime('%Y-%m-%d %H:%M:%S'), 'equity': initial_balance}]
    
    running_balance = initial_balance
    max_equity_hwm = initial_balance
    max_daily_dd_val = 0.0
    
    dd_type = rules_config.get('dd_type', 'Trailing Intradía')
    max_dd_limit_pct = rules_config.get('max_dd_limit_pct', 10.0)
    daily_dd_limit_pct = rules_config.get('daily_dd_limit_pct', 5.0)
    consistency_limit_pct = rules_config.get('consistency_limit_pct', 40.0)
    min_trading_days = rules_config.get('min_trading_days', 5)
    
    for date, group in daily_groups:
        day_start_equity = running_balance
        day_min_equity = day_start_equity
        day_max_equity = day_start_equity
        
        for idx, row in group.iterrows():
            running_balance += row['profit']
            if running_balance > max_equity_hwm:
                max_equity_hwm = running_balance
            if running_balance < day_min_equity:
                day_min_equity = running_balance
            if running_balance > day_max_equity:
                day_max_equity = running_balance
            equity_curve.append({
                'time': row['time'].strftime('%Y-%m-%d %H:%M:%S'),
                'equity': running_balance
            })
            
        day_drawdown = day_max_equity - day_min_equity
        day_drawdown_pct = (day_drawdown / day_start_equity) * 100.0 if day_start_equity > 0 else 0.0
        if day_drawdown_pct > max_daily_dd_val:
            max_daily_dd_val = day_drawdown_pct
            
        daily_stats.append({
            'date': date,
            'start_equity': day_start_equity,
            'min_equity': day_min_equity,
            'max_equity': day_max_equity,
            'daily_dd_pct': day_drawdown_pct,
            'day_profit': group['profit'].sum()
        })
        
    equities = np.array([initial_balance] + [e['equity'] for e in equity_curve])
    if dd_type == 'Trailing Intradía':
        peaks = np.maximum.accumulate(equities)
        drawdowns = peaks - equities
        max_dd_val = np.max(drawdowns)
        max_dd_pct = (max_dd_val / initial_balance) * 100.0 if initial_balance > 0 else 0.0
    else:
        min_eq = np.min(equities)
        max_dd_val = initial_balance - min_eq if min_eq < initial_balance else 0.0
        max_dd_pct = (max_dd_val / initial_balance) * 100.0 if initial_balance > 0 else 0.0
        
    total_net_profit = running_balance - initial_balance
    positive_days = [d['day_profit'] for d in daily_stats if d['day_profit'] > 0]
    max_day_profit = max(positive_days) if positive_days else 0.0
    consistency_pct = (max_day_profit / total_net_profit * 100.0) if total_net_profit > 0 else 0.0
    trading_days_count = len(daily_stats)
    
    daily_dd_passed = max_daily_dd_val <= daily_dd_limit_pct
    max_dd_passed = max_dd_pct <= max_dd_limit_pct
    
    if consistency_limit_pct <= 0.0:
        consistency_passed = True
    else:
        consistency_passed = consistency_pct <= consistency_limit_pct or total_net_profit <= 0
        
    if min_trading_days <= 0:
        min_days_passed = True
    else:
        min_days_passed = trading_days_count >= min_trading_days
        
    failures = []
    if not daily_dd_passed:
        failures.append(f"Exceso de Drawdown Diario: {max_daily_dd_val:.2f}% (Límite: {daily_dd_limit_pct}%)")
    if not max_dd_passed:
        failures.append(f"Exceso de Drawdown Máximo ({dd_type}): {max_dd_pct:.2f}% (Límite: {max_dd_limit_pct}%)")
    if not consistency_passed:
        failures.append(f"Incumplimiento Regla de Consistencia: Mejor día representa {consistency_pct:.1f}% de ganancia (Límite: {consistency_limit_pct}%)")
    if not min_days_passed:
        failures.append(f"Días operados insuficientes: {trading_days_count} días (Mínimo: {min_trading_days})")
        
    passed_all = len(failures) == 0
    
    return {
        'passed_all': passed_all,
        'failures': failures,
        'metrics': {
            'initial_balance': initial_balance,
            'final_equity': running_balance,
            'total_net_profit': total_net_profit,
            'max_daily_dd_pct': max_daily_dd_val,
            'max_dd_pct': max_dd_pct,
            'max_dd_amount': max_dd_val,
            'consistency_pct': consistency_pct,
            'trading_days_count': trading_days_count,
            'daily_dd_passed': daily_dd_passed,
            'max_dd_passed': max_dd_passed,
            'consistency_passed': consistency_passed,
            'min_days_passed': min_days_passed
        },
        'equity_curve': equity_curve,
        'daily_stats': daily_stats
    }


