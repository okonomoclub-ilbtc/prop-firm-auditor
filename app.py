from pathlib import Path
from auth_portal import enforce_auth_gate
import re
import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime

from src.prop_rules_engine import audit_account
from src.toxicity_detector import detect_toxicity
from src.sample_data import generate_sample_profile, load_multi_format_trades

st.set_page_config(
    page_title="🛡️ Prop-Firm Auditor | Auditor Institucional de Cuentas de Fondeo",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

enforce_auth_gate(
    "Prop-Firm Auditor | Auditor Institucional de Cuentas de Fondeo",
    "Audita tu historial real de MetaTrader 5 y verifica si sobrevives a las reglas de tu cuenta de fondeo antes de pagar otro examen.",
    Path(__file__).parent
)


st.markdown("""
<style>
    .main-header { font-size: 2.2rem; font-weight: 800; color: #1E3A8A; margin-bottom: 0.1rem; }
    .sub-header { font-size: 1.1rem; color: #4B5563; margin-bottom: 2rem; }
    .status-apto { background-color: #DEF7EC; color: #03543F; padding: 1rem; border-radius: 0.5rem; font-weight: 700; font-size: 1.3rem; text-align: center; border: 1px solid #84E1BC; }
    .status-warning { background-color: #FEF08A; color: #713F12; padding: 1rem; border-radius: 0.5rem; font-weight: 700; font-size: 1.3rem; text-align: center; border: 1px solid #FDE047; }
    .status-rejected { background-color: #FDE8E8; color: #9B1C1C; padding: 1rem; border-radius: 0.5rem; font-weight: 700; font-size: 1.3rem; text-align: center; border: 1px solid #F8B4B4; }
</style>
""", unsafe_allow_html=True)

st.sidebar.markdown("### ⚙️ Parámetros de Prop Firm")
initial_balance = st.sidebar.number_input("Capital de Cuenta ($)", min_value=1000, max_value=1000000, value=6000, step=500)
dd_type = st.sidebar.selectbox("Tipo de Drawdown", ["Trailing Intradía", "Estático"])
daily_dd_limit = st.sidebar.slider("Límite Drawdown Diario (%)", min_value=1.0, max_value=10.0, value=5.0, step=0.5)
max_dd_limit = st.sidebar.slider("Límite Drawdown Máximo (%)", min_value=2.0, max_value=20.0, value=10.0, step=0.5)
consistency_limit = st.sidebar.slider("Límite de Consistencia (%) (0.0% = Sin regla)", min_value=0.0, max_value=80.0, value=40.0, step=5.0)
min_trading_days_sidebar = st.sidebar.number_input("Días Mínimos Operados (0 = Sin mínimo)", min_value=0, max_value=60, value=0)
a_book_cost = st.sidebar.number_input(
    "Costo Real A-Book (bps)", 
    min_value=0.0, 
    max_value=10.0, 
    value=2.0, 
    step=0.5,
    help="Fricción real de mercado (spread + deslizamiento en basis points) que sufriría tu estrategia si la Prop Firm te pasa de servidor Demo (B-Book) a liquidez institucional real (A-Book). 10 bps = 0.10%."
)

rules_config = {
    'daily_dd_limit_pct': daily_dd_limit,
    'max_dd_limit_pct': max_dd_limit,
    'dd_type': dd_type,
    'consistency_limit_pct': consistency_limit,
    'min_trading_days': min_trading_days_sidebar
}

st.markdown('<div class="main-header">🛡️ Prop-Firm Auditor | Auditor Institucional de Cuentas de Fondeo</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Suite de Gestión de Riesgos Empresariales & Detección de Toxicidad</div>

with st.expander("📘 Guía Rápida: Cómo Auditar tu Cuenta de Fondeo Paso a Paso (Si es tu Primera Vez)", expanded=False):
    st.markdown("""
    ### 🎛️ Cómo Usar Prop-Firm Auditor en 3 Pasos Sencillos

    1. **Configura las Reglas de tu Empresa de Fondeo (Barra Lateral Izquierda):**
       - **Capital de Cuenta ($):** Pon el tamaño del examen que vas a presentar (ej. `6000`, `50000` o `100000`).
       - **Tipo de Drawdown:** Elige **Trailing Intradía** (si el límite sube con tus ganancias flotantes) o **Estático** (si es fijo sobre el balance inicial).
       - **Límite Drawdown Diario y Máximo:** Están configurados por defecto en los estándares habituales (`5%` diario y `10%` máximo).
       - **Costo Real A-Book (bps):** Déjalo en `2.0` bps (simula el deslizamiento real cuando pasas de cuenta Demo a cuenta fondeada en vivo).
       - *Tip:* Si tienes el contrato PDF de la empresa de fondeo, súbelo en el recuadro **Cargar Reglas de la Cuenta** y el sistema leerá las reglas automáticamente.

    2. **Sube tu Historial de Operaciones (MetaTrader 4 / MetaTrader 5 / CSV):**
       - Abre tu MetaTrader 5 → pestaña **Historial** → clic derecho → **Informe → Open XML (MS Office Excel)** o **HTML**.
       - Sube ese archivo en la zona de carga inferior. Si aún no tienes un archivo a mano, usa el botón de **Perfil Simulado** para ver cómo funciona el auditor.

    3. **Lee tu Dictamen de Supervivencia y Qué Ajustar:**
       - El motor ejecutará **1,000 simulaciones Monte Carlo** mezclando tus rachas perdedoras y detectará si tu tamaño de lote actual violaría las reglas antes de alcanzar el objetivo de ganancia.
    """)
', unsafe_allow_html=True)

tab1, tab2 = st.tabs(["🛡️ Auditoría de Riesgo & Toxicidad", "📘 Manual de Comité de Riesgo"])
with tab1:
    st.markdown("### 📋 Cargar Reglas de la Cuenta (Opcional — Anula la barra lateral)")

    with st.expander("📋 Cargar Reglas de la Cuenta (PDF hasta 200 MB o Texto — Anula la barra lateral)", expanded=False):
        reglas_pdf = st.file_uploader(
            "Sube el PDF con las reglas de tu cuenta de fondeo (máx. 200 MB)",
            type=["pdf", "txt"],
            key="uploader_reglas_pdf",
        )
        reglas_texto = st.text_area(
            "O escribe / pega aquí las reglas manualmente:",
            placeholder="Ej. Capital 6000, perdida diaria 5%, perdida maxima 10%, dias minimos 0, sin consistencia",
            key="texto_reglas_manual",
        )

    reglas_activas_desde_archivo = bool(reglas_pdf) or bool((reglas_texto or "").strip())
    
    active_balance = initial_balance
    active_daily_dd = daily_dd_limit
    active_max_dd = max_dd_limit
    active_min_days = min_trading_days_sidebar
    active_consistency = consistency_limit
    
    if reglas_activas_desde_archivo:
        pdf_text = ""
        if reglas_pdf is not None:
            try:
                import io
                import pdfplumber
                with pdfplumber.open(io.BytesIO(reglas_pdf.read())) as pdf:
                    for page in pdf.pages:
                        page_text = page.extract_text()
                        if page_text:
                            pdf_text += page_text + "\n"
            except Exception as e:
                st.warning(f"No se pudo extraer texto del PDF subido: {e}")
        texto_combinado = (pdf_text + "\n" + (reglas_texto or "")).lower()

        cap_match = re.search(r'capital\\s*(?:de)?\\s*\\$?([\\d,\\.]+)', texto_combinado)
        if cap_match:
            try: active_balance = float(cap_match.group(1).replace(',', ''))
            except: pass
        d_dd_match = re.search(r'(?:diaria|daily|diario)\\s*(?:dd|drawdown|perdida|pérdida)?\\s*([\\d,\\.]+)%?', texto_combinado)
        if d_dd_match:
            try: active_daily_dd = float(d_dd_match.group(1).replace(',', ''))
            except: pass
        m_dd_match = re.search(r'(?:maxima|máxima|max)\\s*(?:dd|drawdown|perdida|pérdida)?\\s*([\\d,\\.]+)%?', texto_combinado)
        if m_dd_match:
            try: active_max_dd = float(m_dd_match.group(1).replace(',', ''))
            except: pass
        m_days_match = re.search(r'(?:dias|días)\\s*(?:minimos|mínimos|min)?\\s*(\d+)', texto_combinado)
        if m_days_match:
            try: active_min_days = int(m_days_match.group(1))
            except: pass
        if 'sin consistencia' in texto_combinado or 'consistency 0' in texto_combinado or 'consistencia 0' in texto_combinado:
            active_consistency = 0.0
        else:
            cons_match = re.search(r'consistencia\\s*([\\d,\\.]+)%?', texto_combinado)
            if cons_match:
                try: active_consistency = float(cons_match.group(1).replace(',', ''))
                except: pass

        st.success("📋 Modo Activo: Reglas Cargadas desde PDF/Texto (Barra lateral anulada)")
    else:
        st.info("⚙️ Modo Activo: Parámetros de la Barra Lateral")

    effective_rules_config = {
        'daily_dd_limit_pct': active_daily_dd,
        'max_dd_limit_pct': active_max_dd,
        'dd_type': dd_type,
        'consistency_limit_pct': active_consistency,
        'min_trading_days': active_min_days
    }

    col_input1, col_input2 = st.columns([1, 1])
    with col_input1:
        data_source = st.selectbox(
            "Seleccionar Fuente de Datos del Aspirante",
            ["Demo: 1. Trader Sistemático Apto", "Demo: 2. Trader con Martingala Oculta", "Demo: 3. Trader con Phantom Alpha / Arbitraje de Latencia", "Subir Estados de Cuenta (PDF, Excel, HTML, CSV)"]
        )
        
    trades_df = None
    if "Demo:" in data_source:
        profile_name = data_source.replace("Demo: ", "")
        trades_df = generate_sample_profile(profile_name)
        st.info(f"Cargado perfil de demostración: **{profile_name}** ({len(trades_df)} operaciones analizadas).")
    else:
        uploaded_files = st.file_uploader(
            "Sube uno o varios estados de cuenta (PDF, Excel, HTML MT4/MT5 o CSV)",
            type=["csv", "pdf", "xlsx", "xls", "html", "htm"],
            accept_multiple_files=True
        )
        if uploaded_files:
            try:
                trades_df = load_multi_format_trades(uploaded_files)
                if not trades_df.empty:
                    st.success(f"Archivos cargados exitosamente: {len(trades_df)} operaciones procesadas en total.")
                else:
                    st.warning("No se pudieron extraer operaciones válidas de los archivos subidos.")
            except Exception as e:
                st.error(f"Error procesando archivos: {e}")
                
    if trades_df is not None and not trades_df.empty:
        audit_res = audit_account(trades_df, effective_rules_config, initial_balance=active_balance)
        tox_res = detect_toxicity(trades_df, a_book_cost_bps=a_book_cost)
        
        metrics = audit_res['metrics']
        tox_metrics = tox_res['metrics']
        
        if audit_res['passed_all'] and tox_res['toxicity_score'] < 30.0:
            exec_status = "🟢 APTO A-BOOK"
            status_class = "status-apto"
        elif tox_res['toxicity_score'] >= 70.0 or not audit_res['passed_all']:
            exec_status = "🔴 RECHAZADO POR TOXICIDAD / REGLAS"
            status_class = "status-rejected"
        else:
            exec_status = "🟡 REDUCIR LOTAJE 50% (ZONA GRIS)"
            status_class = "status-warning"
            
        st.markdown(f'<div class="{status_class}">SEMAFORO EJECUTIVO: {exec_status}</div>', unsafe_allow_html=True)
        st.write("")
        
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        m1.metric("Equity Final", f"${metrics['final_equity']:,.2f}", f"${metrics['total_net_profit']:,.2f}")
        m2.metric("Max Daily DD", f"{metrics['max_daily_dd_pct']:.2f}%", f"Límite: {active_daily_dd}%")
        m3.metric("Max Trailing DD", f"{metrics['max_dd_pct']:.2f}%", f"Límite: {active_max_dd}%")
        m4.metric("Score Toxicidad", f"{tox_res['toxicity_score']:.1f} / 100", "Forense")
        m5.metric("Índice LSDI", f"{tox_metrics['lsdi_pct']:.1f}%", f"{a_book_cost} bps costo")
        m6.metric("Prob. Ruina (30d)", f"{tox_metrics['prob_ruin_30']:.1f}%", f"MC 1k iter")
        
        st.markdown("### 📈 Curva de Equidad vs Límites de Riesgo")
        eq_df = pd.DataFrame(audit_res['equity_curve'])
        if not eq_df.empty:
            eq_df['time'] = pd.to_datetime(eq_df['time'])
            eq_df = eq_df.set_index('time')
            st.line_chart(eq_df['equity'])
            
        col_res1, col_res2 = st.columns(2)
        with col_res1:
            st.markdown("#### 📋 Desglose de Reglas Prop Firm")
            st.write(f"- **Drawdown Diario ({active_daily_dd}%):** {'✅ Aprobado' if metrics['daily_dd_passed'] else '❌ Incumplido'}")
            st.write(f"- **Drawdown Máximo ({active_max_dd}% - {dd_type}):** {'✅ Aprobado' if metrics['max_dd_passed'] else '❌ Incumplido'}")
            consistency_label = "Desactivada" if active_consistency <= 0.0 else f"{active_consistency}%"
            st.write(f"- **Regla de Consistencia ({consistency_label}):** {'✅ Aprobado' if metrics['consistency_passed'] else '❌ Incumplido'} (Mejor día: {metrics['consistency_pct']:.1f}%)")
            min_days_label = "Sin mínimo" if active_min_days <= 0 else str(active_min_days)
            st.write(f"- **Días Mínimos Operados ({min_days_label}):** {'✅ Aprobado' if metrics['min_days_passed'] else '❌ Incumplido'} ({metrics['trading_days_count']} días)")
            
        with col_res2:
            st.markdown("#### 🔬 Hallazgos de Toxicidad y Phantom Alpha")
            st.write(f"- **Trades < 15 Segundos (Arbitraje):** {tox_metrics['pct_short_trades']:.1f}% del total")
            st.write(f"- **Score Martingala / Grid Escalado:** {tox_metrics['martingale_score']:.1f}%")
            st.write(f"- **Costo Estimado de Deslizamiento (A-Book):** ${tox_metrics['estimated_slippage_cost']:,.2f}")
            st.write(f"- **Probabilidad de Ruina (90 días):** {tox_metrics['prob_ruin_90']:.1f}%")
            
        if audit_res['failures']:
            st.markdown("#### ⚠️ Incumplimientos Detectados:")
            for f in audit_res['failures']:
                st.warning(f)
                
        report_md = f"""# Dictamen Ejecutivo White-Label - Prop Firm Auditor
**Fecha de Auditoría:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Estado Ejecutivo:** {exec_status}

## Resumen de Métricas Clave
- Capital Inicial: ${active_balance:,.2f}
- Equity Final: ${metrics['final_equity']:,.2f} (Neto: ${metrics['total_net_profit']:,.2f})
- Max Daily Drawdown: {metrics['max_daily_dd_pct']:.2f}% (Límite: {active_daily_dd}%)
- Max Trailing Drawdown: {metrics['max_dd_pct']:.2f}% (Límite: {active_max_dd}%)
- Score de Toxicidad: {tox_res['toxicity_score']:.1f} / 100
- Live Slippage Decay Index (LSDI): {tox_metrics['lsdi_pct']:.1f}%
- Probabilidad de Ruina Monte Carlo (30 días): {tox_metrics['prob_ruin_30']:.1f}%

## Incumplimientos y Observaciones
{chr(10).join(['- ' + f for f in audit_res['failures']]) if audit_res['failures'] else '- Ningún incumplimiento normativo detectado.'}

---
*Emitido por Prop Firm Auditor Enterprise Risk Engine B2B*
"""
        st.download_button(
            label="📥 Descargar Dictamen Ejecutivo White-Label (.md)",
            data=report_md,
            file_name=f"Dictamen_Auditoria_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md",
            mime="text/markdown"
        )
    else:
        st.info("Seleccione un perfil de demostración o cargue un archivo CSV para iniciar la auditoría.")

with tab2:
    st.markdown("### 📘 Manual del Comité de Riesgo & Glosario Metodológico")
    st.markdown("""
    Este manual detalla las metodologías cuantitativas utilizadas por el motor de riesgo B2B de **Prop Firm Auditor** para evaluar la viabilidad de los traders antes de su asignación de capital real (A-Book).
    
    #### 1. Costo Real A-Book (bps)
    El parámetro **Costo Real A-Book (bps)** mide la fricción real de mercado (spread + deslizamiento en *basis points*) que sufriría tu estrategia si la Prop Firm te pasa de un servidor Demo (B-Book) a liquidez institucional real (A-Book). 
    * *Nota:* 10 bps equivalen a 0.10% del volumen negociado.
    
    #### 2. Índice LSDI (Live Slippage Decay Index)
    El **LSDI** mide el impacto estimado de pasar un historial operado en entornos B-Book (con latencia nula y ejecución sintética optimizada) a un entorno institucional real A-Book. Se calcula como:
    $$\\text{LSDI} = \\frac{\\text{Costo Estimado de Deslizamiento en A-Book (bps)}}{\\text{Beneficio Bruto Total}} \\times 100$$
    * **Interpretación:** Un LSDI superior al 35% indica que la estrategia depende críticamente de condiciones de ejecución ideales que no sobrevivirán en el mercado interbancario real.
    
    #### 3. Phantom Alpha y Arbitraje de Latencia
    Detecta operaciones de ultra corta duración (< 15 segundos) que explotan ineficiencias temporales de feeds de precios o latencia de brokers B-Book. 
    * **Impacto:** Las prop firms que operan este tipo de perfil sufren pérdidas severas al replicarlas en proveedores de liquidez Tier-1.
    
    #### 4. Detección de Martingala Oculta y Grid Escalado
    Analiza la correlación entre resultados negativos y el incremento artificial del volumen operado. Los traders que escalan lotes tras pérdidas presentan distribuciones de cola gruesa (*fat-tailed risks*) que destruyen las cuentas en eventos de cisne negro.
    
    #### 5. Criterios de Asignación de Capital
    * **🟢 APTO A-BOOK:** Score de toxicidad < 30 y cumplimiento total de reglas de drawdown y consistencia. Apto para transferencia directa a LP Tier-1.
    * **🟡 REDUCIR LOTAJE 50%:** Estrategia viable pero con riesgos moderados de deslizamiento o concentración. Se recomienda asignación reducida con supervisión estricta.
    * **🔴 RECHAZADO POR TOXICIDAD:** Patrones evidentes de arbitraje de latencia, martingala extrema o violación de drawdowns institucionales.
    """)

