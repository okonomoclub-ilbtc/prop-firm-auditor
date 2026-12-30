import csv
import hmac
import io
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import streamlit as st


TRIAL_DAYS = 7


def _get_secret(key: str, default: str) -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key]).strip().strip('"').strip("'")
        for sec_name in st.secrets:
            sec_val = st.secrets[sec_name]
            if isinstance(sec_val, dict) and key in sec_val:
                return str(sec_val[key]).strip().strip('"').strip("'")
    except Exception:
        pass
    if key in os.environ:
        return str(os.environ[key]).strip().strip('"').strip("'")
    return default


def _sanitize_csv_cell(value: str) -> str:
    """Prevent CSV formula injection (Excel/Sheets evaluating =, +, -, @ prefixes)."""
    s = str(value or "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _read_leads(csv_path: Path) -> list[dict]:
    if not csv_path.exists():
        return []
    try:
        with open(csv_path, "r", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


def _get_trial_record(project_root: Path, email: str) -> dict | None:
    csv_path = project_root / "data" / "usuarios_registrados.csv"
    target = email.strip().lower()
    for row in _read_leads(csv_path):
        if str(row.get("email", "")).strip().lower() == target:
            return row
    return None


def _is_trial_expired(record: dict | None) -> tuple[bool, int]:
    """Return (expired, days_remaining) based on stored UTC registration timestamp."""
    if not record or not record.get("fecha_utc"):
        return False, TRIAL_DAYS
    try:
        reg_dt = datetime.strptime(record["fecha_utc"].strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        elapsed = datetime.now(timezone.utc) - reg_dt
        remaining = TRIAL_DAYS - elapsed.days
        return elapsed > timedelta(days=TRIAL_DAYS), max(0, remaining)
    except Exception:
        return False, TRIAL_DAYS


def _save_lead(project_root: Path, nombre: str, email: str, metodo: str, app_name: str) -> None:
    try:
        data_dir = project_root / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        csv_path = data_dir / "usuarios_registrados.csv"
        clean_email = email.strip().lower()
        if _get_trial_record(project_root, clean_email) is not None:
            return
        existe = csv_path.exists()
        with open(csv_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not existe:
                writer.writerow(["fecha_utc", "aplicacion", "nombre", "email", "metodo_acceso", "estado_trial"])
            writer.writerow([
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                _sanitize_csv_cell(app_name),
                _sanitize_csv_cell(nombre.strip()),
                _sanitize_csv_cell(clean_email),
                _sanitize_csv_cell(metodo),
                f"Trial {TRIAL_DAYS} Dias",
            ])
    except Exception:
        pass


def _build_sanitized_leads_csv(csv_path: Path) -> str:
    rows = _read_leads(csv_path)
    if not rows:
        return ""
    buf = io.StringIO()
    fieldnames = list(rows[0].keys())
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _sanitize_csv_cell(v) for k, v in row.items()})
    return buf.getvalue()


def enforce_auth_gate(app_title: str, app_subtitle: str, project_root: Path) -> str:
    admin_pwd = _get_secret("ADMIN_PASSWORD", "")

    if "rol" not in st.session_state:
        st.session_state["rol"] = None
    if "user_email" not in st.session_state:
        st.session_state["user_email"] = ""
    if "user_name" not in st.session_state:
        st.session_state["user_name"] = ""
    if "cookies_aceptadas" not in st.session_state:
        st.session_state["cookies_aceptadas"] = False
    if "trial_days_left" not in st.session_state:
        st.session_state["trial_days_left"] = TRIAL_DAYS

    try:
        if hasattr(st, "user") and getattr(st.user, "is_logged_in", False):
            g_email = str(getattr(st.user, "email", "")).strip().lower()
            g_name = str(getattr(st.user, "name", "Trader Google")).strip()
            if g_email and st.session_state["rol"] is None:
                rec = _get_trial_record(project_root, g_email)
                expired, days_left = _is_trial_expired(rec)
                if expired:
                    st.error(f"❌ Tu prueba gratuita de {TRIAL_DAYS} días para `{g_email}` ha expirado. Contacta soporte para activar tu licencia.")
                    st.stop()
                _save_lead(project_root, g_name, g_email, "Google OAuth", app_title)
                st.session_state["rol"] = "trial"
                st.session_state["user_email"] = g_email
                st.session_state["user_name"] = g_name
                st.session_state["trial_days_left"] = days_left
    except Exception:
        pass

    if st.session_state["rol"] is None:
        st.title(f"🛡️ {app_title}")
        st.markdown(app_subtitle)

        if not st.session_state["cookies_aceptadas"]:
            c1, c2 = st.columns([4, 1])
            c1.info("🍪 **Aviso de Cookies y Privacidad:** Usamos cookies técnicas estrictamente necesarias para mantener tu sesión y gestionar tu pase de prueba gratuita de 7 días.")
            if c2.button("Aceptar Cookies", use_container_width=True, key="btn_cookies_pf"):
                st.session_state["cookies_aceptadas"] = True
                st.rerun()

        tab_reg, tab_google, tab_admin = st.tabs([
            "✉️ Prueba Gratis 7 Días (Con Correo)",
            "🔵 Continuar con Google",
            "🔑 Acceso Administrador",
        ])

        with tab_reg:
            st.markdown("#### Crea tu acceso gratuito por 7 días")
            with st.form("register_email_form_pf"):
                reg_name = st.text_input("Tu Nombre o Alias de Trader", placeholder="Ej. Carlos M.")
                reg_email = st.text_input("Tu Correo Electrónico (para activar tu pase y soporte)", placeholder="tu.correo@ejemplo.com")
                acepta_legal = st.checkbox(
                    "Acepto los Términos de Uso, la Política de Privacidad y el Descargo de Riesgo del software.",
                    value=False,
                )
                submit_reg = st.form_submit_button("Activar Prueba Gratuita de 7 Días", type="primary", use_container_width=True)

                if submit_reg:
                    clean_email = (reg_email or "").strip().lower()
                    if not clean_email or "@" not in clean_email or "." not in clean_email.split("@")[-1]:
                        st.error("❌ Por favor, ingresa un correo electrónico válido.")
                    elif not acepta_legal:
                        st.error("❌ Debes aceptar los Términos de Uso y la Política de Privacidad para continuar.")
                    else:
                        rec = _get_trial_record(project_root, clean_email)
                        expired, days_left = _is_trial_expired(rec)
                        if expired:
                            st.error(f"❌ Tu prueba gratuita de {TRIAL_DAYS} días para `{clean_email}` ya expiró. Contacta soporte para continuar.")
                        else:
                            nombre_final = reg_name.strip() or clean_email.split("@")[0]
                            _save_lead(project_root, nombre_final, clean_email, "Registro Correo", app_title)
                            st.session_state["rol"] = "trial"
                            st.session_state["user_email"] = clean_email
                            st.session_state["user_name"] = nombre_final
                            st.session_state["cookies_aceptadas"] = True
                            st.session_state["trial_days_left"] = days_left
                            st.rerun()

        with tab_google:
            st.markdown("#### Acceso rápido con tu cuenta de Google")
            st.caption("Al continuar con Google, autorizas el uso de tu nombre y correo electrónico exclusivamente para gestionar tu acceso y soporte técnico.")
            if hasattr(st, "login"):
                if st.button("🔵 Iniciar Sesión con Google", type="primary", use_container_width=True, key="btn_google_pf"):
                    try:
                        st.login("google")
                    except Exception:
                        st.info("ℹ️ El inicio con Google está en configuración. Usa la pestaña **Prueba Gratis 7 Días (Con Correo)** para ingresar de inmediato.")
            else:
                st.info("ℹ️ Tu versión de Streamlit no soporta inicio nativo con Google. Usa la pestaña **Prueba Gratis 7 Días (Con Correo)**.")

        with tab_admin:
            st.markdown("#### Ingreso Exclusivo de Administrador")
            with st.form("admin_login_form_pf"):
                pwd_input = st.text_input("Clave de Administrador", type="password")
                submit_login = st.form_submit_button("Ingresar como Administrador", type="primary", use_container_width=True)

                if submit_login:
                    if not admin_pwd:
                        st.error("❌ No se ha configurado ADMIN_PASSWORD en Secrets.")
                    elif hmac.compare_digest(pwd_input.strip(), admin_pwd):
                        st.session_state["rol"] = "admin"
                        st.session_state["user_name"] = "Administrador"
                        st.rerun()
                    else:
                        st.error("❌ Clave de administrador incorrecta.")

        st.markdown("---")
        with st.expander("⚖️ Términos de Uso, Política de Privacidad, Cookies y Descargo de Riesgo", expanded=False):
            st.markdown("""
            - **Naturaleza del Software:** Esta plataforma es una herramienta tecnológica de simulación histórica y auditoría estadística. **No constituye asesoría financiera, recomendación de inversión ni gestión de capital.**
            - **Descargo de Riesgo:** Operar en mercados financieros conlleva un alto nivel de riesgo. Los resultados obtenidos en simulaciones históricas o fuera de muestra no garantizan rendimientos futuros.
            - **Privacidad y Cookies:** Solo recopilamos tu nombre y correo electrónico para gestionar tu período de prueba de 7 días y enviarte soporte técnico. No vendemos ni cedemos tus datos a terceros.
            """)
        st.stop()

    if st.session_state["rol"] == "trial":
        st.markdown("<style>#MainMenu {visibility: hidden;} footer {visibility: hidden;} [data-testid='stToolbar'] {visibility: hidden;}</style>", unsafe_allow_html=True)

    st.sidebar.markdown("---")
    st.sidebar.caption(f"👤 Usuario: **{st.session_state.get('user_name') or st.session_state['rol'].upper()}**")
    if st.session_state.get("user_email"):
        st.sidebar.caption(f"✉️ `{st.session_state['user_email']}`")
    if st.session_state["rol"] == "trial":
        st.sidebar.caption(f"🎟️ Prueba Gratuita ({st.session_state.get('trial_days_left', TRIAL_DAYS)} días restantes)")

    if st.session_state["rol"] == "admin":
        csv_leads = project_root / "data" / "usuarios_registrados.csv"
        if csv_leads.exists():
            st.sidebar.download_button(
                "📥 Descargar Correos Registrados (.csv)",
                _build_sanitized_leads_csv(csv_leads),
                file_name=f"usuarios_{project_root.name}.csv",
                mime="text/csv",
                use_container_width=True,
                key="btn_dl_leads_pf",
            )

    if st.sidebar.button("🚪 Cerrar Sesión", use_container_width=True, key="btn_logout_pf"):
        st.session_state["rol"] = None
        st.session_state["user_email"] = ""
        st.session_state["user_name"] = ""
        try:
            if hasattr(st, "logout") and hasattr(st, "user") and getattr(st.user, "is_logged_in", False):
                st.logout()
        except Exception:
            pass
        st.rerun()
    st.sidebar.markdown("---")
    return st.session_state["rol"]
