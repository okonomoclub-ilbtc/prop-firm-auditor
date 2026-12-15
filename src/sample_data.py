import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pdfplumber
import io
import re

def generate_sample_profile(profile_type: str) -> pd.DataFrame:
    np.random.seed(123)
    n_trades = 120
    start_time = datetime.now() - timedelta(days=15)
    timestamps = [start_time + timedelta(hours=i*3, minutes=np.random.randint(0, 59)) for i in range(n_trades)]
    if profile_type == '1. Trader Sistemático Apto':
        v = np.random.choice([1.0, 1.5, 2.0], size=n_trades, p=[0.5, 0.3, 0.2])
        p = np.random.normal(180, 250, n_trades)
        d = np.random.randint(60, 3600, n_trades)
    elif profile_type == '2. Trader con Martingala Oculta':
        v = np.ones(n_trades)
        p = np.random.normal(80, 300, n_trades)
        d = np.random.randint(300, 7200, n_trades)
        cv = 1.0
        for i in range(n_trades):
            if i > 0 and p[i-1] < 0:
                cv *= 2.0
                if cv > 16.0: cv = 1.0
            else: cv = 1.0
            v[i] = cv
            if cv > 4.0: p[i] = np.random.choice([-1500.0, 1200.0], p=[0.7, 0.3])
    elif profile_type == '3. Trader con Phantom Alpha / Arbitraje de Latencia':
        v = np.random.choice([2.0, 5.0, 10.0], size=n_trades)
        p = np.random.normal(350, 150, n_trades)
        d = np.random.randint(2, 14, n_trades)
    else:
        v = np.ones(n_trades)
        p = np.random.normal(100, 200, n_trades)
        d = np.random.randint(60, 1000, n_trades)
    return pd.DataFrame({
        'ticket': [100000 + i for i in range(n_trades)],
        'time': timestamps,
        'type': np.random.choice(['buy', 'sell'], size=n_trades),
        'volume': v,
        'open_price': 1.1000 + np.random.normal(0, 0.01, n_trades),
        'close_price': 1.1020 + np.random.normal(0, 0.01, n_trades),
        'profit': p,
        'duration_seconds': d
    })

def normalize_trade_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=['ticket', 'time', 'type', 'volume', 'open_price', 'close_price', 'profit', 'duration_seconds'])
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = ['_'.join(str(c) for c in col if str(c) != '') for col in df.columns]
    df.columns = [str(c).strip().lower() for c in df.columns]
    
    stop_k = ['orders', 'órdenes', 'deals', 'transacciones', 'working orders']
    for i, row in df.iterrows():
        if any(sk in ' '.join([str(v).lower() for v in row.values]) for sk in stop_k):
            if i > 3:
                df = df.iloc[:i]
                break
    mapping = {}
    for col in df.columns:
        cl = str(col).lower()
        if any(k in cl for k in ['position', 'ticket', 'id', 'deal', 'posición']) and not any(pk in cl for pk in ['profit', 'beneficio', 'commission', 'comisión', 'swap']):
            mapping[col] = 'ticket'
        elif any(k in cl for k in ['time', 'open time', 'date', 'datetime', 'timestamp', 'hora', 'fecha']):
            mapping[col] = 'time'
        elif any(k in cl for k in ['type', 'action', 'side', 'tipo']):
            mapping[col] = 'type'
        elif any(k in cl for k in ['volume', 'lots', 'size', 'quantity', 'volumen', 'lotes']):
            mapping[col] = 'volume'
        elif any(k in cl for k in ['profit', 'net profit', 'pnl', 'gain', 'beneficio', 'neto']) and not any(tk in cl for tk in ['ticket', 'position', 'posición']):
            mapping[col] = 'profit_raw'
        elif any(k in cl for k in ['commission', 'comisión', 'comision']):
            mapping[col] = 'commission'
        elif any(k in cl for k in ['swap']):
            mapping[col] = 'swap'
        elif any(k in cl for k in ['open price', 'price', 'entry price', 'precio apertura']):
            mapping[col] = 'open_price'
        elif any(k in cl for k in ['close price', 'exit price', 'precio cierre']):
            mapping[col] = 'close_price'
        elif any(k in cl for k in ['duration', 'duration_seconds', 'seconds', 'duracion']):
            mapping[col] = 'duration_seconds'
    df = df.rename(columns=mapping)
    if 'type' in df.columns:
        df['ts'] = df['type'].astype(str).str.lower().str.strip()
        mask = df['ts'].isin(['buy', 'sell', 'b', 's'])
        if mask.sum() > 0: df = df[mask].copy()
        df['type'] = df['ts'].apply(lambda x: 'buy' if 'b' in x else ('sell' if 's' in x else 'buy'))
        df = df.drop(columns=['ts'])
    if 'time' in df.columns:
        def parse_mt5(val):
            if pd.isna(val): return pd.Timestamp('2025-01-01')
            s = str(val).strip()
            m = re.match(r'(\d{4})\.(\d{2})\.(\d{2})\s+(\d{2}):(\d{2}):(\d{2})', s)
            if m:
                y, mo, d, h, mi, sc = m.groups()
                return pd.Timestamp(f'{y}-{mo}-{d} {h}:{mi}:{sc}')
            dt = pd.to_datetime(s, errors='coerce')
            return dt if pd.notna(dt) else pd.Timestamp('2025-01-01')
        df['time'] = df['time'].apply(parse_mt5)
    else:
        df['time'] = pd.date_range(start='2025-01-01', periods=len(df), freq='H')
    df['time'] = pd.to_datetime(df['time'], errors='coerce').fillna(pd.Timestamp('2025-01-01'))
    p_col = 'profit_raw' if 'profit_raw' in df.columns else ('profit' if 'profit' in df.columns else None)
    p_num = pd.to_numeric(df[p_col], errors='coerce').fillna(0.0) if p_col else pd.Series(0.0, index=df.index)
    c_num = pd.to_numeric(df['commission'], errors='coerce').fillna(0.0) if 'commission' in df.columns else 0.0
    s_num = pd.to_numeric(df['swap'], errors='coerce').fillna(0.0) if 'swap' in df.columns else 0.0
    df['profit'] = p_num + c_num + s_num
    df['volume'] = pd.to_numeric(df['volume'], errors='coerce').fillna(1.0) if 'volume' in df.columns else 1.0
    df['duration_seconds'] = pd.to_numeric(df['duration_seconds'], errors='coerce').fillna(300) if 'duration_seconds' in df.columns else 300
    df['ticket'] = pd.to_numeric(df['ticket'], errors='coerce').fillna(range(100000, 100000 + len(df))) if 'ticket' in df.columns else range(100000, 100000 + len(df))
    for sc in ['ticket', 'time', 'type', 'volume', 'open_price', 'close_price', 'profit', 'duration_seconds']:
        if sc not in df.columns:
            df[sc] = 1.1000 if sc in ['open_price', 'close_price'] else ('buy' if sc == 'type' else 0.0)
    return df[['ticket', 'time', 'type', 'volume', 'open_price', 'close_price', 'profit', 'duration_seconds']]

def universal_csv_reader(f_obj):
    try:
        sample = f_obj.read(2048).decode('utf-8', errors='ignore') if hasattr(f_obj, 'read') else str(f_obj)[:2048]
        if hasattr(f_obj, 'seek'): f_obj.seek(0)
        sep = ';' if sample.count(';') > sample.count(',') else ('\t' if sample.count('\t') > sample.count(',') else ',')
        df = pd.read_csv(f_obj, sep=sep, on_bad_lines='skip') if hasattr(f_obj, 'seek') else pd.read_csv(io.StringIO(f_obj), sep=sep, on_bad_lines='skip')
    except Exception:
        df = pd.read_csv(f_obj, on_bad_lines='skip') if hasattr(f_obj, 'seek') else pd.read_csv(io.StringIO(f_obj), on_bad_lines='skip')
    return normalize_trade_dataframe(df)

def parse_pdf_trades(file_bytes):
    dfs = []
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    if table and len(table) > 1:
                        hs = ' '.join([str(c).strip().lower() for c in table[0]])
                        if any(k in hs for k in ['profit', 'pnl', 'net', 'beneficio', 'time', 'date', 'fecha', 'positions', 'posiciones']):
                            dfs.append(pd.DataFrame(table[1:], columns=table[0]))
        if dfs: return normalize_trade_dataframe(pd.concat(dfs, ignore_index=True))
    except Exception: pass
    return pd.DataFrame()

def parse_excel_trades(file_obj):
    try:
        xls = pd.ExcelFile(file_obj)
        dfs = [pd.read_excel(xls, sheet_name=s) for s in xls.sheet_names]
        if dfs: return normalize_trade_dataframe(pd.concat(dfs, ignore_index=True))
    except Exception:
        try: return normalize_trade_dataframe(pd.read_excel(file_obj))
        except Exception: pass
    return pd.DataFrame()

def parse_html_trades(file_obj):
    try:
        content = file_obj.read() if hasattr(file_obj, 'read') else file_obj
        cs = content.decode('utf-8', errors='ignore') if isinstance(content, bytes) else str(content)
        dfs = [df for df in pd.read_html(io.StringIO(cs)) if not df.empty and len(df.columns) > 2]
        if dfs: return normalize_trade_dataframe(pd.concat(dfs, ignore_index=True))
    except Exception: pass
    return pd.DataFrame()

def load_multi_format_trades(uploaded_files):
    if uploaded_files is None: return pd.DataFrame()
    if not isinstance(uploaded_files, list): uploaded_files = [uploaded_files]
    all_dfs = []
    for file in uploaded_files:
        fn = getattr(file, 'name', '').lower()
        fb = file.read() if hasattr(file, 'seek') else file
        if hasattr(file, 'seek'): file.seek(0)
        try:
            if fn.endswith('.pdf'): df = parse_pdf_trades(fb)
            elif fn.endswith(('.xlsx', '.xls')): df = parse_excel_trades(io.BytesIO(fb) if isinstance(fb, bytes) else file)
            elif fn.endswith(('.html', '.htm')): df = parse_html_trades(fb)
            else: df = universal_csv_reader(file)
            if not df.empty: all_dfs.append(df)
        except Exception: pass
    if all_dfs:
        cdf = pd.concat(all_dfs, ignore_index=True)
        if 'time' in cdf.columns: cdf = cdf.sort_values('time').reset_index(drop=True)
        return cdf
    return pd.DataFrame()
