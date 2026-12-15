import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pdfplumber
import io

def generate_sample_profile(profile_type: str) -> pd.DataFrame:
    """
    Generates realistic trade histories for 3 demo profiles:
    1. '1. Trader Sistemático Apto'
    2. '2. Trader con Martingala Oculta'
    3. '3. Trader con Phantom Alpha / Arbitraje de Latencia'
    """
    np.random.seed(123)
    n_trades = 120
    start_time = datetime.now() - timedelta(days=15)
    timestamps = [start_time + timedelta(hours=i*3, minutes=np.random.randint(0, 59)) for i in range(n_trades)]
    
    if profile_type == '1. Trader Sistemático Apto':
        # Consistent, stable lot size, duration > 15s, steady growth
        volumes = np.random.choice([1.0, 1.5, 2.0], size=n_trades, p=[0.5, 0.3, 0.2])
        profits = np.random.normal(180, 250, n_trades)
        durations = np.random.randint(60, 3600, n_trades) # seconds
        
    elif profile_type == '2. Trader con Martingala Oculta':
        # Lot size increases dramatically after losses
        volumes = np.ones(n_trades)
        profits = np.random.normal(80, 300, n_trades)
        durations = np.random.randint(300, 7200, n_trades)
        
        current_vol = 1.0
        for i in range(n_trades):
            if i > 0 and profits[i-1] < 0:
                current_vol *= 2.0  # Double down on loss
                if current_vol > 16.0:
                    current_vol = 1.0
            else:
                current_vol = 1.0
            volumes[i] = current_vol
            # Martingale scaling increases profit volatility / risk of ruin
            if current_vol > 4.0:
                profits[i] = np.random.choice([-1500.0, 1200.0], p=[0.7, 0.3])
                
    elif profile_type == '3. Trader con Phantom Alpha / Arbitraje de Latencia':
        # Many ultra-short duration trades (< 15s) with high frequency spikes
        volumes = np.random.choice([2.0, 5.0, 10.0], size=n_trades)
        profits = np.random.normal(350, 150, n_trades)
        durations = np.random.randint(2, 14, n_trades) # all < 15s
        
    else:
        volumes = np.ones(n_trades)
        profits = np.random.normal(100, 200, n_trades)
        durations = np.random.randint(60, 1000, n_trades)
        
    df = pd.DataFrame({
        'ticket': [100000 + i for i in range(n_trades)],
        'time': timestamps,
        'type': np.random.choice(['buy', 'sell'], size=n_trades),
        'volume': volumes,
        'open_price': 1.1000 + np.random.normal(0, 0.01, n_trades),
        'close_price': 1.1020 + np.random.normal(0, 0.01, n_trades),
        'profit': profits,
        'duration_seconds': durations
    })
    
    return df

def normalize_trade_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalizes any trade dataframe into standard columns:
    ticket, time, type, volume, open_price, close_price, profit, duration_seconds.
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=['ticket', 'time', 'type', 'volume', 'open_price', 'close_price', 'profit', 'duration_seconds'])
    
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = ['_'.join(str(c) for c in col if str(c) != '') for col in df.columns]
        
    df.columns = [str(c).strip().lower() for c in df.columns]
    
    mapping = {}
    for col in df.columns:
        if any(k in col for k in ['ticket', 'id', 'deal', 'order', 'position']):
            mapping[col] = 'ticket'
        elif any(k in col for k in ['time', 'open time', 'date', 'datetime', 'timestamp', 'fecha']):
            mapping[col] = 'time'
        elif any(k in col for k in ['type', 'action', 'side', 'tipo']):
            mapping[col] = 'type'
        elif any(k in col for k in ['volume', 'lots', 'size', 'quantity', 'volumen', 'lotes']):
            mapping[col] = 'volume'
        elif any(k in col for k in ['profit', 'net profit', 'pnl', 'gain', 'beneficio', 'neto']):
            mapping[col] = 'profit'
        elif any(k in col for k in ['open price', 'price', 'entry price', 'precio apertura']):
            mapping[col] = 'open_price'
        elif any(k in col for k in ['close price', 'exit price', 'precio cierre']):
            mapping[col] = 'close_price'
        elif any(k in col for k in ['duration', 'duration_seconds', 'seconds', 'duracion']):
            mapping[col] = 'duration_seconds'
            
    df = df.rename(columns=mapping)
    
    if 'time' not in df.columns:
        for col in df.columns:
            if df[col].dtype == object or pd.api.types.is_datetime64_any_dtype(df[col]):
                try:
                    parsed = pd.to_datetime(df[col], errors='coerce')
                    if parsed.notna().sum() > 0:
                        df['time'] = parsed
                        break
                except:
                    pass
        if 'time' not in df.columns:
            df['time'] = pd.date_range(start='2025-01-01', periods=len(df), freq='H')
    else:
        df['time'] = pd.to_datetime(df['time'], errors='coerce')
        df['time'] = df['time'].fillna(pd.Timestamp('2025-01-01'))
        
    if 'profit' not in df.columns:
        profit_found = False
        for col in df.columns:
            if col not in ['ticket', 'volume', 'duration_seconds', 'open_price', 'close_price']:
                num_col = pd.to_numeric(df[col], errors='coerce')
                if num_col.notna().sum() > len(df) * 0.5:
                    df['profit'] = num_col.fillna(0.0)
                    profit_found = True
                    break
        if not profit_found:
            df['profit'] = 0.0
    else:
        df['profit'] = pd.to_numeric(df['profit'], errors='coerce').fillna(0.0)
        
    if 'volume' not in df.columns:
        df['volume'] = 1.0
    else:
        df['volume'] = pd.to_numeric(df['volume'], errors='coerce').fillna(1.0)
        
    if 'duration_seconds' not in df.columns:
        df['duration_seconds'] = 300
    else:
        df['duration_seconds'] = pd.to_numeric(df['duration_seconds'], errors='coerce').fillna(300)
        
    if 'ticket' not in df.columns:
        df['ticket'] = range(100000, 100000 + len(df))
        
    if 'type' not in df.columns:
        df['type'] = 'buy'
        
    standard_cols = ['ticket', 'time', 'type', 'volume', 'open_price', 'close_price', 'profit', 'duration_seconds']
    for sc in standard_cols:
        if sc not in df.columns:
            if sc in ['open_price', 'close_price']:
                df[sc] = 1.1000
            elif sc == 'type':
                df[sc] = 'buy'
            else:
                df[sc] = 0.0
                
    return df[standard_cols]

def universal_csv_reader(uploaded_file) -> pd.DataFrame:
    """
    Universal CSV reader supporting MT4, MT5, Tradovate, TradingView, and standard formats
    with automatic separator detection (, ; \t).
    """
    try:
        if hasattr(uploaded_file, 'seek'):
            uploaded_file.seek(0)
            sample = uploaded_file.read(2048)
            if isinstance(sample, bytes):
                sample = sample.decode('utf-8', errors='ignore')
            uploaded_file.seek(0)
        else:
            sample = str(uploaded_file)[:2048]
            
        sep = ','
        if sample.count(';') > sample.count(','):
            sep = ';'
        elif sample.count('\t') > sample.count(',') and sample.count('\t') > sample.count(';'):
            sep = '\t'
            
        if hasattr(uploaded_file, 'seek'):
            df = pd.read_csv(uploaded_file, sep=sep, on_bad_lines='skip')
        else:
            df = pd.read_csv(io.StringIO(uploaded_file), sep=sep, on_bad_lines='skip')
    except Exception as e:
        try:
            if hasattr(uploaded_file, 'seek'):
                uploaded_file.seek(0)
                df = pd.read_csv(uploaded_file, on_bad_lines='skip')
            else:
                df = pd.read_csv(io.StringIO(uploaded_file), on_bad_lines='skip')
        except Exception as e2:
            raise ValueError(f"Error reading CSV file: {e2}")
            
    return normalize_trade_dataframe(df)


def parse_pdf_trades(file_bytes) -> pd.DataFrame:
    dfs = []
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    if table and len(table) > 1:
                        header = [str(c).strip().lower() for c in table[0]]
                        header_str = " ".join(header)
                        if any(k in header_str for k in ['profit', 'pnl', 'net', 'beneficio', 'time', 'date', 'fecha']):
                            df_table = pd.DataFrame(table[1:], columns=table[0])
                            dfs.append(df_table)
                        elif len(table) > 2:
                            df_table = pd.DataFrame(table[1:], columns=table[0] if len(table[0]) == len(table[1]) else None)
                            dfs.append(df_table)
        if dfs:
            combined = pd.concat(dfs, ignore_index=True)
            return normalize_trade_dataframe(combined)
    except Exception as e:
        print(f"Error parsing PDF: {e}")
    return pd.DataFrame()

def parse_excel_trades(file_obj) -> pd.DataFrame:
    try:
        xls = pd.ExcelFile(file_obj)
        dfs = []
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            if not df.empty and len(df.columns) > 1:
                dfs.append(df)
        if dfs:
            combined = pd.concat(dfs, ignore_index=True)
            return normalize_trade_dataframe(combined)
    except Exception as e:
        try:
            df = pd.read_excel(file_obj)
            return normalize_trade_dataframe(df)
        except Exception as e2:
            print(f"Error parsing Excel: {e2}")
    return pd.DataFrame()

def parse_html_trades(file_obj) -> pd.DataFrame:
    try:
        content = file_obj.read() if hasattr(file_obj, 'read') else file_obj
        if isinstance(content, bytes):
            content_str = content.decode('utf-8', errors='ignore')
        else:
            content_str = str(content)
            
        tables = pd.read_html(io.StringIO(content_str))
        dfs = []
        for df in tables:
            if not df.empty and len(df.columns) > 2:
                df_str = " ".join([str(c).lower() for c in df.columns])
                if any(k in df_str for k in ['profit', 'pnl', 'net', 'beneficio', 'order', 'ticket', 'time']):
                    dfs.append(df)
                elif len(df) > 3:
                    dfs.append(df)
        if dfs:
            combined = pd.concat(dfs, ignore_index=True)
            return normalize_trade_dataframe(combined)
    except Exception as e:
        print(f"Error parsing HTML: {e}")
    return pd.DataFrame()

def load_multi_format_trades(uploaded_files) -> pd.DataFrame:
    """
    Accepts a single uploaded file or a list of uploaded files (csv, pdf, xlsx, xls, html, htm).
    Extracts, normalizes, and concatenates all trades into a single clean DataFrame.
    """
    if uploaded_files is None:
        return pd.DataFrame()
        
    if not isinstance(uploaded_files, list):
        uploaded_files = [uploaded_files]
        
    all_dfs = []
    for file in uploaded_files:
        filename = getattr(file, 'name', '').lower()
        
        if hasattr(file, 'seek'):
            file.seek(0)
            file_bytes = file.read()
            file.seek(0)
        else:
            file_bytes = file
            
        df = pd.DataFrame()
        try:
            if filename.endswith('.pdf'):
                df = parse_pdf_trades(file_bytes)
            elif filename.endswith(('.xlsx', '.xls')):
                df = parse_excel_trades(io.BytesIO(file_bytes) if isinstance(file_bytes, bytes) else file)
            elif filename.endswith(('.html', '.htm')):
                df = parse_html_trades(file_bytes)
            elif filename.endswith('.csv') or 'csv' in getattr(file, 'type', ''):
                df = universal_csv_reader(file)
            else:
                if filename.endswith(('.xls', '.xlsx')):
                    df = parse_excel_trades(io.BytesIO(file_bytes) if isinstance(file_bytes, bytes) else file)
                elif filename.endswith(('.html', '.htm')):
                    df = parse_html_trades(file_bytes)
                elif filename.endswith('.pdf'):
                    df = parse_pdf_trades(file_bytes)
                else:
                    df = universal_csv_reader(file)
                    
            if not df.empty:
                all_dfs.append(df)
        except Exception as e:
            print(f"Error processing file {filename}: {e}")
            
    if all_dfs:
        combined_df = pd.concat(all_dfs, ignore_index=True)
        if 'time' in combined_df.columns:
            combined_df = combined_df.sort_values('time').reset_index(drop=True)
        return combined_df
        
    return pd.DataFrame()

