import io
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


OUTPUT_COLUMNS = [
    'ticket', 'symbol', 'open_time', 'close_time', 'time', 'type',
    'volume', 'open_price', 'close_price', 'profit', 'duration_seconds', 'duration_is_real'
]

NON_TRADE_TYPES = {
    'balance', 'credit', 'charge', 'correction', 'bonus', 'commission',
    'interest', 'so compensation', 'deposit', 'withdrawal', 'dividends', 'tax',
    'buy limit', 'sell limit', 'buy stop', 'sell stop', 'buy stop limit', 'sell stop limit'
}


def generate_sample_profile(profile_type: str) -> pd.DataFrame:
    rng = np.random.default_rng(123)
    n_trades = 120
    start_time = datetime.now() - timedelta(days=15)
    open_times = [start_time + timedelta(hours=i * 3, minutes=int(rng.integers(0, 59))) for i in range(n_trades)]
    if profile_type == '1. Trader Sistemático Apto':
        v = rng.choice([1.0, 1.5, 2.0], size=n_trades, p=[0.5, 0.3, 0.2])
        p = rng.normal(180, 250, n_trades)
        d = rng.integers(60, 3600, n_trades)
        syms = rng.choice(['EURUSD', 'GBPUSD', 'USDJPY'], size=n_trades)
    elif profile_type == '2. Trader con Martingala Oculta':
        v = np.ones(n_trades)
        p = rng.normal(80, 300, n_trades)
        d = rng.integers(300, 7200, n_trades)
        cv = 1.0
        for i in range(n_trades):
            if i > 0 and p[i - 1] < 0:
                cv *= 2.0
                if cv > 16.0:
                    cv = 1.0
            else:
                cv = 1.0
            v[i] = cv
            if cv > 4.0:
                p[i] = float(rng.choice([-1500.0, 1200.0], p=[0.7, 0.3]))
        syms = rng.choice(['XAUUSD', 'EURUSD'], size=n_trades)
    elif profile_type == '3. Trader con Phantom Alpha / Arbitraje de Latencia':
        v = rng.choice([2.0, 5.0, 10.0], size=n_trades)
        p = rng.normal(350, 150, n_trades)
        d = rng.integers(2, 14, n_trades)
        syms = rng.choice(['NAS100', 'US30', 'XAUUSD'], size=n_trades)
    else:
        v = np.ones(n_trades)
        p = rng.normal(100, 200, n_trades)
        d = rng.integers(60, 1000, n_trades)
        syms = rng.choice(['EURUSD'], size=n_trades)

    close_times = [ot + timedelta(seconds=int(sec)) for ot, sec in zip(open_times, d)]
    base_prices = np.array([
        2650.0 if s == 'XAUUSD' else (20000.0 if s == 'NAS100' else (42000.0 if s == 'US30' else 1.1000))
        for s in syms
    ])
    return pd.DataFrame({
        'ticket': [100000 + i for i in range(n_trades)],
        'symbol': syms,
        'open_time': open_times,
        'close_time': close_times,
        'time': close_times,
        'type': rng.choice(['buy', 'sell'], size=n_trades),
        'volume': v,
        'open_price': base_prices,
        'close_price': base_prices,
        'profit': p,
        'duration_seconds': d.astype(float),
        'duration_is_real': True,
    })


def decode_bytes_smart(raw: bytes) -> str:
    """Decode UTF-16 LE/BE (MT4/MT5 exports), UTF-8-SIG, UTF-8, or Latin-1 reliably."""
    if not isinstance(raw, (bytes, bytearray)):
        return str(raw)
    data = bytes(raw)
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16', errors='ignore')
    if data.startswith(b'\xef\xbb\xbf'):
        return data.decode('utf-8-sig', errors='ignore')
    # Detect BOM-less UTF-16 LE (common in MT5 HTML exports: lots of null bytes in odd positions)
    sample = data[:2000]
    if len(sample) >= 20 and sample.count(b'\x00') > len(sample) * 0.25:
        try:
            return data.decode('utf-16-le', errors='ignore')
        except Exception:
            pass
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return data.decode('latin-1', errors='ignore')


def parse_money_value(val) -> float:
    """
    Parse monetary strings from MT4/MT5, NinjaTrader, Tradovate, cTrader, TradeLocker:
      '($350.00)' -> -350.0
      '$1,250.50' -> 1250.5
      '1 234.56'  -> 1234.56
      '1.234,56'  -> 1234.56
      '−45.20'    -> -45.2
    Returns np.nan if unparseable.
    """
    if pd.isna(val):
        return np.nan
    if isinstance(val, (int, float, np.number)):
        return float(val) if np.isfinite(val) else np.nan

    s = str(val).strip()
    if not s or s.lower() in ('nan', 'none', '-', '--', 'n/a'):
        return np.nan

    # Unicode minus and non-breaking spaces
    s = s.replace('\u2212', '-').replace('\xa0', '').replace(' ', '')
    is_neg = False
    if s.startswith('(') and s.endswith(')'):
        is_neg = True
        s = s[1:-1].strip()
    elif s.startswith('-'):
        is_neg = True
        s = s[1:].strip()
    elif s.startswith('+'):
        s = s[1:].strip()

    # Strip currency symbols and codes
    s = re.sub(r'[^\d,\.]', '', s)
    if not s:
        return np.nan

    # Disambiguate European (1.234,56) vs US (1,234.56) decimal separators
    if ',' in s and '.' in s:
        if s.rfind(',') > s.rfind('.'):
            s = s.replace('.', '').replace(',', '.')
        else:
            s = s.replace(',', '')
    elif ',' in s:
        parts = s.split(',')
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            s = s.replace(',', '.')
        else:
            s = s.replace(',', '')
    elif s.count('.') > 1:
        # e.g. '1.234.567'
        s = s.replace('.', '')

    try:
        num = float(s)
        return -num if is_neg else num
    except ValueError:
        return np.nan


def parse_timestamp_smart(val):
    if pd.isna(val):
        return pd.NaT
    s = str(val).strip()
    if not s or s.lower() in ('nan', 'none', '-'):
        return pd.NaT
    # MT4 / MT5 format: YYYY.MM.DD HH:MM:SS (optional fractional seconds)
    m = re.match(r'^(\d{4})\.(\d{2})\.(\d{2})(?:\s+(\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?))?$', s)
    if m:
        y, mo, d, tpart = m.groups()
        iso = f"{y}-{mo}-{d} {tpart}" if tpart else f"{y}-{mo}-{d}"
        return pd.to_datetime(iso, errors='coerce')
    return pd.to_datetime(s, errors='coerce')


def _empty_normalized_df() -> pd.DataFrame:
    return pd.DataFrame(columns=OUTPUT_COLUMNS)


def _match_column_role(col_name: str) -> str | None:
    """
    Map a raw column header to a canonical role using precise word-boundary rules.
    Order matters: more specific roles are matched first so 'side' never maps to 'ticket'.
    """
    cl = str(col_name).strip().lower()
    cl_clean = re.sub(r'[\s_\-/\.]+', ' ', cl).strip()

    # Handle pandas deduplicated headers like 'time.1' / 'price.1'
    dup_match = re.match(r'^(time|price|hora|fecha|precio)\s+(\d+)$', cl_clean)
    if dup_match:
        base, idx_str = dup_match.groups()
        idx_num = int(idx_str)
        if base in ('time', 'hora', 'fecha'):
            return 'close_time' if idx_num >= 1 else 'open_time'
        if base in ('price', 'precio'):
            return 'close_price' if idx_num >= 1 else 'open_price'

    # Profit / Commission / Swap
    if re.search(r'\b(net profit|net pnl|netpnl|net p&l|profit net|beneficio neto)\b', cl_clean):
        return 'net_profit'
    if re.search(r'\b(gross profit|profit|pnl|p&l|gain|beneficio|resultado)\b', cl_clean) and not re.search(r'\b(ticket|position|posicion|posición|%|pct|factor|ratio|target)\b', cl_clean):
        return 'profit_raw'
    if re.search(r'\b(commission|comm|comision|comisión|fee|fees)\b', cl_clean):
        return 'commission'
    if re.search(r'\bswap\b', cl_clean):
        return 'swap'

    # Side / Type (checked BEFORE ticket/id!)
    if re.search(r'\b(side|direction|action|type|tipo|direccion|dirección|buy/sell|b/s|pos side)\b', cl_clean):
        return 'type'

    # Symbol / Instrument
    if re.search(r'\b(symbol|instrument|item|pair|asset|ticker|simbolo|símbolo|instrumento|activo|par|contract|mercado|market)\b', cl_clean):
        return 'symbol'

    # Times
    if re.search(r'\b(close time|closing time|exit time|closed at|close date|exit date|hora cierre|fecha cierre|closed time)\b', cl_clean):
        return 'close_time'
    if re.search(r'\b(open time|opening time|entry time|opened at|open date|entry date|hora apertura|fecha apertura|opened time)\b', cl_clean):
        return 'open_time'
    if re.search(r'\b(time|timestamp|datetime|date|fecha|hora)\b', cl_clean):
        return 'time_generic'

    # Volume / Lots
    if re.search(r'\b(volume|lots|lot|qty|quantity|size|contracts|volumen|lotes|cantidad|contratos|units)\b', cl_clean):
        return 'volume'

    # Prices
    if re.search(r'\b(close price|closing price|exit price|avg exit|precio cierre|precio salida)\b', cl_clean):
        return 'close_price'
    if re.search(r'\b(open price|opening price|entry price|avg entry|precio apertura|precio entrada)\b', cl_clean):
        return 'open_price'
    if re.search(r'\b(price|precio)\b', cl_clean):
        return 'price_generic'

    # Duration
    if re.search(r'\b(duration|duration seconds|hold time|seconds|duracion|duración)\b', cl_clean):
        return 'duration_seconds'

    # Ticket / Position ID (strict word boundaries, no naked 'id' substring!)
    if re.search(r'\b(ticket|position|posicion|posición|deal|order id|trade id|position id|id)\b', cl_clean):
        return 'ticket'

    return None


def _truncate_after_section_marker(df: pd.DataFrame) -> pd.DataFrame:
    """Stop MT4/MT5 combined sheets before 'Orders', 'Deals', 'Working Orders', or 'Summary' sections."""
    section_markers = ('orders', 'órdenes', 'ordenes', 'deals', 'transacciones', 'working orders', 'summary', 'resumen', 'open positions', 'posiciones abiertas')
    for pos in range(len(df)):
        if pos < 1:
            continue
        non_empty = [str(v).strip().lower() for v in df.iloc[pos].values if pd.notna(v) and str(v).strip() not in ('', 'nan')]
        if len(non_empty) == 1 and non_empty[0] in section_markers:
            return df.iloc[:pos].copy()
    return df


def _deduplicate_raw_headers(cols) -> list[str]:
    """Ensure raw column names remain distinguishable (e.g., MT5's two 'Time' and two 'Price' columns)."""
    seen = {}
    out = []
    for c in cols:
        name = str(c).strip()
        key = name.lower()
        count = seen.get(key, 0)
        seen[key] = count + 1
        out.append(name if count == 0 else f"{name}.{count}")
    return out


def normalize_trade_dataframe(df: pd.DataFrame, return_diagnostics: bool = False):
    diag = {
        'raw_rows': 0 if df is None else len(df),
        'parsed_rows': 0,
        'rows_dropped': 0,
        'mapped_columns': {},
        'notes': [],
    }
    if df is None or df.empty:
        return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()

    work = df.copy()
    if isinstance(work.columns, pd.MultiIndex):
        work.columns = [' '.join(str(c).strip() for c in col if str(c).strip() and not str(c).startswith('Unnamed')) for col in work.columns]
    work.columns = _deduplicate_raw_headers(work.columns)
    work = _truncate_after_section_marker(work)

    # Collision-free role assignment
    role_to_col = {}
    for col in work.columns:
        role = _match_column_role(col)
        if role is None:
            continue
        if role == 'time_generic':
            if 'open_time' not in role_to_col:
                role = 'open_time'
            elif 'close_time' not in role_to_col:
                role = 'close_time'
            else:
                continue
        elif role == 'price_generic':
            if 'open_price' not in role_to_col:
                role = 'open_price'
            elif 'close_price' not in role_to_col:
                role = 'close_price'
            else:
                continue

        if role not in role_to_col:
            role_to_col[role] = col

    diag['mapped_columns'] = {role: col for role, col in role_to_col.items()}

    # Ensure we actually have a profit column before fabricating trades
    if 'net_profit' not in role_to_col and 'profit_raw' not in role_to_col:
        diag['notes'].append("No se detectó columna de ganancia/profit en la tabla.")
        return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()

    out = pd.DataFrame(index=work.index)

    # Filter out non-trade rows (balance, credit, pending orders)
    if 'type' in role_to_col:
        ts = work[role_to_col['type']].astype(str).str.lower().str.strip()
        is_non_trade = ts.isin(NON_TRADE_TYPES)
        if is_non_trade.any():
            work = work[~is_non_trade].copy()
            out = out.loc[work.index]
            ts = ts.loc[work.index]
        # Normalize buy/sell/long/short strictly
        valid_dir = ts.isin({'buy', 'sell', 'b', 's', 'long', 'short'})
        if valid_dir.any():
            work = work[valid_dir].copy()
            out = out.loc[work.index]
            ts = ts.loc[work.index]
            out['type'] = ts.map(lambda x: 'sell' if x in ('sell', 's', 'short') else 'buy')
        else:
            out['type'] = 'unknown'
    else:
        out['type'] = 'unknown'

    if work.empty:
        diag['rows_dropped'] = diag['raw_rows']
        return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()

    # Ticket (safe replacement without fillna(range(...)) TypeError in pandas 2.x)
    fallback_tickets = pd.Series(np.arange(100000, 100000 + len(work)), index=work.index)
    if 'ticket' in role_to_col:
        t_num = pd.to_numeric(work[role_to_col['ticket']], errors='coerce')
        out['ticket'] = t_num.where(t_num.notna(), fallback_tickets).astype('Int64')
    else:
        out['ticket'] = fallback_tickets.astype('Int64')

    # Symbol
    if 'symbol' in role_to_col:
        out['symbol'] = work[role_to_col['symbol']].astype(str).str.strip().replace({'nan': '', 'None': ''})
    else:
        out['symbol'] = ''

    # Profit (prefer net_profit if present; otherwise gross profit + commission + swap)
    if 'net_profit' in role_to_col:
        p_raw = work[role_to_col['net_profit']].apply(parse_money_value)
        c_num = pd.Series(0.0, index=work.index)
        s_num = pd.Series(0.0, index=work.index)
    else:
        p_raw = work[role_to_col['profit_raw']].apply(parse_money_value)
        c_num = work[role_to_col['commission']].apply(parse_money_value).fillna(0.0) if 'commission' in role_to_col else pd.Series(0.0, index=work.index)
        s_num = work[role_to_col['swap']].apply(parse_money_value).fillna(0.0) if 'swap' in role_to_col else pd.Series(0.0, index=work.index)

    # Drop summary rows where profit itself is completely unparseable
    valid_profit_mask = p_raw.notna()
    dropped_profit = int((~valid_profit_mask).sum())
    if dropped_profit > 0:
        diag['notes'].append(f"{dropped_profit} filas sin profit numérico (resúmenes/encabezados) fueron descartadas.")
    work = work[valid_profit_mask].copy()
    out = out.loc[work.index]
    p_raw = p_raw.loc[work.index]
    c_num = c_num.loc[work.index]
    s_num = s_num.loc[work.index]
    out['profit'] = p_raw + c_num + s_num

    if out.empty:
        diag['rows_dropped'] = diag['raw_rows']
        return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()

    # Volume (do NOT invent 1.0 lot silently if missing)
    if 'volume' in role_to_col:
        vol = work[role_to_col['volume']].apply(parse_money_value)
        out['volume'] = vol
    else:
        out['volume'] = np.nan
        diag['notes'].append("No se encontró columna de volumen/lotes; quedó como NaN (sin rellenar 1.0 ficticio).")

    # Prices
    out['open_price'] = work[role_to_col['open_price']].apply(parse_money_value) if 'open_price' in role_to_col else np.nan
    out['close_price'] = work[role_to_col['close_price']].apply(parse_money_value) if 'close_price' in role_to_col else np.nan

    # Timestamps (open_time / close_time / time)
    open_ts = work[role_to_col['open_time']].apply(parse_timestamp_smart) if 'open_time' in role_to_col else pd.Series(pd.NaT, index=work.index)
    close_ts = work[role_to_col['close_time']].apply(parse_timestamp_smart) if 'close_time' in role_to_col else pd.Series(pd.NaT, index=work.index)

    out['open_time'] = open_ts
    out['close_time'] = close_ts
    out['time'] = close_ts.where(close_ts.notna(), open_ts)

    if out['time'].notna().any():
        valid_time_mask = out['time'].notna()
        dropped_time = int((~valid_time_mask).sum())
        if dropped_time > 0:
            diag['notes'].append(f"{dropped_time} filas sin fecha válida fueron descartadas (sin asignar 2025-01-01).")
        out = out[valid_time_mask].copy()
        work = work.loc[out.index]
    else:
        out['time'] = pd.date_range(start='2025-01-01', periods=len(out), freq='h')
        diag['notes'].append("No se detectaron fechas válidas; se generó secuencia horaria sintética solo para ordenar operaciones.")

    # Duration (strictly real — never fabricate 300s!)
    if 'duration_seconds' in role_to_col:
        dur = pd.to_numeric(work[role_to_col['duration_seconds']], errors='coerce')
        out['duration_seconds'] = dur
        out['duration_is_real'] = dur.notna()
    elif out['open_time'].notna().any() and out['close_time'].notna().any():
        dur = (out['close_time'] - out['open_time']).dt.total_seconds()
        dur = dur.where(dur >= 0, np.nan)
        out['duration_seconds'] = dur
        out['duration_is_real'] = dur.notna()
    else:
        out['duration_seconds'] = np.nan
        out['duration_is_real'] = False
        diag['notes'].append("No se encontró duración real ni par open_time/close_time; arbitraje <15s quedará deshabilitado.")

    out = out[OUTPUT_COLUMNS].sort_values('time').reset_index(drop=True)
    diag['parsed_rows'] = len(out)
    diag['rows_dropped'] = max(0, diag['raw_rows'] - diag['parsed_rows'])
    return (out, diag) if return_diagnostics else out


def _find_header_row(raw_df: pd.DataFrame, max_scan: int = 30) -> int | None:
    """Locate the real header row in shifted reports (e.g. MT5 XLSX starts around row 6)."""
    for idx in range(min(max_scan, len(raw_df))):
        row_vals = [str(v).strip().lower() for v in raw_df.iloc[idx].values if pd.notna(v)]
        if len(row_vals) < 3:
            continue
        roles = {_match_column_role(v) for v in row_vals}
        roles.discard(None)
        has_profit = ('profit_raw' in roles or 'net_profit' in roles)
        has_time_or_sym = any(r in roles for r in ('open_time', 'close_time', 'time_generic', 'symbol', 'volume'))
        if has_profit and has_time_or_sym:
            return idx
    return None


def _pick_best_trade_table(candidates: list[pd.DataFrame]) -> tuple[pd.DataFrame, dict]:
    """
    Choose the single best trade table (e.g., MT5 'Positions' instead of concatenating
    Positions + Orders + Deals + Summary which duplicates trades and volume).
    """
    best_df = _empty_normalized_df()
    best_diag = {'raw_rows': 0, 'parsed_rows': 0, 'rows_dropped': 0, 'mapped_columns': {}, 'notes': []}
    best_score = -1

    for cand in candidates:
        if cand is None or cand.empty or len(cand.columns) < 3:
            continue
        parsed, diag = normalize_trade_dataframe(cand, return_diagnostics=True)
        if parsed.empty:
            continue
        score = len(parsed)
        # Prefer tables with both symbol and profit + open/close times
        if 'symbol' in diag['mapped_columns']:
            score += 10
        if 'open_time' in diag['mapped_columns'] and 'close_time' in diag['mapped_columns']:
            score += 15
        if score > best_score:
            best_score = score
            best_df = parsed
            best_diag = diag

    return best_df, best_diag


def universal_csv_reader(f_obj, return_diagnostics: bool = False):
    raw = f_obj.read() if hasattr(f_obj, 'read') else f_obj
    if hasattr(f_obj, 'seek'):
        f_obj.seek(0)
    text = decode_bytes_smart(raw) if isinstance(raw, (bytes, bytearray)) else str(raw)
    sample = text[:4096]
    counts = {',': sample.count(','), ';': sample.count(';'), '\t': sample.count('\t')}
    sep = max(counts, key=counts.get)
    if counts[sep] == 0:
        sep = ','

    df = pd.read_csv(io.StringIO(text), sep=sep, on_bad_lines='skip')
    # Check if header row is shifted inside CSV
    if _match_column_role(' '.join(df.columns.astype(str))) is None and _find_header_row(df) is not None:
        raw_df = pd.read_csv(io.StringIO(text), sep=sep, header=None, on_bad_lines='skip')
        hdr = _find_header_row(raw_df)
        if hdr is not None:
            data = raw_df.iloc[hdr + 1:].copy()
            data.columns = _deduplicate_raw_headers(raw_df.iloc[hdr].values)
            df = data.reset_index(drop=True)
    return normalize_trade_dataframe(df, return_diagnostics=return_diagnostics)


def parse_pdf_trades(file_bytes: bytes, return_diagnostics: bool = False):
    tables = []
    notes = []
    try:
        import pdfplumber
    except ImportError:
        notes.append("La librería opcional 'pdfplumber' no está instalada. Instala pdfplumber para leer reportes en PDF o sube CSV/HTML/XLSX/XML.")
        diag = {'raw_rows': 0, 'parsed_rows': 0, 'rows_dropped': 0, 'mapped_columns': {}, 'notes': notes}
        return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                for table in (page.extract_tables() or []):
                    if table and len(table) > 1:
                        headers = _deduplicate_raw_headers(table[0])
                        hs = ' '.join(h.lower() for h in headers)
                        if any(k in hs for k in ('profit', 'pnl', 'net', 'beneficio', 'time', 'date', 'fecha', 'symbol')):
                            tables.append(pd.DataFrame(table[1:], columns=headers))
        if tables:
            combined = pd.concat(tables, ignore_index=True)
            return normalize_trade_dataframe(combined, return_diagnostics=return_diagnostics)
        notes.append("No se encontraron tablas de operaciones en el PDF.")
    except Exception as e:
        notes.append(f"Error leyendo PDF: {e}")
    diag = {'raw_rows': 0, 'parsed_rows': 0, 'rows_dropped': 0, 'mapped_columns': {}, 'notes': notes}
    return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()


def parse_excel_trades(file_obj, return_diagnostics: bool = False):
    candidates = []
    notes = []
    try:
        raw_bytes = file_obj.read() if hasattr(file_obj, 'read') else file_obj
        xls = pd.ExcelFile(io.BytesIO(raw_bytes) if isinstance(raw_bytes, (bytes, bytearray)) else file_obj)
        for sheet in xls.sheet_names:
            raw_df = pd.read_excel(xls, sheet_name=sheet, header=None)
            if raw_df.empty:
                continue
            hdr = _find_header_row(raw_df)
            if hdr is not None:
                data = raw_df.iloc[hdr + 1:].copy()
                data.columns = _deduplicate_raw_headers(raw_df.iloc[hdr].values)
                candidates.append(data.reset_index(drop=True))
            else:
                df_default = pd.read_excel(xls, sheet_name=sheet)
                candidates.append(df_default)
        best_df, best_diag = _pick_best_trade_table(candidates)
        if not best_df.empty:
            return (best_df, best_diag) if return_diagnostics else best_df
        notes.append("No se detectó tabla válida de operaciones en el archivo Excel.")
    except Exception as e:
        notes.append(f"Error leyendo Excel: {e}")
    diag = {'raw_rows': 0, 'parsed_rows': 0, 'rows_dropped': 0, 'mapped_columns': {}, 'notes': notes}
    return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()


def parse_html_trades(file_obj, return_diagnostics: bool = False):
    notes = []
    try:
        content = file_obj.read() if hasattr(file_obj, 'read') else file_obj
        text = decode_bytes_smart(content) if isinstance(content, (bytes, bytearray)) else str(content)
        raw_tables = pd.read_html(io.StringIO(text))
        candidates = []
        for tbl in raw_tables:
            if tbl.empty or len(tbl.columns) < 3:
                continue
            # Check if header row is inside table body (classic MT4/MT5 single giant HTML table)
            hdr = _find_header_row(tbl, max_scan=30)
            if hdr is not None:
                # Verify if columns themselves already form a valid header
                col_roles = {_match_column_role(str(c)) for c in tbl.columns}
                col_roles.discard(None)
                if 'profit_raw' in col_roles or 'net_profit' in col_roles:
                    candidates.append(tbl)
                else:
                    data = tbl.iloc[hdr + 1:].copy()
                    data.columns = _deduplicate_raw_headers(tbl.iloc[hdr].values)
                    candidates.append(data.reset_index(drop=True))
            else:
                candidates.append(tbl)

        best_df, best_diag = _pick_best_trade_table(candidates)
        if not best_df.empty:
            return (best_df, best_diag) if return_diagnostics else best_df
        notes.append("No se detectó tabla de operaciones válida en el HTML (verificar que sea el reporte de posiciones cerradas).")
    except Exception as e:
        notes.append(f"Error leyendo HTML: {e}")
    diag = {'raw_rows': 0, 'parsed_rows': 0, 'rows_dropped': 0, 'mapped_columns': {}, 'notes': notes}
    return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()


def parse_xml_trades(file_bytes: bytes, return_diagnostics: bool = False):
    """Parse MetaTrader SpreadsheetML (.xml) workbooks."""
    notes = []
    candidates = []
    try:
        text = decode_bytes_smart(file_bytes)
        root = ET.fromstring(text)
        ns = {'ss': 'urn:schemas-microsoft-com:office:spreadsheet'}
        worksheets = root.findall('.//ss:Worksheet', ns) or root.findall('.//{*}Worksheet')
        for ws in worksheets:
            rows = []
            for row in ws.findall('.//{*}Row'):
                vals = []
                for cell in row.findall('{*}Cell'):
                    data_el = cell.find('{*}Data')
                    vals.append(data_el.text if data_el is not None else '')
                if any(str(v).strip() for v in vals):
                    rows.append(vals)
            if not rows:
                continue
            max_cols = max(len(r) for r in rows)
            padded = [r + [''] * (max_cols - len(r)) for r in rows]
            raw_df = pd.DataFrame(padded)
            hdr = _find_header_row(raw_df, max_scan=30)
            if hdr is not None:
                data = raw_df.iloc[hdr + 1:].copy()
                data.columns = _deduplicate_raw_headers(raw_df.iloc[hdr].values)
                candidates.append(data.reset_index(drop=True))
        best_df, best_diag = _pick_best_trade_table(candidates)
        if not best_df.empty:
            return (best_df, best_diag) if return_diagnostics else best_df
        notes.append("No se encontraron operaciones válidas en el XML SpreadsheetML.")
    except Exception as e:
        notes.append(f"Error leyendo XML: {e}")
    diag = {'raw_rows': 0, 'parsed_rows': 0, 'rows_dropped': 0, 'mapped_columns': {}, 'notes': notes}
    return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()


def load_multi_format_trades(uploaded_files, return_diagnostics: bool = False):
    if uploaded_files is None:
        empty_diag = {'files': [], 'raw_rows': 0, 'parsed_rows': 0, 'rows_dropped': 0, 'mapped_columns': {}, 'notes': []}
        return (_empty_normalized_df(), empty_diag) if return_diagnostics else _empty_normalized_df()

    if not isinstance(uploaded_files, list):
        uploaded_files = [uploaded_files]

    all_dfs = []
    combined_diag = {
        'files': [],
        'raw_rows': 0,
        'parsed_rows': 0,
        'rows_dropped': 0,
        'mapped_columns': {},
        'notes': [],
    }

    for file in uploaded_files:
        fn = getattr(file, 'name', 'archivo').lower()
        fb = file.read() if hasattr(file, 'read') else file
        if hasattr(file, 'seek'):
            file.seek(0)
        try:
            if fn.endswith('.pdf'):
                df, fdiag = parse_pdf_trades(fb, return_diagnostics=True)
            elif fn.endswith(('.xlsx', '.xls')):
                df, fdiag = parse_excel_trades(io.BytesIO(fb) if isinstance(fb, (bytes, bytearray)) else file, return_diagnostics=True)
            elif fn.endswith(('.html', '.htm')):
                df, fdiag = parse_html_trades(io.BytesIO(fb) if isinstance(fb, (bytes, bytearray)) else file, return_diagnostics=True)
            elif fn.endswith('.xml'):
                df, fdiag = parse_xml_trades(fb if isinstance(fb, (bytes, bytearray)) else str(fb).encode('utf-8'), return_diagnostics=True)
            else:
                df, fdiag = universal_csv_reader(io.BytesIO(fb) if isinstance(fb, (bytes, bytearray)) else file, return_diagnostics=True)

            combined_diag['files'].append({'name': getattr(file, 'name', 'archivo'), **fdiag})
            combined_diag['raw_rows'] += fdiag.get('raw_rows', 0)
            combined_diag['parsed_rows'] += fdiag.get('parsed_rows', 0)
            combined_diag['rows_dropped'] += fdiag.get('rows_dropped', 0)
            for k, v in fdiag.get('mapped_columns', {}).items():
                combined_diag['mapped_columns'].setdefault(k, v)
            for n in fdiag.get('notes', []):
                combined_diag['notes'].append(f"[{getattr(file, 'name', 'archivo')}] {n}")

            if not df.empty:
                all_dfs.append(df)
        except Exception as e:
            combined_diag['notes'].append(f"[{getattr(file, 'name', 'archivo')}] Error inesperado: {e}")

    if all_dfs:
        cdf = pd.concat(all_dfs, ignore_index=True)
        if 'time' in cdf.columns:
            cdf = cdf.sort_values('time').reset_index(drop=True)
        return (cdf, combined_diag) if return_diagnostics else cdf
    return (_empty_normalized_df(), combined_diag) if return_diagnostics else _empty_normalized_df()


def read_raw_table_for_mapping(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """
    Read the raw table of a CSV/XLSX/HTML/XML upload without dropping columns,
    so the user can manually assign Profit, Date, Symbol, and Volume when auto-detection fails.
    """
    fn = str(filename or '').lower()
    if not file_bytes:
        return pd.DataFrame()
    try:
        if fn.endswith(('.xlsx', '.xls')):
            xls = pd.ExcelFile(io.BytesIO(file_bytes))
            for sheet in xls.sheet_names:
                raw_df = pd.read_excel(xls, sheet_name=sheet, header=None)
                if raw_df.empty:
                    continue
                hdr = _find_header_row(raw_df, max_scan=30)
                if hdr is not None:
                    df = raw_df.iloc[hdr + 1:].copy()
                    df.columns = _deduplicate_raw_headers(raw_df.iloc[hdr].values)
                    return df.reset_index(drop=True)
                return pd.read_excel(xls, sheet_name=sheet)
            return pd.DataFrame()
        if fn.endswith(('.html', '.htm')):
            text = decode_bytes_smart(file_bytes)
            tables = [t for t in pd.read_html(io.StringIO(text)) if not t.empty and len(t.columns) >= 2]
            if not tables:
                return pd.DataFrame()
            best = max(tables, key=lambda t: len(t))
            hdr = _find_header_row(best, max_scan=30)
            if hdr is not None and all(_match_column_role(str(c)) is None for c in best.columns):
                df = best.iloc[hdr + 1:].copy()
                df.columns = _deduplicate_raw_headers(best.iloc[hdr].values)
                return df.reset_index(drop=True)
            best.columns = _deduplicate_raw_headers(best.columns)
            return best.reset_index(drop=True)
        # Default: CSV / TSV / TXT
        text = decode_bytes_smart(file_bytes)
        sample = text[:4096]
        counts = {',': sample.count(','), ';': sample.count(';'), '\t': sample.count('\t')}
        sep = max(counts, key=counts.get)
        if counts[sep] == 0:
            sep = ','
        df = pd.read_csv(io.StringIO(text), sep=sep, on_bad_lines='skip')
        df.columns = _deduplicate_raw_headers(df.columns)
        return df.reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


def apply_manual_mapping(raw_df: pd.DataFrame, column_map: dict, return_diagnostics: bool = True):
    """
    Build a canonical normalized DataFrame directly from user-selected column names.
    column_map keys: 'profit' (required), 'time', 'symbol', 'volume', 'type'.
    """
    diag = {
        'raw_rows': 0 if raw_df is None else len(raw_df),
        'parsed_rows': 0,
        'rows_dropped': 0,
        'mapped_columns': {},
        'notes': ['Mapeo manual aplicado por el usuario.'],
    }
    if raw_df is None or raw_df.empty:
        return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()

    profit_col = column_map.get('profit')
    if not profit_col or profit_col not in raw_df.columns:
        diag['notes'].append('Debes seleccionar una columna válida para Profit/PnL.')
        return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()

    work = raw_df.copy()
    p_vals = work[profit_col].apply(parse_money_value)
    valid_mask = p_vals.notna()
    dropped = int((~valid_mask).sum())
    work = work[valid_mask].copy()
    p_vals = p_vals[valid_mask]

    if work.empty:
        diag['rows_dropped'] = diag['raw_rows']
        diag['notes'].append('La columna Profit seleccionada no contiene valores numéricos válidos.')
        return (_empty_normalized_df(), diag) if return_diagnostics else _empty_normalized_df()

    out = pd.DataFrame(index=work.index)
    out['ticket'] = pd.Series(np.arange(100000, 100000 + len(work)), index=work.index).astype('Int64')
    out['profit'] = p_vals
    diag['mapped_columns']['profit_raw'] = profit_col

    sym_col = column_map.get('symbol')
    if sym_col and sym_col in work.columns:
        out['symbol'] = work[sym_col].astype(str).str.strip().replace({'nan': '', 'None': ''})
        diag['mapped_columns']['symbol'] = sym_col
    else:
        out['symbol'] = ''

    vol_col = column_map.get('volume')
    if vol_col and vol_col in work.columns:
        out['volume'] = work[vol_col].apply(parse_money_value)
        diag['mapped_columns']['volume'] = vol_col
    else:
        out['volume'] = np.nan

    type_col = column_map.get('type')
    if type_col and type_col in work.columns:
        ts = work[type_col].astype(str).str.lower().str.strip()
        out['type'] = ts.map(lambda x: 'sell' if x in ('sell', 's', 'short') else ('buy' if x in ('buy', 'b', 'long') else 'unknown'))
        diag['mapped_columns']['type'] = type_col
    else:
        out['type'] = 'unknown'

    time_col = column_map.get('time')
    if time_col and time_col in work.columns:
        ts_parsed = work[time_col].apply(parse_timestamp_smart)
        if ts_parsed.notna().any():
            good_t = ts_parsed.notna()
            dropped += int((~good_t).sum())
            out = out[good_t].copy()
            ts_parsed = ts_parsed[good_t]
            out['time'] = ts_parsed
            out['open_time'] = pd.NaT
            out['close_time'] = ts_parsed
            diag['mapped_columns']['time'] = time_col
        else:
            out['time'] = pd.date_range(start='2025-01-01', periods=len(out), freq='h')
            out['open_time'] = pd.NaT
            out['close_time'] = pd.NaT
            diag['notes'].append('No se pudieron interpretar fechas; se usó secuencia horaria sintética.')
    else:
        out['time'] = pd.date_range(start='2025-01-01', periods=len(out), freq='h')
        out['open_time'] = pd.NaT
        out['close_time'] = pd.NaT

    out['open_price'] = np.nan
    out['close_price'] = np.nan
    out['duration_seconds'] = np.nan
    out['duration_is_real'] = False

    out = out[OUTPUT_COLUMNS].sort_values('time').reset_index(drop=True)
    diag['parsed_rows'] = len(out)
    diag['rows_dropped'] = dropped
    return (out, diag) if return_diagnostics else out
