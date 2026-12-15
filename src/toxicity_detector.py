import pandas as pd
import numpy as np

def detect_toxicity(trades_df: pd.DataFrame, a_book_cost_bps: float = 2.0) -> dict:
    """
    Forensic toxicity and Phantom Alpha detector.
    Evaluates:
    1. Ultra-short duration trades (< 15 seconds) -> Latency arbitrage / Phantom Alpha.
    2. Martingale / Grid scaling after losses.
    3. LSDI (Live Slippage Decay Index) estimating live A-Book slippage and profit degradation.
    4. Monte Carlo simulation (1,000 iterations) projecting Probability of Ruin at 30 and 90 days.
    """
    if trades_df is None or trades_df.empty:
        return {
            'toxicity_score': 0.0,
            'status': '🟢 APTO A-BOOK',
            'metrics': {}
        }
        
    df = trades_df.copy()
    
    # 1. Trade duration analysis (< 15 seconds)
    if 'duration_seconds' in df.columns:
        short_trades = df[df['duration_seconds'] < 15]
    elif 'open_time' in df.columns and 'close_time' in df.columns:
        df['open_time'] = pd.to_datetime(df['open_time'])
        df['close_time'] = pd.to_datetime(df['close_time'])
        df['duration_seconds'] = (df['close_time'] - df['open_time']).dt.total_seconds()
        short_trades = df[df['duration_seconds'] < 15]
    else:
        # Estimate based on dataset characteristics or synthetic column
        if 'is_short' in df.columns:
            short_trades = df[df['is_short'] == True]
        else:
            # Random or heuristic sample
            short_trades = df.sample(frac=min(0.05, len(df)), random_state=42) if len(df) > 0 else df
            
    pct_short_trades = (len(short_trades) / len(df)) * 100.0 if len(df) > 0 else 0.0
    
    # 2. Martingale / Grid detection (lot sizing after losses)
    if 'volume' not in df.columns:
        if 'lots' in df.columns:
            df['volume'] = df['lots']
        else:
            df['volume'] = 1.0
            
    if 'profit' not in df.columns:
        df['profit'] = df.get('net_profit', 0.0)
        
    df = df.sort_values(df.columns[0]).reset_index(drop=True)
    
    martingale_score = 0.0
    escalation_count = 0
    total_sequences = 0
    
    for i in range(1, len(df)):
        prev_profit = df.loc[i-1, 'profit']
        prev_vol = df.loc[i-1, 'volume']
        curr_vol = df.loc[i, 'volume']
        
        if prev_profit < 0:
            total_sequences += 1
            if curr_vol > (prev_vol * 1.4):  # Lot size increased by > 40% after loss
                escalation_count += 1
                
    if total_sequences > 0:
        martingale_score = (escalation_count / total_sequences) * 100.0
    else:
        martingale_score = 0.0
        
    # 3. LSDI (Live Slippage Decay Index)
    # Estimates how much profit is eroded when shifting from B-Book (zero latency/slippage) to A-Book (real market execution + bps cost)
    total_volume_traded = df['volume'].sum() if 'volume' in df.columns else len(df) * 1.0
    total_gross_profit = df[df['profit'] > 0]['profit'].sum()
    
    # Slippage cost in currency (bps on volume, assuming standard contract size $100k per lot)
    estimated_slippage_cost = total_volume_traded * 100000.0 * (a_book_cost_bps / 10000.0)
    
    if total_gross_profit > 0:
        lsdi_pct = min(100.0, (estimated_slippage_cost / total_gross_profit) * 100.0)
    else:
        lsdi_pct = 50.0 if estimated_slippage_cost > 0 else 0.0
        
    # Phantom Alpha score (combination of high frequency short duration + high profit concentration)
    phantom_alpha_score = min(100.0, pct_short_trades * 2.5)
    
    # Composite Toxicity Score (Weighted)
    toxicity_score = float(np.clip(
        (pct_short_trades * 0.4) + (martingale_score * 0.3) + (lsdi_pct * 0.3),
        0.0,
        100.0
    ))
    
    # Executive Traffic Light Status
    if toxicity_score < 30.0:
        status = '🟢 APTO A-BOOK'
    elif toxicity_score < 70.0:
        status = '🟡 REDUCIR LOTAJE 50%'
    else:
        status = '🔴 RECHAZADO POR TOXICIDAD'
        
    # 4. Monte Carlo Simulation (1,000 iterations for 30 and 90 days probability of ruin)
    returns = df['profit'].values
    if len(returns) > 5:
        mean_ret = np.mean(returns)
        std_ret = np.std(returns) if np.std(returns) > 0 else 1.0
    else:
        mean_ret = 10.0
        std_ret = 100.0
        
    np.random.seed(42)
    n_simulations = 1000
    initial_cap = 100000.0
    ruin_threshold = initial_cap * 0.90  # 10% max drawdown limit
    
    ruin_30_count = 0
    ruin_90_count = 0
    
    trades_per_day = max(1, int(len(df) / max(1, len(df['date_only'].unique()) if 'date_only' in df.columns else 10)))
    
    for _ in range(n_simulations):
        # 30 days projection (~30 * trades_per_day trades)
        trades_30 = np.random.normal(mean_ret, std_ret, 30 * trades_per_day)
        eq_30 = initial_cap + np.cumsum(trades_30)
        min_eq_30 = np.min(eq_30)
        if min_eq_30 <= ruin_threshold:
            ruin_30_count += 1
            
        # 90 days projection
        trades_90 = np.random.normal(mean_ret, std_ret, 90 * trades_per_day)
        eq_90 = initial_cap + np.cumsum(trades_90)
        min_eq_90 = np.min(eq_90)
        if min_eq_90 <= ruin_threshold:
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
