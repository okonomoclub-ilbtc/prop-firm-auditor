import pandas as pd
import numpy as np


def estimate_notional_usd(
    symbol: str,
    volume: float,
    open_price: float = 0.0,
    default_lot_value: float = 100000.0,
    market_mode: str = 'Forex / CFD',
) -> float:
    """
    Estimate approximate USD notional value for a trade based on symbol, volume,
    and explicit market mode ('Forex / CFD' vs 'Futuros (CME)').
    """
    vol = max(0.0, float(volume or 0.0))
    if vol == 0.0:
        return 0.0

    sym = str(symbol or '').upper().replace('/', '').replace('.', '').replace('_', '').replace('-', '').strip()
    price = float(open_price or 0.0)
    if not np.isfinite(price) or price < 0.0:
        price = 0.0

    is_futures = 'futur' in str(market_mode or '').lower() or 'cme' in str(market_mode or '').lower()

    if is_futures:
        # Micro Futures first (more specific prefixes)
        if sym.startswith('MNQ'):
            return vol * 2.0 * (price if price > 1000 else 20000.0)
        if sym.startswith('MES'):
            return vol * 5.0 * (price if price > 500 else 5800.0)
        if sym.startswith('MYM'):
            return vol * 0.5 * (price if price > 1000 else 42000.0)
        if sym.startswith('MGC'):
            return vol * 10.0 * (price if price > 100 else 2600.0)
        if sym.startswith('MCL'):
            return vol * 100.0 * (price if price > 5 else 75.0)
        if sym.startswith('MBT'):
            return vol * 0.1 * (price if price > 1000 else 90000.0)
        # E-mini / Full CME Futures
        if sym.startswith('NQ') or any(k in sym for k in ('NAS100', 'USTEC', 'NDX', 'US100')):
            return vol * 20.0 * (price if price > 1000 else 20000.0)
        if sym.startswith('ES') or any(k in sym for k in ('SPX500', 'US500')):
            return vol * 50.0 * (price if price > 500 else 5800.0)
        if sym.startswith('YM') or any(k in sym for k in ('US30', 'DJ30', 'WS30')):
            return vol * 5.0 * (price if price > 1000 else 42000.0)
        if sym.startswith('GC') or 'XAU' in sym or 'GOLD' in sym:
            return vol * 100.0 * (price if price > 100 else 2600.0)
        if sym.startswith('SI') or 'XAG' in sym or 'SILVER' in sym:
            return vol * 5000.0 * (price if price > 5 else 30.0)
        if sym.startswith('CL') or any(k in sym for k in ('WTI', 'USOIL', 'BRENT')):
            return vol * 1000.0 * (price if price > 5 else 75.0)
        if sym.startswith('6E') or sym.startswith('EUR'):
            return vol * 125000.0 * (price if 0.5 < price < 2.0 else 1.08)
        if sym.startswith('6B') or sym.startswith('GBP'):
            return vol * 62500.0 * (price if 0.5 < price < 2.5 else 1.27)
        if sym.startswith('6J') or sym.startswith('JPY'):
            return vol * 83000.0
        # Conservative CME futures fallback ($50k/contract)
        return vol * 50000.0

    # --- Forex / CFD mode ---
    if 'XAU' in sym or 'GOLD' in sym:
        return vol * 100.0 * (price if price > 100 else 2600.0)
    if 'XAG' in sym or 'SILVER' in sym:
        return vol * 5000.0 * (price if price > 5 else 30.0)

    # Check micro/mini tickers even if user left Forex/CFD selected accidentally
    if sym.startswith('MNQ'):
        return vol * 2.0 * (price if price > 1000 else 20000.0)
    if sym.startswith('MES'):
        return vol * 5.0 * (price if price > 500 else 5800.0)
    if sym.startswith('MYM'):
        return vol * 0.5 * (price if price > 1000 else 42000.0)

    # Equity Index CFDs (1x index price per lot)
    if any(k in sym for k in ('US30', 'DJ30', 'WS30', 'NAS100', 'USTEC', 'NDX', 'US100', 'SPX500', 'US500', 'GER40', 'DE40', 'DAX', 'UK100')):
        return vol * (price if price > 500 else 20000.0)

    # Crypto CFDs (1 lot = 1 coin)
    if 'BTC' in sym:
        return vol * (price if price > 1000 else 90000.0)
    if 'ETH' in sym:
        return vol * (price if price > 50 else 3000.0)
    if any(k in sym for k in ('SOL', 'XRP', 'BNB', 'LTC', 'ADA')):
        return vol * (price if price > 0 else 100.0)

    # Energy CFDs
    if any(k in sym for k in ('WTI', 'USOIL', 'UKOIL', 'BRENT', 'XTI', 'XBR')):
        return vol * 1000.0 * (price if price > 5 else 75.0)

    # Standard Forex fallback ($100,000 per standard lot)
    return vol * default_lot_value


def _simulate_path(
    daily_blocks: list,
    n_days: int,
    initial_capital: float,
    max_dd_limit_pct: float,
    daily_dd_limit_pct: float,
    profit_target_pct: float,
    dd_type: str,
    trailing_lock_at_initial: bool,
    trailing_lock_buffer: float,
    daily_dd_basis: str,
) -> tuple[bool, bool, int | None, int | None, np.ndarray]:
    """
    Simulate one path of `n_days` trading days checking:
      - First ruin event (Daily DD or Max/Trailing DD breach)
      - First pass event (Profit Target reached strictly BEFORE any ruin)
      - Daily closing equity curve (absorbed at ruin/pass equity so P10/P50/P90 fan stays clean)
    Guarantees:
      - ruin_21 => ruin_63
      - pass_21 => pass_63
      - mutually exclusive pass vs ruin per trajectory
    """
    max_dd_amount = initial_capital * (max_dd_limit_pct / 100.0)
    target_equity = initial_capital * (1.0 + profit_target_pct / 100.0) if profit_target_pct > 0.0 else None

    equity = initial_capital
    hwm = initial_capital
    floor = initial_capital - max_dd_amount
    ruin_day = None
    pass_day = None
    path_curve = np.empty(n_days, dtype=float)

    for day_idx in range(n_days):
        if ruin_day is not None or pass_day is not None:
            path_curve[day_idx] = equity
            continue

        day_trades = daily_blocks[day_idx]
        day_start_eq = equity
        daily_denom = initial_capital if daily_dd_basis == 'initial_balance' else max(day_start_eq, 1e-9)

        for pnl in day_trades:
            equity += pnl

            # Check Daily Drawdown
            if daily_dd_limit_pct > 0.0:
                day_dd_pct = (max(0.0, day_start_eq - equity) / daily_denom) * 100.0 if day_start_eq > 0 else 100.0
                if day_dd_pct > daily_dd_limit_pct:
                    ruin_day = day_idx + 1
                    break

            # Update Intraday Trailing floor
            if dd_type == 'Trailing Intradía':
                if equity > hwm:
                    hwm = equity
                raw_floor = hwm - max_dd_amount
                if trailing_lock_at_initial:
                    floor = max(floor, min(raw_floor, initial_capital + trailing_lock_buffer))
                else:
                    floor = max(floor, raw_floor)

            # Check Max / Trailing DD floor breach
            if max_dd_limit_pct > 0.0 and equity < floor:
                ruin_day = day_idx + 1
                break

            # Check Profit Target (strictly after surviving DD checks on this trade)
            if target_equity is not None and equity >= target_equity:
                pass_day = day_idx + 1
                break

        # Update EOD Trailing floor at close of day if still active
        if ruin_day is None and pass_day is None and dd_type == 'Trailing EOD':
            if equity > hwm:
                hwm = equity
            raw_floor = hwm - max_dd_amount
            if trailing_lock_at_initial:
                floor = max(floor, min(raw_floor, initial_capital + trailing_lock_buffer))
            else:
                floor = max(floor, raw_floor)

        path_curve[day_idx] = equity

    ruined_21 = (ruin_day is not None and ruin_day <= 21)
    ruined_full = (ruin_day is not None)
    return ruined_21, ruined_full, ruin_day, pass_day, path_curve


def detect_toxicity(
    trades_df: pd.DataFrame,
    a_book_cost_bps: float = 2.0,
    initial_capital: float = 100000.0,
    max_dd_limit_pct: float = 10.0,
    dd_type: str = 'Trailing Intradía',
    daily_dd_limit_pct: float = 5.0,
    trailing_lock_at_initial: bool = True,
    trailing_lock_buffer: float = 0.0,
    daily_dd_basis: str = 'initial_balance',
    profit_target_pct: float = 0.0,
    market_mode: str = 'Forex / CFD',
    n_simulations: int = 1000,
) -> dict:
    """
    Forensic toxicity, Phantom Alpha, and Synchronized Monte Carlo engine.
    Returns ruin probabilities, pass probabilities, median days to target,
    and daily equity percentile fan (P10 / P50 / P90).
    """
    if trades_df is None or trades_df.empty:
        return {
            'toxicity_score': 0.0,
            'status': '🟢 APTO A-BOOK',
            'warnings': [],
            'mc_fan': [],
            'metrics': {}
        }

    df = trades_df.copy()
    warnings = []

    # Strict chronological ordering
    time_col = next((c for c in ['close_time', 'time', 'date', 'open_time'] if c in df.columns), None)
    if time_col is not None:
        df[time_col] = pd.to_datetime(df[time_col], errors='coerce')
        df = df.dropna(subset=[time_col]).sort_values(time_col).reset_index(drop=True)
    else:
        df = df.reset_index(drop=True)
        warnings.append("No se encontraron timestamps reales; el orden cronológico puede no ser exacto.")

    if df.empty:
        return {
            'toxicity_score': 0.0,
            'status': '🟡 DATOS INSUFICIENTES',
            'warnings': ['Todas las operaciones carecían de fecha/hora válida.'],
            'mc_fan': [],
            'metrics': {}
        }

    # 1. Ultra-short duration (< 15s) — never trust synthetic default 300s from parser
    has_duration_data = False
    pct_short_trades = 0.0

    duration_flag_col = 'duration_is_real' in df.columns
    if duration_flag_col and df['duration_is_real'].any() and 'duration_seconds' in df.columns:
        real_dur = pd.to_numeric(df.loc[df['duration_is_real'], 'duration_seconds'], errors='coerce').dropna()
        if len(real_dur) > 0:
            has_duration_data = True
            pct_short_trades = (int((real_dur < 15).sum()) / len(real_dur)) * 100.0
    elif not duration_flag_col and 'open_time' in df.columns and 'close_time' in df.columns:
        ot = pd.to_datetime(df['open_time'], errors='coerce')
        ct = pd.to_datetime(df['close_time'], errors='coerce')
        dur = (ct - ot).dt.total_seconds().dropna()
        if len(dur) > 0:
            has_duration_data = True
            pct_short_trades = (int((dur < 15).sum()) / len(dur)) * 100.0
    elif not duration_flag_col and 'duration_seconds' in df.columns:
        dur = pd.to_numeric(df['duration_seconds'], errors='coerce').dropna()
        if len(dur) > 0:
            has_duration_data = True
            pct_short_trades = (int((dur < 15).sum()) / len(dur)) * 100.0
    elif 'is_short' in df.columns:
        has_duration_data = True
        pct_short_trades = (int((df['is_short'] == True).sum()) / len(df)) * 100.0

    if not has_duration_data:
        warnings.append("El archivo no incluye duración real ni hora de apertura/cierre: no se evaluó arbitraje de latencia (< 15s).")

    # Volume & Profit sanitization
    if 'volume' in df.columns:
        vol_series = pd.to_numeric(df['volume'], errors='coerce')
        has_volume_data = bool(vol_series.notna().any())
        df['volume'] = vol_series.fillna(0.0)
    elif 'lots' in df.columns:
        vol_series = pd.to_numeric(df['lots'], errors='coerce')
        has_volume_data = bool(vol_series.notna().any())
        df['volume'] = vol_series.fillna(0.0)
    else:
        has_volume_data = False
        df['volume'] = 0.0
        warnings.append("No se encontró columna de volumen/lotes; LSDI y Martingala no se pueden estimar con precisión.")

    if 'profit' in df.columns:
        df['profit'] = pd.to_numeric(df['profit'], errors='coerce').fillna(0.0)
    elif 'net_profit' in df.columns:
        df['profit'] = pd.to_numeric(df['net_profit'], errors='coerce').fillna(0.0)
    else:
        df['profit'] = 0.0

    has_symbol_data = 'symbol' in df.columns and bool(df['symbol'].astype(str).str.strip().replace('', np.nan).dropna().any())
    if not has_symbol_data:
        warnings.append(f"El archivo no incluye columna 'symbol'; LSDI usa valor por defecto del modo {market_mode}.")

    # 2. Martingale / Grid escalation after losses (per symbol when available)
    escalation_count = 0
    mild_escalation_count = 0
    total_sequences = 0
    if has_volume_data:
        if has_symbol_data:
            groups = [g.reset_index(drop=True) for _, g in df.groupby(df['symbol'].astype(str).str.upper().str.strip(), sort=False)]
        else:
            groups = [df]

        for grp in groups:
            for i in range(1, len(grp)):
                prev_profit = float(grp.loc[i - 1, 'profit'])
                prev_vol = float(grp.loc[i - 1, 'volume'])
                curr_vol = float(grp.loc[i, 'volume'])
                if prev_profit < 0 and prev_vol > 0:
                    total_sequences += 1
                    if curr_vol > prev_vol * 1.4:
                        escalation_count += 1
                    elif curr_vol > prev_vol * 1.15:
                        mild_escalation_count += 1

    martingale_score = (escalation_count / total_sequences) * 100.0 if total_sequences > 0 else 0.0

    # 3. Market- & Symbol-aware LSDI
    symbols_col = df['symbol'] if has_symbol_data else (['NQ'] * len(df) if 'futur' in str(market_mode).lower() else ['EURUSD'] * len(df))
    prices_col = pd.to_numeric(df['open_price'], errors='coerce').fillna(0.0) if 'open_price' in df.columns else [0.0] * len(df)
    trade_notionals = np.array([
        estimate_notional_usd(sym, vol, px, market_mode=market_mode)
        for sym, vol, px in zip(symbols_col, df['volume'].values, prices_col)
    ], dtype=float)
    trade_slippage_costs = trade_notionals * (float(a_book_cost_bps) / 10000.0)

    estimated_slippage_cost = float(trade_slippage_costs.sum())
    total_notional_traded = float(trade_notionals.sum())
    total_gross_profit = float(df.loc[df['profit'] > 0, 'profit'].sum())

    if total_gross_profit > 0:
        lsdi_raw_pct = (estimated_slippage_cost / total_gross_profit) * 100.0
    elif estimated_slippage_cost > 0:
        lsdi_raw_pct = 100.0
    else:
        lsdi_raw_pct = 0.0
    lsdi_pct = min(100.0, lsdi_raw_pct)

    phantom_alpha_score = min(100.0, pct_short_trades * 2.5) if has_duration_data else 0.0
    toxicity_score = float(np.clip(
        (phantom_alpha_score * 0.40) + (martingale_score * 0.30) + (lsdi_pct * 0.30),
        0.0,
        100.0,
    ))

    if toxicity_score < 30.0:
        status = '🟢 APTO A-BOOK'
    elif toxicity_score < 70.0:
        status = '🟡 REDUCIR LOTAJE 50%'
    else:
        status = '🔴 RECHAZADO POR TOXICIDAD'

    # 4. Synchronized Day-Block Bootstrap Monte Carlo (21 trading days ≈ 30d, 63 ≈ 90d)
    net_returns = df['profit'].values - trade_slippage_costs
    if time_col is not None:
        df['_mc_net_pnl'] = net_returns
        df['_mc_date'] = df[time_col].dt.date
        day_blocks_pool = [grp['_mc_net_pnl'].values for _, grp in df.groupby('_mc_date', sort=True)]
    else:
        day_blocks_pool = [np.array([r]) for r in net_returns]

    n_blocks = len(day_blocks_pool)
    rng = np.random.default_rng(42)
    n_sims = max(100, int(n_simulations))
    horizon_days = 63

    ruin_21_count = 0
    ruin_63_count = 0
    pass_21_count = 0
    pass_63_count = 0
    pass_days_list = []
    mc_fan = []

    if len(net_returns) < 30:
        warnings.append(f"Muestra pequeña ({len(net_returns)} trades / {n_blocks} días): interpreta las probabilidades Monte Carlo como orientativas.")

    if len(net_returns) >= 5 and n_blocks >= 1:
        all_paths = np.empty((n_sims, horizon_days), dtype=float)
        for s in range(n_sims):
            sampled_indices = rng.integers(0, n_blocks, size=horizon_days)
            sampled_blocks = [day_blocks_pool[idx] for idx in sampled_indices]
            r21, r63, _, p_day, curve = _simulate_path(
                daily_blocks=sampled_blocks,
                n_days=horizon_days,
                initial_capital=float(initial_capital),
                max_dd_limit_pct=float(max_dd_limit_pct),
                daily_dd_limit_pct=float(daily_dd_limit_pct),
                profit_target_pct=float(profit_target_pct),
                dd_type=dd_type,
                trailing_lock_at_initial=bool(trailing_lock_at_initial),
                trailing_lock_buffer=float(trailing_lock_buffer),
                daily_dd_basis=daily_dd_basis,
            )
            all_paths[s] = curve
            if r21:
                ruin_21_count += 1
            if r63:
                ruin_63_count += 1
            if p_day is not None:
                pass_63_count += 1
                pass_days_list.append(p_day)
                if p_day <= 21:
                    pass_21_count += 1

        p10 = np.percentile(all_paths, 10, axis=0)
        p50 = np.percentile(all_paths, 50, axis=0)
        p90 = np.percentile(all_paths, 90, axis=0)
        init_cap = float(initial_capital)
        dd_ref = init_cap * (1.0 - float(max_dd_limit_pct) / 100.0)
        tgt_ref = init_cap * (1.0 + float(profit_target_pct) / 100.0) if float(profit_target_pct) > 0.0 else None

        mc_fan.append({
            'day': 0,
            'p10': init_cap,
            'p50': init_cap,
            'p90': init_cap,
            'dd_floor_ref': dd_ref,
            'target_ref': tgt_ref,
        })
        for d in range(horizon_days):
            mc_fan.append({
                'day': d + 1,
                'p10': float(p10[d]),
                'p50': float(p50[d]),
                'p90': float(p90[d]),
                'dd_floor_ref': dd_ref,
                'target_ref': tgt_ref,
            })

    prob_ruin_30 = (ruin_21_count / n_sims) * 100.0
    prob_ruin_90 = (ruin_63_count / n_sims) * 100.0
    has_target = float(profit_target_pct) > 0.0
    pass_prob_30 = (pass_21_count / n_sims) * 100.0 if has_target else None
    pass_prob_90 = (pass_63_count / n_sims) * 100.0 if has_target else None
    median_days_to_pass = float(np.median(pass_days_list)) if pass_days_list else None

    return {
        'toxicity_score': toxicity_score,
        'status': status,
        'warnings': warnings,
        'mc_fan': mc_fan,
        'metrics': {
            'pct_short_trades': pct_short_trades,
            'has_duration_data': has_duration_data,
            'has_symbol_data': has_symbol_data,
            'has_volume_data': has_volume_data,
            'martingale_score': martingale_score,
            'mild_escalation_count': mild_escalation_count,
            'lsdi_pct': lsdi_pct,
            'lsdi_raw_pct': lsdi_raw_pct,
            'phantom_alpha_score': phantom_alpha_score,
            'prob_ruin_30': prob_ruin_30,
            'prob_ruin_90': prob_ruin_90,
            'pass_prob_30': pass_prob_30,
            'pass_prob_90': pass_prob_90,
            'median_days_to_pass': median_days_to_pass,
            'estimated_slippage_cost': estimated_slippage_cost,
            'total_notional_traded': total_notional_traded,
            'market_mode': market_mode,
            'mc_initial_capital': float(initial_capital),
            'mc_max_dd_limit_pct': float(max_dd_limit_pct),
            'mc_daily_dd_limit_pct': float(daily_dd_limit_pct),
            'mc_dd_type': dd_type,
            'mc_trading_days_pool': n_blocks,
            'mc_simulations': n_sims,
        }
    }
