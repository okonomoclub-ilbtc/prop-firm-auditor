import os
import csv
from pathlib import Path
from datetime import datetime, timezone
import streamlit as st

def _get_secret(key: str, default: str) -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    if key in os.environ:
        return str(os.environ[key])
    return default

def _save_lead(project_root: Path, nombre: str, email: str, metodo: str, app_name: str) -> None:
    try:
        data_dir = project_root / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        csv_path = data_dir / "usuarios_registrados.csv"
        existe = csv_path.exists()
        if existe and email.lower() in csv_path.read_text(encoding="utf-8").lower():
            return
        with open(csv_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not existe:
                writer.writerow(["fecha_utc", "aplicacion", "nombre", "email", "metodo_acceso", "estado_trial"])
            writer.writerow([datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), app_name, nombre.strip(), email.strip().lower(), metodo, "Trial 7 Dias"])
    except Exception:
        pass

def enforce_auth_gate(app_title: str, app_subtitle: str, project_root: Path) -> str:
    admin_pwd = _get_secret("ADMIN_PASSWORD", "ADMIN2026")
    client_pwd = _get_secret("CLIENT_PASSWORD", "QUANT2026")
    trial_pwd = _get_secret("TRIAL_PASSWORD", "BETA7DIAS")

    if "rol" not in st.session_state:
        st.session_state["rol"] = None
    if "user_email" not in st.session_state:
        st.session_state["user_email"] = ""
    if "user_name" not in st.session_state:
        st.session_state["user_name"] = ""
    if "cookies_aceptadas" not in st.session_state:
        st.session_state["cookies_aceptadas"] = False

    # Verificar inicio de sesion nativo con Google OAuth (st.login)
    try:
        if hasattr(st, "user") and getattr(st.user, "is_logged_in", False):
            g_email = getattr(st.user, "email", "")
            g_name = getattr(st.user, "name", "Trader Google")
            if g_email and st.session_state["rol"] is None:
                st.session_state["rol"] = "trial"
                st.session_state["user_email"] = g_email
                st.session_state["user_name"] = g_name
                _save_lead(project_root, g_name, g_email, "Google OAuth", app_title)
    except Exception:
        pass

    if st.session_state["rol"] is None:
        st.title(f"🛡️ {app_title}")
        st.markdown(app_subtitle)

        if not st.session_state["cookies_aceptadas"]:
            c1, c2 = st.columns([4, 1])
            c1.info("🍪 **Aviso de Cookies y Privacidad:** Usamos cookies técnicas estrictamente necesarias para mantener tu sesión y gestionar tu pase de prueba gratuita de 7 días.")
            if c2.button("Aceptar Cookies", use_container_width=True):
                st.session_state["cookies_aceptadas"] = True
                st.rerun()

        tab_reg, tab_google, tab_key = st.tabs([
            "✉️ Prueba Gratis 7 Días (Con Correo)",
            "🔵 Continuar con Google",
            "🔑 Acceso con Clave Directa"
        ])

        with tab_reg:
            st.markdown("#### Crea tu acceso gratuito por 7 días")
            with st.form("register_email_form"):
                reg_name = st.text_input("Tu Nombre o Alias de Trader", placeholder="Ej. Carlos M.")
                reg_email = st.text_input("Tu Correo Electrónico (para activar tu pase y soporte)", placeholder="tu.correo@ejemplo.com")
                acepta_legal = st.checkbox("Acepto los Términos de Uso, la Política de Privacidad y el Descargo de Riesgo del software.", value=True)
                submit_reg = st.form_submit_button("Activar Prueba Gratuita de 7 Días", type="primary", use_container_width=True)

                if submit_reg:
                    if not reg_email or "@" not in reg_email or "." not in reg_email:
                        st.error("❌ Por favor, ingresa un correo electrónico válido.")
                    elif not acepta_legal:
                        st.error("❌ Debes aceptar los Términos de Uso y la Política de Privacidad para continuar.")
                    else:
                        nombre_final = reg_name.strip() or reg_email.split("@")[0]
                        st.session_state["rol"] = "trial"
                        st.session_state["user_email"] = reg_email.strip().lower()
                        st.session_state["user_name"] = nombre_final
                        st.session_state["cookies_aceptadas"] = True
                        _save_lead(project_root, nombre_final, reg_email, "Registro Correo", app_title)
                        st.rerun()

        with tab_google:
            st.markdown("#### Acceso rápido con tu cuenta de Google")
            st.caption("Al continuar con Google, autorizas el uso de tu nombre y correo electrónico exclusivamente para gestionar tu acceso y soporte técnico.")
            if hasattr(st, "login"):
                if st.button("🔵 Iniciar Sesión con Google", type="primary", use_container_width=True):
                    try:
                        st.login("google")
                    except Exception as err:
                        st.error(f"Detalle técnico OAuth: {err}")
            else:
                st.info("ℹ️ Usa la pestaña **Prueba Gratis 7 Días (Con Correo)** para ingresar de inmediato.")

        with tab_key:
            st.markdown("#### Ingreso con Clave de Administrador, Cliente o Pase Beta")
            with st.form("login_form"):
                pwd_input = st.text_input("Contraseña de Acceso", type="password")
                submit_login = st.form_submit_button("Ingresar", type="primary", use_container_width=True)

                if submit_login:
                    if pwd_input == admin_pwd:
                        st.session_state["rol"] = "admin"
                        st.session_state["user_name"] = "Administrador"
                        st.rerun()
                    elif pwd_input == client_pwd:
                        st.session_state["rol"] = "cliente"
                        st.session_state["user_name"] = "Cliente Pro"
                        st.rerun()
                    elif pwd_input == trial_pwd:
                        st.session_state["rol"] = "trial"
                        st.session_state["user_name"] = "Invitado Beta"
                        st.rerun()
                    else:
                        st.error("❌ Contraseña incorrecta. Verifique sus credenciales.")

        st.markdown("---")
        with st.expander("⚖️ Términos de Uso, Política de Privacidad, Cookies y Descargo de Riesgo", expanded=False):
            st.markdown("""
            - **Naturaleza del Software:** Esta plataforma es una herramienta tecnológica de simulación histórica y auditoría estadística. **No constituye asesoría financiera, recomendación de inversión ni gestión de capital.**
            - **Descargo de Riesgo:** Operar en mercados financieros conlleva un alto nivel de riesgo. Los resultados obtenidos en simulaciones históricas o fuera de muestra no garantizan rendimientos futuros.
            - **Privacidad y Cookies:** Solo recopilamos tu nombre y correo electrónico para gestionar tu licencia o período de prueba de 7 días y enviarte soporte técnico. No vendemos ni cedemos tus datos a terceros.
            """)
        st.stop()

    if st.session_state["rol"] in ("cliente", "trial"):
        st.markdown("<style>#MainMenu {visibility: hidden;} footer {visibility: hidden;} [data-testid='stToolbar'] {visibility: hidden;}</style>", unsafe_allow_html=True)

    st.sidebar.markdown("---")
    st.sidebar.caption(f"👤 Usuario: **{st.session_state.get('user_name') or st.session_state['rol'].upper()}**")
    if st.session_state.get("user_email"):
        st.sidebar.caption(f"✉️ `{st.session_state['user_email']}`")
    if st.session_state["rol"] == "trial":
        st.sidebar.caption("🎟️ Pase de Prueba Gratuita (7 días)")

    if st.session_state["rol"] == "admin":
        csv_leads = project_root / "data" / "usuarios_registrados.csv"
        if csv_leads.exists():
            st.sidebar.download_button(
                "📥 Descargar Correos Registrados (.csv)",
                csv_leads.read_text(encoding="utf-8"),
                file_name=f"usuarios_{project_root.name}.csv",
                mime="text/csv",
                use_container_width=True
            )

    if st.sidebar.button("🚪 Cerrar Sesión", use_container_width=True):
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
