import io
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from auth_portal import enforce_auth_gate
from src.analytics import (
    build_printable_html_report,
    compare_presets,
    compute_performance_breakdowns,
    scale_trades,
)
from src.mascot_guide import render_mascot_card
from src.prop_rules_engine import audit_account
from src.sample_data import (
    apply_manual_mapping,
    generate_sample_profile,
    load_multi_format_trades,
    read_raw_table_for_mapping,
)
from src.toxicity_detector import detect_toxicity


PRESETS = {
    "Personalizado": None,
    "FTMO 100k 2-Step": {
        "initial_balance": 100000,
        "profit_target_pct": 10.0,
        "daily_dd_limit_pct": 5.0,
        "max_dd_limit_pct": 10.0,
        "dd_type": "Estático",
        "trailing_lock_at_initial": True,
        "trailing_lock_buffer": 0.0,
        "daily_dd_mode": "start_equity",
        "daily_dd_basis": "initial_balance",
        "consistency_limit_pct": 0.0,
        "min_trading_days": 4,
    },
    "FundedNext Stellar 1-Step": {
        "initial_balance": 100000,
        "profit_target_pct": 10.0,
        "daily_dd_limit_pct": 3.0,
        "max_dd_limit_pct": 6.0,
        "dd_type": "Estático",
        "trailing_lock_at_initial": True,
        "trailing_lock_buffer": 0.0,
        "daily_dd_mode": "start_equity",
        "daily_dd_basis": "initial_balance",
        "consistency_limit_pct": 0.0,
        "min_trading_days": 2,
    },
    "Topstep 50k Combine": {
        "initial_balance": 50000,
        "profit_target_pct": 6.0,
        "daily_dd_limit_pct": 2.0,
        "max_dd_limit_pct": 4.0,
        "dd_type": "Trailing EOD",
        "trailing_lock_at_initial": True,
        "trailing_lock_buffer": 0.0,
        "daily_dd_mode": "start_equity",
        "daily_dd_basis": "initial_balance",
        "consistency_limit_pct": 50.0,
        "min_trading_days": 2,
    },
    "Apex 50k": {
        "initial_balance": 50000,
        "profit_target_pct": 6.0,
        "daily_dd_limit_pct": 0.0,
        "max_dd_limit_pct": 5.0,
        "dd_type": "Trailing Intradía",
        "trailing_lock_at_initial": True,
        "trailing_lock_buffer": 100.0,
        "daily_dd_mode": "start_equity",
        "daily_dd_basis": "initial_balance",
        "consistency_limit_pct": 30.0,
        "min_trading_days": 0,
    },
}

DD_TYPES = ["Estático", "Trailing EOD", "Trailing Intradía"]
MARKET_MODES = ["Forex / CFD", "Futuros (CME)"]


def _init_sidebar_state():
    defaults = {
        "preset_selector": "FTMO 100k 2-Step",
        "cfg_market_mode": "Forex / CFD",
        "cfg_risk_scale": 1.0,
        "cfg_balance": 100000,
        "cfg_dd_type": "Estático",
        "cfg_profit_target": 10.0,
        "cfg_daily_dd": 5.0,
        "cfg_max_dd": 10.0,
        "cfg_lock_in": True,
        "cfg_lock_buffer": 0.0,
        "cfg_consistency": 0.0,
        "cfg_min_days": 4,
        "cfg_daily_dd_mode": "start_equity",
        "cfg_daily_dd_basis": "initial_balance",
        "upload_nonce": 0,
        "manual_trades_df": None,
        "manual_trades_diag": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _apply_preset_callback():
    preset_name = st.session_state.get("preset_selector", "Personalizado")
    cfg = PRESETS.get(preset_name)
    if not cfg:
        return
    st.session_state["cfg_balance"] = int(cfg["initial_balance"])
    st.session_state["cfg_dd_type"] = cfg["dd_type"]
    st.session_state["cfg_profit_target"] = float(cfg["profit_target_pct"])
    st.session_state["cfg_daily_dd"] = float(cfg["daily_dd_limit_pct"])
    st.session_state["cfg_max_dd"] = float(cfg["max_dd_limit_pct"])
    st.session_state["cfg_lock_in"] = bool(cfg["trailing_lock_at_initial"])
    st.session_state["cfg_lock_buffer"] = float(cfg["trailing_lock_buffer"])
    st.session_state["cfg_consistency"] = float(cfg["consistency_limit_pct"])
    st.session_state["cfg_min_days"] = int(cfg["min_trading_days"])
    st.session_state["cfg_daily_dd_mode"] = cfg["daily_dd_mode"]
    st.session_state["cfg_daily_dd_basis"] = cfg["daily_dd_basis"]
    if "Topstep" in preset_name or "Apex" in preset_name:
        st.session_state["cfg_market_mode"] = "Futuros (CME)"
    else:
        st.session_state["cfg_market_mode"] = "Forex / CFD"


def _reset_session():
    st.session_state["upload_nonce"] = st.session_state.get("upload_nonce", 0) + 1
    st.session_state["manual_trades_df"] = None
    st.session_state["manual_trades_diag"] = None
    st.session_state["texto_reglas_manual"] = ""
    st.session_state["cfg_risk_scale"] = 1.0
    st.session_state["preset_selector"] = "FTMO 100k 2-Step"
    _apply_preset_callback()
    st.rerun()


@st.cache_data(show_spinner=False)
def _extract_pdf_text(file_bytes: bytes) -> str:
    try:
        import pdfplumber
    except ImportError as exc:
        raise RuntimeError(
            "La librería opcional 'pdfplumber' no está instalada. Pega el texto de las reglas o sube un archivo .txt."
        ) from exc
    extracted = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                extracted.append(page_text)
    return "\n".join(extracted)


def _parse_rules_from_text(text: str) -> dict:
    """Extract prop firm rules cleanly with properly escaped single-backslash regexes."""
    low = (text or "").lower()
    detected = {}

    cap_match = re.search(r'capital\s*(?:de|inicial)?\s*\$?\s*([\d,\.]+)', low)
    if cap_match:
        try:
            detected["initial_balance"] = float(cap_match.group(1).replace(",", ""))
        except ValueError:
            pass

    target_match = re.search(r'(?:objetivo|profit\s*target|meta|target)\s*(?:de\s*ganancia)?\s*([\d,\.]+)\s*%?', low)
    if target_match:
        try:
            detected["profit_target_pct"] = float(target_match.group(1).replace(",", ""))
        except ValueError:
            pass

    d_dd_match = re.search(r'(?:diaria|daily|diario)\s*(?:dd|drawdown|perdida|pérdida)?\s*([\d,\.]+)\s*%?', low)
    if d_dd_match:
        try:
            detected["daily_dd_limit_pct"] = float(d_dd_match.group(1).replace(",", ""))
        except ValueError:
            pass

    m_dd_match = re.search(r'(?:maxima|máxima|max)\s*(?:dd|drawdown|perdida|pérdida)?\s*([\d,\.]+)\s*%?', low)
    if m_dd_match:
        try:
            detected["max_dd_limit_pct"] = float(m_dd_match.group(1).replace(",", ""))
        except ValueError:
            pass

    m_days_match = re.search(r'(?:dias|días)\s*(?:minimos|mínimos|min)?\s*(\d+)', low)
    if m_days_match:
        try:
            detected["min_trading_days"] = int(m_days_match.group(1))
        except ValueError:
            pass

    if "sin consistencia" in low or "consistency 0" in low or "consistencia 0" in low:
        detected["consistency_limit_pct"] = 0.0
    else:
        cons_match = re.search(r'consistencia\s*([\d,\.]+)\s*%?', low)
        if cons_match:
            try:
                detected["consistency_limit_pct"] = float(cons_match.group(1).replace(",", ""))
            except ValueError:
                pass

    if "trailing eod" in low or "end of day" in low or "fin de dia" in low or "fin de día" in low:
        detected["dd_type"] = "Trailing EOD"
    elif "trailing intrad" in low or "intraday trailing" in low:
        detected["dd_type"] = "Trailing Intradía"
    elif "estatico" in low or "estático" in low or "static" in low:
        detected["dd_type"] = "Estático"

    return detected


st.set_page_config(
    page_title="🛡️ Prop-Firm Auditor | Simulador Pre-Fondeo para Traders",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

enforce_auth_gate(
    "Prop-Firm Auditor | Simulador Pre-Fondeo",
    "Audita tu historial real (MT4/MT5, cTrader, NinjaTrader, Tradovate, TradeLocker o CSV) y verifica si aprobarías tu examen de fondeo antes de pagarlo.",
    Path(__file__).parent,
)

_init_sidebar_state()

st.markdown("""
<style>
    .main-header { font-size: 2.1rem; font-weight: 800; color: #1E3A8A; margin-bottom: 0.1rem; }
    .sub-header { font-size: 1.05rem; color: #4B5563; margin-bottom: 1.2rem; }
    .status-apto { background-color: #DEF7EC; color: #03543F; padding: 0.9rem; border-radius: 0.5rem; font-weight: 700; font-size: 1.2rem; text-align: center; border: 1px solid #84E1BC; }
    .status-warning { background-color: #FEF08A; color: #713F12; padding: 0.9rem; border-radius: 0.5rem; font-weight: 700; font-size: 1.2rem; text-align: center; border: 1px solid #FDE047; }
    .status-rejected { background-color: #FDE8E8; color: #9B1C1C; padding: 0.9rem; border-radius: 0.5rem; font-weight: 700; font-size: 1.2rem; text-align: center; border: 1px solid #F8B4B4; }
</style>
""", unsafe_allow_html=True)

# --- Sidebar Controls ---
st.sidebar.markdown("### 🏆 Preset de Firma Real")
selected_preset = st.sidebar.selectbox(
    "Elige las reglas de tu examen",
    options=list(PRESETS.keys()),
    key="preset_selector",
    on_change=_apply_preset_callback,
    help="Autocompleta objetivo de ganancia, drawdowns, tipo de trailing, lock-in, consistencia y días mínimos.",
)

market_mode = st.sidebar.radio(
    "Mercado del Historial (Calibración LSDI)",
    options=MARKET_MODES,
    horizontal=True,
    key="cfg_market_mode",
    help="Define los multiplicadores de contrato reales: Forex/CFD (1× índice, $100k/lote FX) vs. Futuros CME (NQ $20, MNQ $2, ES $50, MES $5, GC 100 oz).",
)

st.sidebar.markdown("### 🎚️ Simulador de Riesgo / Lotaje")
risk_scale = st.sidebar.slider(
    "Multiplicador de Lotaje / Riesgo",
    min_value=0.25,
    max_value=2.00,
    step=0.05,
    key="cfg_risk_scale",
    help="Escala ganancias, pérdidas y volumen en vivo para probar: ¿qué pasa si bajo mi lotaje a 0.5× o lo subo a 1.5×?",
)

st.sidebar.markdown("### ⚙️ Parámetros de la Cuenta")
initial_balance = st.sidebar.number_input("Capital de Cuenta ($)", min_value=1000, max_value=1000000, step=1000, key="cfg_balance")
dd_type = st.sidebar.selectbox("Tipo de Drawdown Máximo", DD_TYPES, key="cfg_dd_type")
profit_target_pct = st.sidebar.slider("Objetivo de Ganancia (%) (0 = Solo supervivencia)", min_value=0.0, max_value=25.0, step=0.5, key="cfg_profit_target")
daily_dd_limit = st.sidebar.slider("Límite Drawdown Diario (%) (0 = Sin regla)", min_value=0.0, max_value=10.0, step=0.5, key="cfg_daily_dd")
max_dd_limit = st.sidebar.slider("Límite Drawdown Máximo (%)", min_value=1.0, max_value=20.0, step=0.5, key="cfg_max_dd")

trailing_lock_at_initial = st.sidebar.checkbox(
    "Congelar Trailing al alcanzar Balance Inicial (Lock-in)",
    key="cfg_lock_in",
    disabled=(dd_type == "Estático"),
)
trailing_lock_buffer = st.sidebar.number_input(
    "Colchón extra de Lock-in ($)",
    min_value=0.0,
    max_value=5000.0,
    step=100.0,
    key="cfg_lock_buffer",
    disabled=(dd_type == "Estático" or not trailing_lock_at_initial),
    help="Ej.: Apex congela el trailing en Balance Inicial + $100.",
)
consistency_limit = st.sidebar.slider("Límite de Consistencia (%) (0 = Sin regla)", min_value=0.0, max_value=80.0, step=5.0, key="cfg_consistency")
min_trading_days_sidebar = st.sidebar.number_input("Días Mínimos Operados (0 = Sin mínimo)", min_value=0, max_value=60, key="cfg_min_days")
a_book_cost = st.sidebar.number_input(
    "Costo Real de Ejecución / Slippage (bps)",
    min_value=0.0,
    max_value=10.0,
    value=2.0,
    step=0.5,
    help="Fricción real estimada (spread + deslizamiento en basis points) en cuenta financiada en vivo. 10 bps = 0.10% del nocional.",
)

st.sidebar.markdown("---")
if st.sidebar.button("🧹 Limpiar Sesión / Reiniciar", use_container_width=True, key="btn_reset_session"):
    _reset_session()

# --- Header ---
st.markdown('<div class="main-header">🛡️ Prop-Firm Auditor | Simulador Pre-Fondeo</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Sube tu historial real antes de pagar un examen y descubre si aprobarías, en qué firma te iría mejor y con qué lotaje óptimo.</div>', unsafe_allow_html=True)

render_mascot_card(
    "guia_inicio",
    "¡Hola, trader! Hagamos una prueba antes de pagar tu examen",
    "Elige tu mercado (Forex/CFD o Futuros CME) y preset en la barra izquierda. Luego sube tu historial o usa un perfil Demo, y prueba el slider de lotaje para optimizar tu riesgo.",
)

with st.expander("📘 Guía Rápida: Cómo Auditar tu Historial en 3 Pasos", expanded=False):
    st.markdown("""
    1. **Configura tu Mercado y Firma (Barra Lateral):** elige **Forex / CFD** o **Futuros (CME)** y un preset real (**FTMO**, **FundedNext**, **Topstep**, **Apex**).
    2. **Sube tu Historial Real:** soporta **HTML/XLSX/XML de MT4/MT5**, **CSV de NinjaTrader/Tradovate/cTrader/TradeLocker** y **PDF**. Si algún CSV inusual no se detecta solo, podrás asignar manualmente las columnas.
    3. **Optimiza y Compara:** mueve el **Multiplicador de Lotaje (0.25× – 2.0×)**, revisa la pestaña **Comparativa Multi-Firma**, el **Desglose Visual** por activo/hora/día y descarga tu **Informe HTML imprimible**.
    """)

# --- Rules PDF / Text override (shared across tabs) ---
with st.expander("📋 Cargar Reglas desde PDF o Texto (Opcional — Sobrescribe solo los valores detectados)", expanded=False):
    reglas_pdf = st.file_uploader(
        "Sube el PDF o TXT con las reglas de tu cuenta (máx. 1000 MB)",
        type=["pdf", "txt"],
        key=f"uploader_reglas_pdf_{st.session_state['upload_nonce']}",
    )
    reglas_texto = st.text_area(
        "O escribe / pega aquí las reglas:",
        placeholder="Ej. Capital 50000, objetivo 6%, perdida diaria 2%, perdida maxima 4%, trailing EOD, dias minimos 2, consistencia 50%",
        key="texto_reglas_manual",
    )

active_balance = float(initial_balance)
active_profit_target = float(profit_target_pct)
active_daily_dd = float(daily_dd_limit)
active_max_dd = float(max_dd_limit)
active_dd_type = dd_type
active_min_days = int(min_trading_days_sidebar)
active_consistency = float(consistency_limit)
active_daily_dd_mode = st.session_state.get("cfg_daily_dd_mode", "start_equity")
active_daily_dd_basis = st.session_state.get("cfg_daily_dd_basis", "initial_balance")

has_rule_input = bool(reglas_pdf) or bool((reglas_texto or "").strip())
if has_rule_input:
    pdf_text = ""
    if reglas_pdf is not None:
        try:
            raw_bytes = reglas_pdf.getvalue()
            if reglas_pdf.name.lower().endswith(".txt"):
                pdf_text = raw_bytes.decode("utf-8", errors="ignore")
            else:
                pdf_text = _extract_pdf_text(raw_bytes)
        except Exception as e:
            st.warning(f"No se pudo extraer texto del archivo de reglas: {e}")

    detected = _parse_rules_from_text(pdf_text + "\n" + (reglas_texto or ""))
    if detected:
        active_balance = detected.get("initial_balance", active_balance)
        active_profit_target = detected.get("profit_target_pct", active_profit_target)
        active_daily_dd = detected.get("daily_dd_limit_pct", active_daily_dd)
        active_max_dd = detected.get("max_dd_limit_pct", active_max_dd)
        active_dd_type = detected.get("dd_type", active_dd_type)
        active_min_days = detected.get("min_trading_days", active_min_days)
        active_consistency = detected.get("consistency_limit_pct", active_consistency)
        resumen_det = ", ".join(f"**{k}**: `{v}`" for k, v in detected.items())
        st.success(f"📋 Reglas detectadas automáticamente ({len(detected)} campos): {resumen_det}")
    else:
        st.warning("⚠️ No se detectó ninguna regla válida en el PDF/texto subido. Se siguen usando los parámetros de la barra lateral.")

if active_dd_type == "Trailing Intradía":
    lock_msg = (
        f"con Lock-in en ${active_balance + trailing_lock_buffer:,.0f}."
        if trailing_lock_at_initial
        else "SIN Lock-in activo: el piso seguirá subiendo con cada nuevo máximo."
    )
    cat_note = f"Modo {market_mode} · El Trailing Intradía se mueve en cada operación {lock_msg}"
elif active_dd_type == "Trailing EOD":
    lock_msg = (
        f"y se congela (Lock-in) al llegar a ${active_balance + trailing_lock_buffer:,.0f}."
        if trailing_lock_at_initial
        else "sin congelamiento (Lock-in desactivado)."
    )
    cat_note = f"Modo {market_mode} · El Trailing EOD ajusta el piso solo al cierre de cada día {lock_msg}"
else:
    cat_note = f"Modo {market_mode} · Piso Estático en ${active_balance * (1 - active_max_dd / 100):,.0f} y DD diario desde inicio de cada día."

render_mascot_card("analizando", f"Revisando reglas de {selected_preset}", cat_note)

effective_rules_config = {
    "profit_target_pct": active_profit_target,
    "daily_dd_limit_pct": active_daily_dd,
    "max_dd_limit_pct": active_max_dd,
    "dd_type": active_dd_type,
    "trailing_lock_at_initial": trailing_lock_at_initial,
    "trailing_lock_buffer": trailing_lock_buffer,
    "daily_dd_mode": active_daily_dd_mode,
    "daily_dd_basis": active_daily_dd_basis,
    "consistency_limit_pct": active_consistency,
    "min_trading_days": active_min_days,
}

# --- Data Source Selector ---
data_source = st.selectbox(
    "Seleccionar Fuente de Historial",
    [
        "Demo: 1. Trader Sistemático Apto",
        "Demo: 2. Trader con Martingala Oculta",
        "Demo: 3. Trader con Phantom Alpha / Arbitraje de Latencia",
        "Subir Estados de Cuenta (CSV, HTML, XLSX, XML, PDF)",
    ],
)

base_trades_df = None
parser_diag = None
uploaded_files = None

if "Demo:" in data_source:
    profile_name = data_source.replace("Demo: ", "")
    base_trades_df = generate_sample_profile(profile_name)
    parser_diag = {
        "raw_rows": len(base_trades_df),
        "parsed_rows": len(base_trades_df),
        "rows_dropped": 0,
        "mapped_columns": {c: c for c in base_trades_df.columns},
        "notes": ["Perfil sintético de demostración con duración real y símbolos asignados."],
    }
    st.session_state["manual_trades_df"] = None
    st.session_state["manual_trades_diag"] = None
    st.info(f"Cargado perfil de demostración: **{profile_name}** ({len(base_trades_df)} operaciones).")
else:
    uploaded_files = st.file_uploader(
        "Sube uno o varios estados de cuenta (CSV, HTML MT4/MT5, XLSX/XLS, XML o PDF)",
        type=["csv", "pdf", "xlsx", "xls", "html", "htm", "xml"],
        accept_multiple_files=True,
        key=f"uploader_trades_{st.session_state['upload_nonce']}",
    )
    if uploaded_files:
        if st.session_state.get("manual_trades_df") is not None and not st.session_state["manual_trades_df"].empty:
            base_trades_df = st.session_state["manual_trades_df"]
            parser_diag = st.session_state.get("manual_trades_diag")
            st.success(f"Mapeo manual activo: **{len(base_trades_df)} operaciones válidas**.")
        else:
            try:
                base_trades_df, parser_diag = load_multi_format_trades(uploaded_files, return_diagnostics=True)
                if not base_trades_df.empty:
                    st.success(f"Archivos procesados: **{len(base_trades_df)} operaciones válidas** (descartadas: {parser_diag.get('rows_dropped', 0)}).")
                    mapped_keys = set(parser_diag.get("mapped_columns", {}).keys())
                    missing_helpful = [c for c in ("volume", "symbol") if c not in mapped_keys]
                    if missing_helpful:
                        render_mascot_card(
                            "ups_caida",
                            "¡Ups! Casi perfecto, pero faltan algunas columnas opcionales",
                            f"Leí {len(base_trades_df)} operaciones, pero no encontré {', '.join(missing_helpful)}. Puedes asignarlas abajo con el Mapeador Manual si existen en tu archivo.",
                        )
                else:
                    st.warning("No se pudieron extraer operaciones válidas automáticamente. Usa el Mapeador Manual de Columnas abajo para rescatar tu archivo.")
                    render_mascot_card(
                        "ups_caida",
                        "¡Ups! Me tropecé leyendo ese archivo",
                        "No encontré automáticamente las columnas de Profit/Fecha. ¡No pasa nada! Usa el Mapeador Manual aquí abajo para decirme cuál es cuál.",
                    )
            except Exception as e:
                st.error(f"Error procesando archivos: {e}")
                render_mascot_card(
                    "ups_caida",
                    "¡Ups! Algo raro traía ese reporte",
                    f"No pude terminar de abrir el archivo ({e}). Puedes intentar el Mapeador Manual o re-exportarlo en CSV.",
                )

        # Improvement 6: Manual Column Mapper when auto-detection fails or misses helpful columns
        show_mapper = (base_trades_df is None or base_trades_df.empty) or any(
            k not in (parser_diag or {}).get("mapped_columns", {}) for k in ("volume", "symbol")
        )
        if show_mapper and uploaded_files:
            first_f = uploaded_files[0]
            if not first_f.name.lower().endswith(".pdf"):
                with st.expander("🛠️ Mapeador Manual de Columnas (Rescata CSV/Excel/HTML Inusual)", expanded=(base_trades_df is None or base_trades_df.empty)):
                    raw_tbl = read_raw_table_for_mapping(first_f.getvalue(), first_f.name)
                    if not raw_tbl.empty:
                        cols_opts = ["(No usar)"] + [str(c) for c in raw_tbl.columns]
                        mc1, mc2, mc3, mc4, mc5 = st.columns(5)
                        sel_profit = mc1.selectbox("Columna Profit / PnL *", [str(c) for c in raw_tbl.columns], key="map_profit")
                        sel_time = mc2.selectbox("Columna Fecha / Hora", cols_opts, key="map_time")
                        sel_sym = mc3.selectbox("Columna Símbolo / Activo", cols_opts, key="map_sym")
                        sel_vol = mc4.selectbox("Columna Volumen / Lotes", cols_opts, key="map_vol")
                        sel_type = mc5.selectbox("Columna Dirección (Buy/Sell)", cols_opts, key="map_type")
                        if st.button("✅ Aplicar Mapeo Manual", type="primary", key="btn_apply_manual_map"):
                            cmap = {
                                "profit": sel_profit,
                                "time": None if sel_time == "(No usar)" else sel_time,
                                "symbol": None if sel_sym == "(No usar)" else sel_sym,
                                "volume": None if sel_vol == "(No usar)" else sel_vol,
                                "type": None if sel_type == "(No usar)" else sel_type,
                            }
                            m_df, m_diag = apply_manual_mapping(raw_tbl, cmap, return_diagnostics=True)
                            if not m_df.empty:
                                st.session_state["manual_trades_df"] = m_df
                                st.session_state["manual_trades_diag"] = m_diag
                                st.rerun()
                            else:
                                st.error("La columna Profit seleccionada no contiene números válidos.")
                    else:
                        st.caption("No se pudo leer una tabla tabular de este archivo para mapeo manual.")

if parser_diag is not None:
    with st.expander("🔍 Vista Previa de Operaciones & Diagnóstico del Parser", expanded=False):
        d1, d2, d3 = st.columns(3)
        d1.metric("Filas Brutas", parser_diag.get("raw_rows", 0))
        d2.metric("Operaciones Válidas", parser_diag.get("parsed_rows", 0))
        d3.metric("Filas Descartadas", parser_diag.get("rows_dropped", 0))
        if parser_diag.get("mapped_columns"):
            st.markdown("**Columnas Detectadas y Mapeadas:**")
            st.json(parser_diag["mapped_columns"])
        for note in parser_diag.get("notes", []):
            st.caption(f"ℹ️ {note}")
        if base_trades_df is not None and not base_trades_df.empty:
            st.markdown("**Primeras 20 operaciones normalizadas (escala 1.0×):**")
            st.dataframe(base_trades_df.head(20), use_container_width=True)

# --- Compute core results once (shared across tabs & HTML report) ---
trades_df = scale_trades(base_trades_df, risk_scale) if (base_trades_df is not None and not base_trades_df.empty) else None

tab1, tab2, tab3, tab4 = st.tabs([
    "🛡️ Auditoría Pre-Fondeo",
    "🏆 Comparativa Multi-Firma",
    "📊 Desglose Visual",
    "📘 Metodología & Glosario",
])

if trades_df is not None and not trades_df.empty:
    audit_res = audit_account(trades_df, effective_rules_config, initial_balance=active_balance)
    tox_res = detect_toxicity(
        trades_df,
        a_book_cost_bps=a_book_cost,
        initial_capital=active_balance,
        max_dd_limit_pct=active_max_dd,
        dd_type=active_dd_type,
        daily_dd_limit_pct=active_daily_dd,
        trailing_lock_at_initial=trailing_lock_at_initial,
        trailing_lock_buffer=trailing_lock_buffer,
        daily_dd_basis=active_daily_dd_basis,
        profit_target_pct=active_profit_target,
        market_mode=market_mode,
        n_simulations=1000,
    )
    comparison_df = compare_presets(
        trades_df,
        PRESETS,
        a_book_cost_bps=a_book_cost,
        market_mode=market_mode,
        n_simulations=400,
    )
    breakdowns = compute_performance_breakdowns(trades_df)

    metrics = audit_res["metrics"]
    tox_metrics = tox_res["metrics"]

    if audit_res["passed_all"] and tox_res["toxicity_score"] < 30.0:
        exec_status = "🟢 APTO PARA EXAMEN DE FONDEO"
        status_class = "status-apto"
    elif not audit_res["passed_all"] or tox_res["toxicity_score"] >= 70.0:
        exec_status = "🔴 RIESGO ALTO: ROMPERÍAS REGLAS / TOXICIDAD"
        status_class = "status-rejected"
    else:
        exec_status = "🟡 ZONA GRIS: REDUCIR RIESGO 50% ANTES DE PAGAR"
        status_class = "status-warning"

    with tab1:
        if abs(risk_scale - 1.0) > 1e-6:
            st.warning(f"🎚️ **Simulador Activo:** Estás viendo el escenario con lotaje escalado a **`{risk_scale:.2f}×`** respecto a tu historial real.")

        st.markdown(f'<div class="{status_class}">VEREDICTO PRE-FONDEO: {exec_status}</div>', unsafe_allow_html=True)

        if audit_res["passed_all"] and tox_res["toxicity_score"] < 30.0:
            render_mascot_card(
                "veredicto",
                "¡Excelente disciplina! Tu historial sobreviviría este examen",
                f"Cumpliste las reglas configuradas con riesgo controlado (ruina 30d: {tox_metrics['prob_ruin_30']:.1f}%). Sigue respetando tu plan de gestión.",
                passed=True,
            )
        elif not audit_res["passed_all"]:
            first_fail = audit_res["failures"][0] if audit_res["failures"] else "una regla del examen"
            render_mascot_card(
                "veredicto",
                "¡Mejor descubrirlo aquí que pagando otro examen!",
                f"Me puse el casco porque detecté un incumplimiento principal: {first_fail}. Prueba bajar el Multiplicador de Lotaje en la barra izquierda para ver dónde sobrevives.",
                passed=False,
            )
        else:
            render_mascot_card(
                "veredicto",
                "Aprobaste las reglas, pero conviene bajar un cambio",
                f"Sin incumplimientos duros, pero tu toxicidad ({tox_res['toxicity_score']:.1f}/100) o ruina 30d ({tox_metrics['prob_ruin_30']:.1f}%) está en zona amarilla. Prueba escalar el lote a 0.5×.",
                passed=False,
            )

        # KPI Strip (Row 1 + Monte Carlo Pass Probability Row 2)
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        m1.metric("Equity Final", f"${metrics['final_equity']:,.2f}", f"{metrics['profit_pct']:+.2f}%")
        m2.metric("Max Daily DD", f"{metrics['max_daily_dd_pct']:.2f}%", f"Límite: {active_daily_dd}%" if active_daily_dd > 0 else "Sin límite")
        m3.metric(f"Max {active_dd_type} DD", f"{metrics['max_dd_pct']:.2f}%", f"Límite: {active_max_dd}%")
        m4.metric("Score Toxicidad", f"{tox_res['toxicity_score']:.1f} / 100", "Forense")
        m5.metric("Índice LSDI", f"{tox_metrics['lsdi_pct']:.1f}%", f"{a_book_cost} bps · {market_mode}")
        m6.metric("Prob. Ruina (30d)", f"{tox_metrics['prob_ruin_30']:.1f}%", f"90d: {tox_metrics['prob_ruin_90']:.1f}%")

        mc1, mc2, mc3 = st.columns(3)
        p30 = tox_metrics.get("pass_prob_30")
        p90 = tox_metrics.get("pass_prob_90")
        mdays = tox_metrics.get("median_days_to_pass")
        mc1.metric("Prob. Aprobar Examen (30d)", f"{p30:.1f}%" if p30 is not None else "N/A", "21 días hábiles")
        mc2.metric("Prob. Aprobar Examen (90d)", f"{p90:.1f}%" if p90 is not None else "N/A", "63 días hábiles")
        mc3.metric("Mediana Días para Meta", f"{mdays:.0f} días" if mdays is not None else "N/A", "Solo trayectorias aprobadas")

        # Charts side by side: Equity Curve vs Limits + Monte Carlo P10/P50/P90 Fan
        ch1, ch2 = st.columns(2)
        with ch1:
            st.markdown("### 📈 Curva de Equidad vs Límites")
            eq_df = pd.DataFrame(audit_res["equity_curve"])
            if not eq_df.empty:
                eq_df["time"] = pd.to_datetime(eq_df["time"])
                eq_df = eq_df.sort_values("time").set_index("time")
                plot_df = pd.DataFrame({
                    "Equity": eq_df["equity"],
                    "Piso Drawdown": eq_df["dd_floor"],
                })
                colors = ["#2563EB", "#DC2626"]
                if active_profit_target > 0 and "profit_target" in eq_df.columns and eq_df["profit_target"].notna().any():
                    plot_df["Profit Target"] = eq_df["profit_target"]
                    colors.append("#16A34A")
                st.line_chart(plot_df, color=colors)
                st.caption("🔵 Equidad · 🔴 Piso dinámico DD · 🟢 Profit Target.")

        with ch2:
            st.markdown("### 🎲 Abanico Monte Carlo (P10 / P50 / P90)")
            mc_fan = tox_res.get("mc_fan", [])
            if mc_fan:
                fan_df = pd.DataFrame(mc_fan).set_index("day")
                fan_plot = pd.DataFrame({
                    "P10 (Pesimista)": fan_df["p10"],
                    "P50 (Mediana)": fan_df["p50"],
                    "P90 (Optimista)": fan_df["p90"],
                    "Piso DD Ref": fan_df["dd_floor_ref"],
                })
                f_colors = ["#F97316", "#2563EB", "#10B981", "#DC2626"]
                if fan_df["target_ref"].notna().any():
                    fan_plot["Meta Target"] = fan_df["target_ref"]
                    f_colors.append("#16A34A")
                st.line_chart(fan_plot, color=f_colors)
                st.caption("Proyección de 1,000 trayectorias (63 días hábiles) con tu capital, reglas y costo A-Book.")
            else:
                st.info("Se necesitan al menos 5 operaciones para proyectar el abanico Monte Carlo.")

        col_res1, col_res2 = st.columns(2)
        with col_res1:
            st.markdown("#### 📋 Desglose de Reglas del Examen")
            daily_label = "Desactivada" if active_daily_dd <= 0.0 else f"{active_daily_dd}%"
            st.write(f"- **Drawdown Diario ({daily_label}):** {'✅ Aprobado' if metrics['daily_dd_passed'] else '❌ Incumplido'} (Máx: {metrics['max_daily_dd_pct']:.2f}%)")
            lock_note = " · 🔒 Lock-in activado" if metrics.get("trailing_locked") else ""
            st.write(f"- **Drawdown Máximo ({active_max_dd}% — {active_dd_type}):** {'✅ Aprobado' if metrics['max_dd_passed'] else '❌ Incumplido'} (Piso final: `${metrics['final_dd_floor']:,.2f}`{lock_note})")
            if active_profit_target > 0.0:
                st.write(f"- **Profit Target ({active_profit_target}%):** {'✅ Alcanzado' if metrics['profit_target_passed'] else '❌ Pendiente'} (Actual: {metrics['profit_pct']:.2f}%)")
            else:
                st.write("- **Profit Target:** Desactivado")
            consistency_label = "Desactivada" if active_consistency <= 0.0 else f"{active_consistency}%"
            st.write(f"- **Regla de Consistencia ({consistency_label}):** {'✅ Aprobado' if metrics['consistency_passed'] else '❌ Incumplido'} (Mejor día: {metrics['consistency_pct']:.1f}%)")
            min_days_label = "Sin mínimo" if active_min_days <= 0 else str(active_min_days)
            st.write(f"- **Días Mínimos Operados ({min_days_label}):** {'✅ Aprobado' if metrics['min_days_passed'] else '❌ Incumplido'} ({metrics['trading_days_count']} días)")

        with col_res2:
            st.markdown("#### 🔬 Diagnóstico de Ejecución, Toxicidad y Ruina")
            if tox_metrics.get("has_duration_data"):
                st.write(f"- **Trades < 15 Segundos (Latencia):** {tox_metrics['pct_short_trades']:.1f}% del total")
            else:
                st.write("- **Trades < 15 Segundos (Latencia):** N/A (archivo sin duración/apertura-cierre real)")
            st.write(f"- **Score Martingala / Escalado post-pérdida:** {tox_metrics['martingale_score']:.1f}%")
            st.write(f"- **Costo Estimado de Slippage ({market_mode}):** `${tox_metrics['estimated_slippage_cost']:,.2f}`")
            st.write(f"- **Nocional Total Negociado:** `${tox_metrics.get('total_notional_traded', 0.0):,.0f}`")
            st.write(f"- **Probabilidad de Ruina (21d / 63d hábiles):** {tox_metrics['prob_ruin_30']:.1f}% / {tox_metrics['prob_ruin_90']:.1f}%")

        all_warnings = audit_res.get("warnings", []) + tox_res.get("warnings", [])
        if all_warnings:
            with st.expander(f"⚠️ Advertencias de Calidad de Datos ({len(all_warnings)})", expanded=False):
                for w in all_warnings:
                    st.info(w)

        if audit_res["failures"]:
            st.markdown("#### ❌ Incumplimientos Detectados:")
            for f in audit_res["failures"]:
                st.warning(f)

        # Improvement 7: Printable HTML report + Daily CSV + Markdown download
        st.markdown("#### 📥 Exportar Resultados")
        html_report = build_printable_html_report(
            preset_name=selected_preset,
            market_mode=market_mode,
            risk_scale=risk_scale,
            exec_status=exec_status,
            audit_res=audit_res,
            tox_res=tox_res,
            comparison_df=comparison_df,
        )
        daily_csv = pd.DataFrame(audit_res["daily_stats"]).to_csv(index=False)
        report_md = f"""# Dictamen Pre-Fondeo — Prop-Firm Auditor
**Fecha:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Preset:** {selected_preset} | **Mercado:** {market_mode} | **Escala Lotaje:** {risk_scale:.2f}x
**Veredicto:** {exec_status}

## Métricas Clave
- Capital Inicial: ${active_balance:,.2f}
- Equity Final: ${metrics['final_equity']:,.2f} ({metrics['profit_pct']:+.2f}%)
- Max Daily DD: {metrics['max_daily_dd_pct']:.2f}% (Límite: {active_daily_dd}%)
- Max {active_dd_type} DD: {metrics['max_dd_pct']:.2f}% (Límite: {active_max_dd}%)
- Consistencia: {metrics['consistency_pct']:.1f}% (Límite: {active_consistency}%)
- Días Operados: {metrics['trading_days_count']} (Mínimo: {active_min_days})
- Score Toxicidad: {tox_res['toxicity_score']:.1f}/100 | LSDI: {tox_metrics['lsdi_pct']:.1f}%
- Prob. Ruina (30d / 90d): {tox_metrics['prob_ruin_30']:.1f}% / {tox_metrics['prob_ruin_90']:.1f}%
- Prob. Aprobar (30d / 90d): {f"{p30:.1f}%" if p30 is not None else "N/A"} / {f"{p90:.1f}%" if p90 is not None else "N/A"}
- Mediana Días para Meta: {f"{mdays:.0f}" if mdays is not None else "N/A"}
"""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dl1, dl2, dl3 = st.columns(3)
        dl1.download_button(
            "🖨️ Informe Visual HTML / PDF (.html)",
            data=html_report,
            file_name=f"Informe_PreFondeo_{stamp}.html",
            mime="text/html",
            use_container_width=True,
        )
        dl2.download_button(
            "📊 Resumen Diario (.csv)",
            data=daily_csv,
            file_name=f"Resumen_Diario_{stamp}.csv",
            mime="text/csv",
            use_container_width=True,
        )
        dl3.download_button(
            "📝 Dictamen Ejecutivo (.md)",
            data=report_md,
            file_name=f"Dictamen_PreFondeo_{stamp}.md",
            mime="text/markdown",
            use_container_width=True,
        )

    with tab2:
        st.markdown("### 🏆 Matriz Comparativa Multi-Firma: *¿Dónde aprobaría hoy?*")
        st.caption(f"Evaluando simultáneamente tu historial (escala `{risk_scale:.2f}×`, mercado `{market_mode}`, fricción `{a_book_cost} bps`) contra las 4 firmas reales.")
        if not comparison_df.empty:
            n_pass = int((comparison_df["Veredicto"] == "✅ Aprobaría").sum())
            if n_pass > 0:
                best_firm = comparison_df[comparison_df["Veredicto"] == "✅ Aprobaría"].sort_values("Prob. Ruina 30d (%)").iloc[0]["Firma / Examen"]
                st.success(f"Aprobarías en **{n_pass} de {len(comparison_df)}** firmas. Mejor opción por menor riesgo de ruina: **{best_firm}**.")
            else:
                st.warning("Hoy romperías alguna regla en las 4 firmas. Prueba reducir el **Multiplicador de Lotaje** en la barra izquierda.")

            st.dataframe(comparison_df, use_container_width=True, hide_index=True)

            chart_df = comparison_df.set_index("Firma / Examen")[["Prob. Aprobar 90d (%)", "Prob. Ruina 30d (%)", "Prob. Ruina 90d (%)"]].fillna(0.0)
            st.markdown("#### 📊 Probabilidad de Aprobar vs. Probabilidad de Ruina por Firma")
            st.bar_chart(chart_df, color=["#16A34A", "#F97316", "#DC2626"])

            dd_chart = comparison_df.set_index("Firma / Examen")[["Max DD (%)", "Límite DD (%)"]]
            st.markdown("#### 🧱 Drawdown Máximo Alcanzado vs. Límite Permitido")
            st.bar_chart(dd_chart, color=["#2563EB", "#DC2626"])

    with tab3:
        st.markdown("### 📊 Desglose Visual por Instrumento, Hora y Día")
        by_sym = breakdowns["by_symbol"]
        by_hour = breakdowns["by_hour"]
        by_wd = breakdowns["by_weekday"]

        if not by_sym.empty:
            st.markdown("#### 🎯 Rendimiento por Instrumento / Activo")
            sc1, sc2 = st.columns([1.2, 1])
            with sc1:
                st.dataframe(by_sym, use_container_width=True, hide_index=True)
            with sc2:
                st.bar_chart(by_sym.set_index("Instrumento")[["PnL Neto ($)"]], color=["#2563EB"])

        dc1, dc2 = st.columns(2)
        with dc1:
            st.markdown("#### 🕒 Rendimiento por Hora del Día")
            if not by_hour.empty:
                st.bar_chart(by_hour.set_index("Hora")[["PnL Neto ($)"]], color=["#0D9488"])
                st.dataframe(by_hour, use_container_width=True, hide_index=True)
            else:
                st.info("Sin fechas/horas válidas para desglosar por hora.")

        with dc2:
            st.markdown("#### 📅 Rendimiento por Día de la Semana")
            if not by_wd.empty:
                st.bar_chart(by_wd.set_index("Día")[["PnL Neto ($)"]], color=["#7C3AED"])
                st.dataframe(by_wd, use_container_width=True, hide_index=True)
            else:
                st.info("Sin fechas válidas para desglosar por día.")
else:
    with tab1:
        st.info("Selecciona un perfil de demostración o sube un archivo CSV/HTML/XLSX/XML/PDF para iniciar la auditoría.")
    with tab2:
        st.info("Carga un historial en la pestaña **Auditoría Pre-Fondeo** para comparar automáticamente las 4 firmas.")
    with tab3:
        st.info("Carga un historial en la pestaña **Auditoría Pre-Fondeo** para ver el desglose por instrumento, hora y día.")

with tab4:
    st.markdown("### 📘 Metodología Cuantitativa & Glosario Pre-Fondeo")
    st.markdown(r"""
    #### 1. Drawdown Diario Real vs. Intradía
    En firmas como **FTMO** y **FundedNext**, el Drawdown Diario se mide desde el **balance/equity de inicio del día** (`max(0, day_start_equity - equity)`), **no** como `día_máximo - día_mínimo`.

    #### 2. Trailing Drawdown EOD vs. Intradía con Lock-in
    En **Topstep** (`Trailing EOD`) y **Apex** (`Trailing Intradía`), el piso sube con tus ganancias hasta congelarse (**Lock-in**) en tu balance inicial (o balance inicial + $100 en Apex).

    #### 3. Calibración LSDI por Mercado (`Forex / CFD` vs. `Futuros CME`)
    $$\text{LSDI} = \frac{\text{Costo Estimado de Slippage (USD)}}{\text{Beneficio Bruto Total (USD)}} \times 100$$
    - **Forex / CFD:** FX $100k/lote, `XAUUSD` 100 oz × precio, Índices CFD 1× precio, Cripto 1 moneda × precio.
    - **Futuros (CME):** `NQ` $20×índice, `MNQ` $2×índice, `ES` $50×índice, `MES` $5×índice, `YM` $5×índice, `MYM` $0.5×índice, `GC` 100 oz, `MGC` 10 oz, `SI` 5,000 oz, `CL` 1,000 bbl, `6E` $125k notional.

    #### 4. Abanico Monte Carlo & Probabilidad Real de Aprobar
    Se ejecutan **1,000 trayectorias de 63 días hábiles (~90d calendario)** por *day-block bootstrap* descontando slippage A-Book:
    - **Prob. de Ruina:** % de trayectorias que rompen Daily DD o Max/Trailing DD antes de llegar a la meta.
    - **Prob. de Aprobar:** % de trayectorias que alcanzan el Profit Target **sin** romper ninguna regla previa.
    - **Abanico P10 / P50 / P90:** percentiles pesimista, mediano y optimista de la curva de equidad proyectada.
    """)
