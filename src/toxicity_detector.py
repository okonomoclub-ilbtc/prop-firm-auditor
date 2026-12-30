import pandas as pd
import numpy as np

def detect_toxicity(trades_df: pd.DataFrame, a_book_cost_bps: float = 2.0, initial_capital: float = 100000.0, max_dd_limit_pct: float = 10.0) -> dict:
    """
    Forensic toxicity and Phantom Alpha detector (Zero Synthetic Bias).
    Evaluates:
    1. Ultra-short duration trades (< 15 seconds) when open/close timestamps exist.
    2. Martingale / Grid scaling after losses in strict chronological order.
    3. LSDI (Live Slippage Decay Index) estimating live A-Book slippage erosion.
    4. Bootstrap Monte Carlo simulation (1,000 iterations) for 30 and 90 days Probability of Ruin.
    """
    if trades_df is None or trades_df.empty:
        return {
            'toxicity_score': 0.0,
            'status': '🟢 APTO A-BOOK',
            'metrics': {}
        }

    df = trades_df.copy()

    # Ordenamiento cronologico estricto antes de evaluar secuencias
    time_col = next((c for c in ['close_time', 'time', 'date', 'open_time'] if c in df.columns), None)
    if time_col is not None:
        df[time_col] = pd.to_datetime(df[time_col], errors='coerce')
        df = df.dropna(subset=[time_col]).sort_values(time_col).reset_index(drop=True)
    else:
        df = df.reset_index(drop=True)

    # 1. Duracion ultra-corta (< 15s) SOLO cuando existen datos reales de duracion (cero muestreo aleatorio)
    if 'duration_seconds' in df.columns:
        short_trades = df[pd.to_numeric(df['duration_seconds'], errors='coerce') < 15]
        pct_short_trades = (len(short_trades) / len(df)) * 100.0 if len(df) > 0 else 0.0
    elif 'open_time' in df.columns and 'close_time' in df.columns:
        df['open_time'] = pd.to_datetime(df['open_time'], errors='coerce')
        df['close_time'] = pd.to_datetime(df['close_time'], errors='coerce')
        dur = (df['close_time'] - df['open_time']).dt.total_seconds()
        short_trades = df[dur < 15]
        pct_short_trades = (len(short_trades) / len(df)) * 100.0 if len(df) > 0 else 0.0
    elif 'is_short' in df.columns:
        short_trades = df[df['is_short'] == True]
        pct_short_trades = (len(short_trades) / len(df)) * 100.0 if len(df) > 0 else 0.0
    else:
        pct_short_trades = 0.0

    # 2. Deteccion de Martingala / Grid (incremento de lotaje > 40% tras perdida en orden cronologico)
    if 'volume' not in df.columns:
        df['volume'] = pd.to_numeric(df['lots'], errors='coerce').fillna(1.0) if 'lots' in df.columns else 1.0
    else:
        df['volume'] = pd.to_numeric(df['volume'], errors='coerce').fillna(1.0)

    if 'profit' not in df.columns:
        df['profit'] = pd.to_numeric(df.get('net_profit', 0.0), errors='coerce').fillna(0.0)
    else:
        df['profit'] = pd.to_numeric(df['profit'], errors='coerce').fillna(0.0)

    escalation_count = 0
    total_sequences = 0
    for i in range(1, len(df)):
        prev_profit = df.loc[i - 1, 'profit']
        prev_vol = df.loc[i - 1, 'volume']
        curr_vol = df.loc[i, 'volume']
        if prev_profit < 0 and prev_vol > 0:
            total_sequences += 1
            if curr_vol > (prev_vol * 1.4):
                escalation_count += 1

    martingale_score = (escalation_count / total_sequences) * 100.0 if total_sequences > 0 else 0.0

    # 3. LSDI (Live Slippage Decay Index)
    total_volume_traded = float(df['volume'].sum())
    total_gross_profit = float(df[df['profit'] > 0]['profit'].sum())
    estimated_slippage_cost = total_volume_traded * 100000.0 * (a_book_cost_bps / 10000.0)

    if total_gross_profit > 0:
        lsdi_pct = min(100.0, (estimated_slippage_cost / total_gross_profit) * 100.0)
    else:
        lsdi_pct = 50.0 if estimated_slippage_cost > 0 else 0.0

    phantom_alpha_score = min(100.0, pct_short_trades * 2.5)
    toxicity_score = float(np.clip(
        (pct_short_trades * 0.4) + (martingale_score * 0.3) + (lsdi_pct * 0.3),
        0.0,
        100.0
    ))

    if toxicity_score < 30.0:
        status = '🟢 APTO A-BOOK'
    elif toxicity_score < 70.0:
        status = '🟡 REDUCIR LOTAJE 50%'
    else:
        status = '🔴 RECHAZADO POR TOXICIDAD'

    # 4. Simulacion Monte Carlo Bootstrap empirico (respetando asimetria real y frecuencia diaria real)
    returns = df['profit'].values
    if time_col is not None and len(df) > 1:
        span_days = max(1.0, (df[time_col].max() - df[time_col].min()).total_seconds() / 86400.0)
        trades_per_day = max(1, int(round(len(df) / span_days)))
    else:
        trades_per_day = 1

    rng = np.random.default_rng(42)
    n_simulations = 1000
    ruin_threshold = initial_capital * (1.0 - (max_dd_limit_pct / 100.0))

    ruin_30_count = 0
    ruin_90_count = 0

    if len(returns) >= 5:
        for _ in range(n_simulations):
            sim_30 = rng.choice(returns, size=30 * trades_per_day, replace=True)
            if np.min(initial_capital + np.cumsum(sim_30)) <= ruin_threshold:
                ruin_30_count += 1

            sim_90 = rng.choice(returns, size=90 * trades_per_day, replace=True)
            if np.min(initial_capital + np.cumsum(sim_90)) <= ruin_threshold:
                ruin_90_count += 1

    prob_ruin_30 = (ruin_30_count / n_simulations) * 100.0
    prob_ruin_90 = (ruin_90_count / n_simulations) * 100.0

    return {
        'toxicity_score': toxicity_score,
        'status': status,
        'metrics': {
            'pct_short_trades': pct_short_trades,
            'martingale_score': martingale_score,
            'lsdi_pct': lsdi_pct,
            'phantom_alpha_score': phantom_alpha_score,
            'prob_ruin_30': prob_ruin_30,
            'prob_ruin_90': prob_ruin_90,
            'estimated_slippage_cost': estimated_slippage_cost
        }
    }
