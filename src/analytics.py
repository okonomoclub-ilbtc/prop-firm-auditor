"""
Módulo de analítica pre-fondeo para traders retail:
  - Escala de riesgo/lotaje (Simulador 0.25x – 2.0x)
  - Matriz comparativa multi-firma
  - Desglose por instrumento, hora del día y día de la semana
  - Generador de informe HTML imprimible (con SVG de curva de equidad vs límites)
"""

import html
from datetime import datetime

import numpy as np
import pandas as pd

from src.prop_rules_engine import audit_account
from src.toxicity_detector import detect_toxicity


WEEKDAY_ORDER_ES = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def scale_trades(trades_df: pd.DataFrame, risk_scale: float = 1.0) -> pd.DataFrame:
    """Return a copy of trades_df with profit and volume scaled by risk_scale."""
    if trades_df is None or trades_df.empty:
        return trades_df
    factor = float(risk_scale)
    if abs(factor - 1.0) < 1e-9:
        return trades_df.copy()
    scaled = trades_df.copy()
    if "profit" in scaled.columns:
        scaled["profit"] = pd.to_numeric(scaled["profit"], errors="coerce").fillna(0.0) * factor
    if "volume" in scaled.columns:
        scaled["volume"] = pd.to_numeric(scaled["volume"], errors="coerce") * factor
    return scaled


def _group_stats(df_grp: pd.DataFrame) -> dict:
    profits = pd.to_numeric(df_grp["profit"], errors="coerce").fillna(0.0).values
    n = len(profits)
    wins = profits[profits > 0]
    losses = profits[profits < 0]
    win_rate = (len(wins) / n) * 100.0 if n > 0 else 0.0
    gross_win = float(wins.sum()) if len(wins) > 0 else 0.0
    gross_loss = float(abs(losses.sum())) if len(losses) > 0 else 0.0
    if gross_loss > 0:
        pf = gross_win / gross_loss
    elif gross_win > 0:
        pf = float("inf")
    else:
        pf = 0.0

    cum = np.cumsum(profits)
    peaks = np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:]
    max_dd_usd = float(np.max(peaks - cum)) if len(cum) > 0 else 0.0

    return {
        "Trades": n,
        "Win Rate (%)": round(win_rate, 1),
        "Profit Factor": round(pf, 2) if np.isfinite(pf) else 99.99,
        "PnL Neto ($)": round(float(profits.sum()), 2),
        "Max DD ($)": round(max_dd_usd, 2),
    }


def compute_performance_breakdowns(trades_df: pd.DataFrame) -> dict:
    """Compute visual breakdown tables by Symbol, Hour (0–23), and Weekday (Lunes–Domingo)."""
    empty = {
        "by_symbol": pd.DataFrame(),
        "by_hour": pd.DataFrame(),
        "by_weekday": pd.DataFrame(),
    }
    if trades_df is None or trades_df.empty:
        return empty

    df = trades_df.copy()
    time_col = "open_time" if ("open_time" in df.columns and df["open_time"].notna().any()) else "time"
    if time_col in df.columns:
        df["_dt"] = pd.to_datetime(df[time_col], errors="coerce")
    else:
        df["_dt"] = pd.NaT

    df["profit"] = pd.to_numeric(df.get("profit", 0.0), errors="coerce").fillna(0.0)
    if "symbol" in df.columns:
        df["_sym"] = df["symbol"].astype(str).str.strip().replace({"": "SIN SÍMBOLO", "nan": "SIN SÍMBOLO"})
    else:
        df["_sym"] = "SIN SÍMBOLO"

    # By Symbol
    sym_rows = []
    for sym, grp in df.sort_values("_dt").groupby("_sym", sort=False):
        row = {"Instrumento": sym, **_group_stats(grp)}
        sym_rows.append(row)
    by_symbol = pd.DataFrame(sym_rows).sort_values("PnL Neto ($)", ascending=False).reset_index(drop=True) if sym_rows else pd.DataFrame()

    # By Hour & Weekday (only if timestamps exist)
    valid_dt = df.dropna(subset=["_dt"]).copy()
    by_hour = pd.DataFrame()
    by_weekday = pd.DataFrame()
    if not valid_dt.empty:
        valid_dt["_hour"] = valid_dt["_dt"].dt.hour
        hour_rows = []
        for h, grp in valid_dt.groupby("_hour", sort=True):
            row = {"Hora": f"{int(h):02d}:00", "_sort": int(h), **_group_stats(grp)}
            hour_rows.append(row)
        by_hour = pd.DataFrame(hour_rows).sort_values("_sort").drop(columns=["_sort"]).reset_index(drop=True)

        valid_dt["_wd"] = valid_dt["_dt"].dt.dayofweek
        wd_rows = []
        for wd_idx in range(7):
            grp = valid_dt[valid_dt["_wd"] == wd_idx]
            if grp.empty:
                continue
            row = {"Día": WEEKDAY_ORDER_ES[wd_idx], "_sort": wd_idx, **_group_stats(grp)}
            wd_rows.append(row)
        if wd_rows:
            by_weekday = pd.DataFrame(wd_rows).sort_values("_sort").drop(columns=["_sort"]).reset_index(drop=True)

    return {"by_symbol": by_symbol, "by_hour": by_hour, "by_weekday": by_weekday}


def compare_presets(
    trades_df: pd.DataFrame,
    presets_dict: dict,
    a_book_cost_bps: float = 2.0,
    market_mode: str = "Forex / CFD",
    n_simulations: int = 400,
) -> pd.DataFrame:
    """Evaluate the same trade history simultaneously across all real Prop Firm presets."""
    rows = []
    if trades_df is None or trades_df.empty:
        return pd.DataFrame()

    for name, cfg in presets_dict.items():
        if cfg is None:
            continue
        cap = float(cfg["initial_balance"])
        audit = audit_account(trades_df, cfg, initial_balance=cap)
        tox = detect_toxicity(
            trades_df,
            a_book_cost_bps=a_book_cost_bps,
            initial_capital=cap,
            max_dd_limit_pct=float(cfg["max_dd_limit_pct"]),
            dd_type=cfg["dd_type"],
            daily_dd_limit_pct=float(cfg["daily_dd_limit_pct"]),
            trailing_lock_at_initial=bool(cfg.get("trailing_lock_at_initial", True)),
            trailing_lock_buffer=float(cfg.get("trailing_lock_buffer", 0.0)),
            daily_dd_basis=cfg.get("daily_dd_basis", "initial_balance"),
            profit_target_pct=float(cfg.get("profit_target_pct", 0.0)),
            market_mode=market_mode,
            n_simulations=n_simulations,
        )
        m = audit["metrics"]
        tm = tox["metrics"]
        pass_90 = tm.get("pass_prob_90")
        rows.append({
            "Firma / Examen": name,
            "Capital ($)": int(cap),
            "Tipo DD": cfg["dd_type"],
            "Veredicto": "✅ Aprobaría" if audit["passed_all"] else "❌ Rompe Regla",
            "Ganancia (%)": round(m["profit_pct"], 2),
            "Meta (%)": float(cfg["profit_target_pct"]),
            "Max DD (%)": round(m["max_dd_pct"], 2),
            "Límite DD (%)": float(cfg["max_dd_limit_pct"]),
            "DD Diario (%)": round(m["max_daily_dd_pct"], 2),
            "Consistencia (%)": round(m["consistency_pct"], 1),
            "Prob. Aprobar 90d (%)": round(pass_90, 1) if pass_90 is not None else None,
            "Prob. Ruina 30d (%)": round(tm["prob_ruin_30"], 1),
            "Prob. Ruina 90d (%)": round(tm["prob_ruin_90"], 1),
            "Principal Obstáculo": audit["failures"][0] if audit["failures"] else "Ninguno",
        })
    return pd.DataFrame(rows)


def _build_equity_svg(equity_curve: list, width: int = 820, height: int = 230) -> str:
    """Build a crisp inline SVG line chart comparing Equity vs DD Floor and optional Profit Target."""
    if not equity_curve or len(equity_curve) < 2:
        return ""
    eq_vals = [float(p["equity"]) for p in equity_curve]
    fl_vals = [float(p["dd_floor"]) for p in equity_curve]
    tg_vals = [float(p["profit_target"]) for p in equity_curve if p.get("profit_target") is not None]

    all_vals = eq_vals + fl_vals + tg_vals
    y_min = min(all_vals)
    y_max = max(all_vals)
    pad_y = max(100.0, (y_max - y_min) * 0.08)
    y_min -= pad_y
    y_max += pad_y

    ml, mr, mt, mb = 68, 18, 16, 26
    pw = width - ml - mr
    ph = height - mt - mb
    n = len(eq_vals)

    def sx(i):
        return ml + (i / max(1, n - 1)) * pw

    def sy(v):
        return mt + (1.0 - (v - y_min) / max(1e-9, y_max - y_min)) * ph

    def poly(vals):
        return " ".join(f"{sx(i):.1f},{sy(v):.1f}" for i, v in enumerate(vals))

    grid_lines = []
    for k in range(5):
        val = y_min + (k / 4.0) * (y_max - y_min)
        yy = sy(val)
        grid_lines.append(
            f'<line x1="{ml}" y1="{yy:.1f}" x2="{width - mr}" y2="{yy:.1f}" stroke="#E2E8F0" stroke-width="1"/>'
            f'<text x="{ml - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="10" fill="#64748B">${val:,.0f}</text>'
        )

    target_svg = ""
    if len(tg_vals) == len(eq_vals):
        target_svg = f'<polyline points="{poly(tg_vals)}" fill="none" stroke="#16A34A" stroke-width="1.8" stroke-dasharray="5,4"/>'

    return f"""
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" style="width:100%;height:auto;border:1px solid #E2E8F0;border-radius:8px;background:#FFFFFF;">
      {''.join(grid_lines)}
      {target_svg}
      <polyline points="{poly(fl_vals)}" fill="none" stroke="#DC2626" stroke-width="1.8" stroke-dasharray="4,3"/>
      <polyline points="{poly(eq_vals)}" fill="none" stroke="#2563EB" stroke-width="2.4" stroke-linejoin="round"/>
      <text x="{ml}" y="{height - 7}" font-size="10" fill="#475569">Inicio</text>
      <text x="{width - mr}" y="{height - 7}" text-anchor="end" font-size="10" fill="#475569">Fin ({n - 1} operaciones)</text>
    </svg>
    """


def build_printable_html_report(
    preset_name: str,
    market_mode: str,
    risk_scale: float,
    exec_status: str,
    audit_res: dict,
    tox_res: dict,
    comparison_df: pd.DataFrame | None = None,
) -> str:
    """Generate a sober, print-ready HTML report (Ctrl+P / Save as PDF) with inline SVG equity curve."""
    m = audit_res["metrics"]
    tm = tox_res["metrics"]
    failures = audit_res.get("failures", [])
    eq_svg = _build_equity_svg(audit_res.get("equity_curve", []))

    status_bg = "#DEF7EC" if audit_res["passed_all"] and tox_res["toxicity_score"] < 30 else ("#FDE8E8" if not audit_res["passed_all"] or tox_res["toxicity_score"] >= 70 else "#FEF08A")
    status_fg = "#03543F" if audit_res["passed_all"] and tox_res["toxicity_score"] < 30 else ("#9B1C1C" if not audit_res["passed_all"] or tox_res["toxicity_score"] >= 70 else "#713F12")

    fail_items = "".join(f"<li>{html.escape(f)}</li>" for f in failures) if failures else "<li>Ningún incumplimiento normativo detectado.</li>"

    comp_html = ""
    if comparison_df is not None and not comparison_df.empty:
        headers = "".join(f"<th>{html.escape(str(c))}</th>" for c in ["Firma / Examen", "Veredicto", "Max DD (%)", "DD Diario (%)", "Prob. Aprobar 90d (%)", "Prob. Ruina 30d (%)"])
        body_rows = []
        for _, r in comparison_df.iterrows():
            pa = f"{r['Prob. Aprobar 90d (%)']:.1f}%" if pd.notna(r.get("Prob. Aprobar 90d (%)")) else "N/A"
            body_rows.append(
                "<tr>"
                f"<td>{html.escape(str(r['Firma / Examen']))}</td>"
                f"<td>{html.escape(str(r['Veredicto']))}</td>"
                f"<td>{r['Max DD (%)']:.2f}% / {r['Límite DD (%)']:.1f}%</td>"
                f"<td>{r['DD Diario (%)']:.2f}%</td>"
                f"<td>{pa}</td>"
                f"<td>{r['Prob. Ruina 30d (%)']:.1f}%</td>"
                "</tr>"
            )
        comp_html = f"""
        <h2>Comparativa Multi-Firma</h2>
        <table>
          <thead><tr>{headers}</tr></thead>
          <tbody>{''.join(body_rows)}</tbody>
        </table>
        """

    pass_30_str = f"{tm['pass_prob_30']:.1f}%" if tm.get("pass_prob_30") is not None else "N/A"
    pass_90_str = f"{tm['pass_prob_90']:.1f}%" if tm.get("pass_prob_90") is not None else "N/A"
    med_days_str = f"{tm['median_days_to_pass']:.0f} días hábiles" if tm.get("median_days_to_pass") is not None else "N/A"

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8"/>
  <title>Dictamen Pre-Fondeo — Prop-Firm Auditor</title>
  <style>
    body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; color: #0F172A; max-width: 960px; margin: 24px auto; padding: 0 20px; background: #F8FAFC; }}
    .paper {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 28px 32px; box-shadow: 0 2px 10px rgba(15,23,42,0.05); }}
    h1 {{ margin: 0 0 4px 0; color: #1E3A8A; font-size: 1.65rem; }}
    h2 {{ margin: 22px 0 8px 0; font-size: 1.12rem; color: #1E293B; border-bottom: 1px solid #E2E8F0; padding-bottom: 4px; }}
    .meta {{ color: #64748B; font-size: 0.88rem; margin-bottom: 14px; }}
    .banner {{ background: {status_bg}; color: {status_fg}; border-radius: 8px; padding: 12px 16px; font-weight: 800; font-size: 1.08rem; text-align: center; margin-bottom: 16px; }}
    .grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 16px; }}
    .kpi {{ border: 1px solid #E2E8F0; border-radius: 8px; padding: 10px 12px; background: #F8FAFC; }}
    .kpi-label {{ font-size: 0.72rem; color: #64748B; text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-val {{ font-size: 1.2rem; font-weight: 700; color: #0F172A; margin-top: 2px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; margin-top: 8px; }}
    th, td {{ border: 1px solid #E2E8F0; padding: 7px 10px; text-align: left; }}
    th {{ background: #F1F5F9; font-weight: 700; }}
    .legend {{ font-size: 0.78rem; color: #64748B; margin-top: 4px; }}
    .footer {{ margin-top: 24px; font-size: 0.76rem; color: #94A3B8; text-align: center; }}
    @media print {{
      body {{ background: #FFFFFF; margin: 0; padding: 0; }}
      .paper {{ border: none; box-shadow: none; padding: 12px; }}
    }}
  </style>
</head>
<body>
  <div class="paper">
    <h1>Dictamen Pre-Fondeo — Prop-Firm Auditor</h1>
    <div class="meta">
      Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} &nbsp;|&nbsp;
      Preset: <strong>{html.escape(preset_name)}</strong> &nbsp;|&nbsp;
      Mercado: <strong>{html.escape(market_mode)}</strong> &nbsp;|&nbsp;
      Escala de Lotaje: <strong>{risk_scale:.2f}×</strong>
    </div>
    <div class="banner">{html.escape(exec_status)}</div>

    <div class="grid">
      <div class="kpi"><div class="kpi-label">Equity Final</div><div class="kpi-val">${m['final_equity']:,.2f}</div></div>
      <div class="kpi"><div class="kpi-label">Max Daily DD</div><div class="kpi-val">{m['max_daily_dd_pct']:.2f}%</div></div>
      <div class="kpi"><div class="kpi-label">Max {html.escape(m['dd_type'])} DD</div><div class="kpi-val">{m['max_dd_pct']:.2f}%</div></div>
      <div class="kpi"><div class="kpi-label">Prob. Ruina 30d / 90d</div><div class="kpi-val">{tm['prob_ruin_30']:.1f}% / {tm['prob_ruin_90']:.1f}%</div></div>
      <div class="kpi"><div class="kpi-label">Prob. Aprobar 30d / 90d</div><div class="kpi-val">{pass_30_str} / {pass_90_str}</div></div>
      <div class="kpi"><div class="kpi-label">Mediana Días a Meta</div><div class="kpi-val">{med_days_str}</div></div>
      <div class="kpi"><div class="kpi-label">Score Toxicidad</div><div class="kpi-val">{tox_res['toxicity_score']:.1f} / 100</div></div>
      <div class="kpi"><div class="kpi-label">Índice LSDI</div><div class="kpi-val">{tm['lsdi_pct']:.1f}%</div></div>
    </div>

    <h2>Curva de Equidad vs Límites de Riesgo</h2>
    {eq_svg}
    <div class="legend">Azul: Equidad acumulada &nbsp;|&nbsp; Rojo discontinuo: Piso dinámico de Drawdown &nbsp;|&nbsp; Verde discontinuo: Profit Target.</div>

    <h2>Desglose Normativo y Métricas Forenses</h2>
    <table>
      <tr><th>Métrica</th><th>Resultado</th></tr>
      <tr><td>Capital Inicial</td><td>${m['initial_balance']:,.2f}</td></tr>
      <tr><td>PnL Neto / Rentabilidad</td><td>${m['total_net_profit']:,.2f} ({m['profit_pct']:+.2f}%)</td></tr>
      <tr><td>Piso Final de Drawdown</td><td>${m['final_dd_floor']:,.2f} {'(Lock-in activado)' if m.get('trailing_locked') else ''}</td></tr>
      <tr><td>Regla de Consistencia (Mejor Día)</td><td>{m['consistency_pct']:.1f}% ({'Aprobado' if m['consistency_passed'] else 'Incumplido'})</td></tr>
      <tr><td>Días Operados</td><td>{m['trading_days_count']} ({'Aprobado' if m['min_days_passed'] else 'Incumplido'})</td></tr>
      <tr><td>Trades &lt; 15s (Latencia)</td><td>{f"{tm['pct_short_trades']:.1f}%" if tm.get('has_duration_data') else 'N/A (sin duración real)'}</td></tr>
      <tr><td>Score Martingala / Escalado</td><td>{tm['martingale_score']:.1f}%</td></tr>
      <tr><td>Costo Estimado Slippage A-Book</td><td>${tm['estimated_slippage_cost']:,.2f} (Nocional: ${tm.get('total_notional_traded', 0.0):,.0f})</td></tr>
    </table>

    <h2>Incumplimientos y Observaciones</h2>
    <ul>{fail_items}</ul>

    {comp_html}

    <div class="footer">
      Emitido por Prop-Firm Auditor — Simulador Pre-Fondeo para Traders. Documento estadístico informativo; no constituye asesoría financiera.
    </div>
  </div>
</body>
</html>"""
