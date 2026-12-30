import pandas as pd
import numpy as np


def _normalize_trade_times(df: pd.DataFrame) -> pd.DataFrame:
    """Resolve the chronological timestamp column safely without silent NaN corruption."""
    if 'time' in df.columns:
        df['time'] = pd.to_datetime(df['time'], errors='coerce')
    elif 'close_time' in df.columns:
        df['time'] = pd.to_datetime(df['close_time'], errors='coerce')
    elif 'date' in df.columns:
        df['time'] = pd.to_datetime(df['date'], errors='coerce')
    else:
        df['time'] = pd.date_range(start='2025-01-01', periods=len(df), freq='h')

    valid_mask = df['time'].notna()
    if valid_mask.any():
        df = df[valid_mask].copy()
    else:
        df = df.copy()
        df['time'] = pd.date_range(start='2025-01-01', periods=len(df), freq='h')
    return df


def audit_account(trades_df: pd.DataFrame, rules_config: dict, initial_balance: float = 100000.0) -> dict:
    """
    Audit a closed-trade history against Prop Firm rules:
      - Daily Drawdown (default 'start_equity' like FTMO/FundedNext, optional 'intraday_peak' strictly chronological).
      - Max Drawdown: 'Estático', 'Trailing Intradía', or 'Trailing EOD', with optional lock-in at initial_balance.
      - Profit Target (%) optional evaluation.
      - Consistency rule (%) and Minimum Trading Days.
      - Breach tracking (first timestamp where a hard rule was violated).
    Note: Closed-trade reports cannot observe intratrade floating MAE without tick/candle data.
    """
    if trades_df is None or trades_df.empty:
        return {
            'passed_all': False,
            'failures': ['No se encontraron operaciones en el historial.'],
            'warnings': [],
            'equity_curve': [],
            'daily_stats': [],
            'metrics': {}
        }

    df = _normalize_trade_times(trades_df.copy())

    warnings = []
    if 'profit' not in df.columns:
        if 'net_profit' in df.columns:
            df['profit'] = pd.to_numeric(df['net_profit'], errors='coerce').fillna(0.0)
        else:
            df['profit'] = 0.0
            warnings.append("No se encontró columna de ganancia ('profit'); se usó 0.0.")
    else:
        raw_profit = pd.to_numeric(df['profit'], errors='coerce')
        n_bad_profit = int(raw_profit.isna().sum())
        if n_bad_profit > 0:
            warnings.append(f"{n_bad_profit} operaciones tenían ganancia no numérica y fueron tratadas como 0.0.")
        df['profit'] = raw_profit.fillna(0.0)

    df = df.sort_values('time').reset_index(drop=True)
    df['date_only'] = df['time'].dt.date

    dd_type = rules_config.get('dd_type', 'Trailing Intradía')
    max_dd_limit_pct = float(rules_config.get('max_dd_limit_pct', 10.0))
    daily_dd_limit_pct = float(rules_config.get('daily_dd_limit_pct', 5.0))
    daily_dd_mode = rules_config.get('daily_dd_mode', 'start_equity')  # 'start_equity' | 'intraday_peak'
    daily_dd_basis = rules_config.get('daily_dd_basis', 'initial_balance')  # 'initial_balance' | 'day_start'
    trailing_lock_at_initial = bool(rules_config.get('trailing_lock_at_initial', True))
    trailing_lock_buffer = float(rules_config.get('trailing_lock_buffer', 0.0))
    profit_target_pct = float(rules_config.get('profit_target_pct', 0.0))
    consistency_limit_pct = float(rules_config.get('consistency_limit_pct', 40.0))
    min_trading_days = int(rules_config.get('min_trading_days', 0))
    min_day_profit_for_valid_day = float(rules_config.get('min_day_profit_for_valid_day', 0.0))

    initial_balance = float(initial_balance)
    max_dd_amount_limit = initial_balance * (max_dd_limit_pct / 100.0)
    profit_target_equity = initial_balance * (1.0 + profit_target_pct / 100.0) if profit_target_pct > 0 else None

    daily_groups = df.groupby('date_only', sort=True)
    daily_stats = []

    first_ts = df['time'].iloc[0]
    start_floor = initial_balance - max_dd_amount_limit
    equity_curve = [{
        'time': first_ts.strftime('%Y-%m-%d %H:%M:%S'),
        'equity': initial_balance,
        'dd_floor': start_floor,
        'profit_target': profit_target_equity,
    }]

    running_balance = initial_balance
    current_hwm = initial_balance
    current_floor = start_floor
    max_daily_dd_pct = 0.0
    max_daily_dd_amount = 0.0
    daily_breach_time = None
    max_dd_breach_time = None
    max_dd_val = 0.0
    max_dd_pct = 0.0
    daily_dd_passed = True
    max_dd_passed = True

    for date, group in daily_groups:
        day_start_equity = running_balance
        day_min_equity = day_start_equity
        day_max_equity = day_start_equity
        day_peak_so_far = day_start_equity
        day_worst_dd_amount = 0.0

        for _, row in group.iterrows():
            running_balance += float(row['profit'])
            ts_str = row['time'].strftime('%Y-%m-%d %H:%M:%S')

            day_min_equity = min(day_min_equity, running_balance)
            day_max_equity = max(day_max_equity, running_balance)
            day_peak_so_far = max(day_peak_so_far, running_balance)

            # Daily DD check
            if daily_dd_mode == 'intraday_peak':
                trade_day_dd = max(0.0, day_peak_so_far - running_balance)
            else:
                # Standard FTMO / FundedNext: measured from day starting balance/equity
                trade_day_dd = max(0.0, day_start_equity - running_balance)

            if trade_day_dd > day_worst_dd_amount:
                day_worst_dd_amount = trade_day_dd

            if daily_dd_limit_pct > 0.0:
                denom_check = initial_balance if daily_dd_basis == 'initial_balance' else max(day_start_equity, 1e-9)
                trade_day_dd_pct = (trade_day_dd / denom_check) * 100.0 if day_start_equity > 0 else 100.0
                if trade_day_dd_pct > daily_dd_limit_pct and daily_breach_time is None:
                    daily_breach_time = ts_str
                    daily_dd_passed = False

            # Max / Trailing DD floor update
            if dd_type == 'Trailing Intradía':
                if running_balance > current_hwm:
                    current_hwm = running_balance
                raw_floor = current_hwm - max_dd_amount_limit
                if trailing_lock_at_initial:
                    lock_cap = initial_balance + trailing_lock_buffer
                    current_floor = max(current_floor, min(raw_floor, lock_cap))
                else:
                    current_floor = max(current_floor, raw_floor)
                distance_from_ref = max(0.0, (current_floor + max_dd_amount_limit) - running_balance)
            elif dd_type == 'Trailing EOD':
                # Floor updates only at end of day; compare against active EOD floor during the day
                distance_from_ref = max(0.0, (current_floor + max_dd_amount_limit) - running_balance)
            else:
                # Estático
                current_floor = start_floor
                distance_from_ref = max(0.0, initial_balance - running_balance)

            if distance_from_ref > max_dd_val:
                max_dd_val = distance_from_ref
            if running_balance < current_floor and max_dd_breach_time is None:
                max_dd_breach_time = ts_str
                max_dd_passed = False

            equity_curve.append({
                'time': ts_str,
                'equity': running_balance,
                'dd_floor': current_floor,
                'profit_target': profit_target_equity,
            })

        # End-of-day Trailing EOD floor adjustment
        if dd_type == 'Trailing EOD':
            if running_balance > current_hwm:
                current_hwm = running_balance
            raw_floor = current_hwm - max_dd_amount_limit
            if trailing_lock_at_initial:
                lock_cap = initial_balance + trailing_lock_buffer
                current_floor = max(current_floor, min(raw_floor, lock_cap))
            else:
                current_floor = max(current_floor, raw_floor)

        denom = initial_balance if daily_dd_basis == 'initial_balance' else max(day_start_equity, 1e-9)
        day_drawdown_pct = (day_worst_dd_amount / denom) * 100.0 if day_start_equity > 0 else 100.0
        if day_drawdown_pct > max_daily_dd_pct:
            max_daily_dd_pct = day_drawdown_pct
        if day_worst_dd_amount > max_daily_dd_amount:
            max_daily_dd_amount = day_worst_dd_amount

        daily_stats.append({
            'date': date,
            'start_equity': day_start_equity,
            'end_equity': running_balance,
            'min_equity': day_min_equity,
            'max_equity': day_max_equity,
            'daily_dd_amount': day_worst_dd_amount,
            'daily_dd_pct': day_drawdown_pct,
            'day_profit': float(group['profit'].sum()),
            'eod_floor': current_floor,
        })

    max_dd_pct = (max_dd_val / initial_balance) * 100.0 if initial_balance > 0 else 0.0
    if daily_dd_limit_pct > 0.0:
        daily_dd_passed = daily_dd_passed and (max_daily_dd_pct <= daily_dd_limit_pct)
    else:
        daily_dd_passed = True

    if max_dd_limit_pct > 0.0:
        max_dd_passed = max_dd_passed and (max_dd_breach_time is None)
    else:
        max_dd_passed = True

    total_net_profit = running_balance - initial_balance
    profit_pct = (total_net_profit / initial_balance) * 100.0 if initial_balance > 0 else 0.0

    # Profit Target evaluation
    if profit_target_pct <= 0.0:
        profit_target_passed = True
    else:
        profit_target_passed = profit_pct >= profit_target_pct

    # Consistency rule evaluation
    positive_days = [d['day_profit'] for d in daily_stats if d['day_profit'] > 0]
    max_day_profit = max(positive_days) if positive_days else 0.0
    consistency_pct = (max_day_profit / total_net_profit * 100.0) if total_net_profit > 0 else 0.0
    if consistency_limit_pct <= 0.0:
        consistency_passed = True
        consistency_status = 'disabled'
    elif total_net_profit <= 0:
        consistency_passed = False
        consistency_status = 'no_profit'
    else:
        consistency_passed = consistency_pct <= consistency_limit_pct
        consistency_status = 'passed' if consistency_passed else 'failed'

    # Minimum trading days (supports optional minimum winning day profit)
    if min_day_profit_for_valid_day > 0.0:
        trading_days_count = sum(1 for d in daily_stats if d['day_profit'] >= min_day_profit_for_valid_day)
    else:
        trading_days_count = len(daily_stats)
    total_active_days = len(daily_stats)

    if min_trading_days <= 0:
        min_days_passed = True
    else:
        min_days_passed = trading_days_count >= min_trading_days

    failures = []
    if not daily_dd_passed:
        breach_note = f" (Brecha: {daily_breach_time})" if daily_breach_time else ""
        failures.append(f"Exceso de Drawdown Diario: {max_daily_dd_pct:.2f}% (Límite: {daily_dd_limit_pct}%){breach_note}")
    if not max_dd_passed:
        breach_note = f" (Brecha: {max_dd_breach_time})" if max_dd_breach_time else ""
        failures.append(f"Exceso de Drawdown Máximo ({dd_type}): {max_dd_pct:.2f}% (Límite: {max_dd_limit_pct}%){breach_note}")
    if profit_target_pct > 0.0 and not profit_target_passed:
        failures.append(f"Objetivo de Ganancia no alcanzado: {profit_pct:.2f}% (Meta: {profit_target_pct:.2f}%)")
    if consistency_limit_pct > 0.0 and not consistency_passed:
        if consistency_status == 'no_profit':
            failures.append(f"Regla de Consistencia no evaluable: sin ganancia neta (${total_net_profit:,.2f})")
        else:
            failures.append(f"Incumplimiento Regla de Consistencia: Mejor día representa {consistency_pct:.1f}% de ganancia (Límite: {consistency_limit_pct}%)")
    if not min_days_passed:
        failures.append(f"Días operados insuficientes: {trading_days_count} días (Mínimo: {min_trading_days})")

    passed_all = len(failures) == 0

    return {
        'passed_all': passed_all,
        'failures': failures,
        'warnings': warnings,
        'metrics': {
            'initial_balance': initial_balance,
            'final_equity': running_balance,
            'total_net_profit': total_net_profit,
            'profit_pct': profit_pct,
            'profit_target_pct': profit_target_pct,
            'profit_target_equity': profit_target_equity,
            'profit_target_passed': profit_target_passed,
            'max_daily_dd_pct': max_daily_dd_pct,
            'max_daily_dd_amount': max_daily_dd_amount,
            'max_dd_pct': max_dd_pct,
            'max_dd_amount': max_dd_val,
            'final_dd_floor': current_floor,
            'trailing_locked': bool(dd_type != 'Estático' and trailing_lock_at_initial and current_floor >= (initial_balance + trailing_lock_buffer - 1e-6)),
            'daily_breach_time': daily_breach_time,
            'max_dd_breach_time': max_dd_breach_time,
            'consistency_pct': consistency_pct,
            'consistency_status': consistency_status,
            'trading_days_count': trading_days_count,
            'total_active_days': total_active_days,
            'daily_dd_passed': daily_dd_passed,
            'max_dd_passed': max_dd_passed,
            'consistency_passed': consistency_passed,
            'min_days_passed': min_days_passed,
            'dd_type': dd_type,
        },
        'equity_curve': equity_curve,
        'daily_stats': daily_stats,
    }
