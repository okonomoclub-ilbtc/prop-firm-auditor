"""
Guía interactivo visual: "Gato Cuantitativo Blanco con Lentes".
SVGs vectoriales limpios con animaciones CSS ligeras embebidos como data-URI
para compatibilidad total en Streamlit sin dependencias externas ni riesgo XSS.
"""

import base64
import html
import streamlit as st


_SVG_COMMON_STYLE = """
<style>
  @keyframes pf-float { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-4px); } }
  @keyframes pf-tail  { 0%, 100% { transform: rotate(0deg); } 50% { transform: rotate(10deg); } }
  @keyframes pf-wave  { 0%, 100% { transform: rotate(0deg); } 50% { transform: rotate(-16deg); } }
  @keyframes pf-wobble { 0%, 100% { transform: rotate(-7deg) translateY(2px); } 50% { transform: rotate(7deg) translateY(-1px); } }
  @keyframes pf-sparkle { 0%, 100% { opacity: 0.35; transform: scale(0.85); } 50% { opacity: 1; transform: scale(1.15); } }
  @keyframes pf-nod { 0%, 100% { transform: rotate(0deg); } 50% { transform: rotate(3deg); } }
  @keyframes pf-blink { 0%, 92%, 100% { transform: scaleY(1); } 96% { transform: scaleY(0.12); } }
  .float { animation: pf-float 2.8s ease-in-out infinite; transform-origin: center; }
  .tail { animation: pf-tail 2.2s ease-in-out infinite; transform-origin: 88px 86px; }
  .wave { animation: pf-wave 1.8s ease-in-out infinite; transform-origin: 30px 76px; }
  .wobble { animation: pf-wobble 1.6s ease-in-out infinite; transform-origin: 60px 68px; }
  .sparkle { animation: pf-sparkle 1.4s ease-in-out infinite; transform-origin: center; }
  .nod { animation: pf-nod 2.4s ease-in-out infinite; transform-origin: 60px 58px; }
  .blink { animation: pf-blink 4.2s ease-in-out infinite; transform-origin: 60px 48px; }
</style>
"""


def _svg_guia_inicio() -> str:
    """Gato blanco con lentes curioso, saludando y señalando hacia la guía / subida."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="104" height="104">
  {_SVG_COMMON_STYLE}
  <g class="float">
    <path class="tail" d="M84 86 Q106 82 104 62 Q103 54 96 58" fill="none" stroke="#CBD5E1" stroke-width="7" stroke-linecap="round"/>
    <path class="tail" d="M84 86 Q106 82 104 62 Q103 54 96 58" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round"/>
    <!-- Body -->
    <ellipse cx="60" cy="86" rx="24" ry="22" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
    <ellipse cx="60" cy="90" rx="13" ry="13" fill="#F1F5F9"/>
    <!-- Navy tie -->
    <polygon points="57,72 63,72 65,86 60,92 55,86" fill="#1E3A8A"/>
    <!-- Pointing left paw -->
    <g class="wave">
      <ellipse cx="26" cy="68" rx="9" ry="7" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
      <line x1="17" y1="67" x2="9" y2="62" stroke="#1E3A8A" stroke-width="3" stroke-linecap="round"/>
      <circle cx="8" cy="61" r="2.2" fill="#2563EB"/>
    </g>
    <!-- Right paw -->
    <ellipse cx="80" cy="95" rx="8" ry="6" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
    <!-- Head -->
    <g class="nod">
      <!-- Ears -->
      <polygon points="36,42 32,16 52,30" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" stroke-linejoin="round"/>
      <polygon points="39,37 37,23 48,31" fill="#FBCFE8"/>
      <polygon points="84,42 88,16 68,30" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" stroke-linejoin="round"/>
      <polygon points="81,37 83,23 72,31" fill="#FBCFE8"/>
      <!-- Face -->
      <ellipse cx="60" cy="50" rx="28" ry="24" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
      <!-- Glasses -->
      <circle cx="48" cy="48" r="10" fill="#DBEAFE" fill-opacity="0.35" stroke="#1E3A8A" stroke-width="2.6"/>
      <circle cx="72" cy="48" r="10" fill="#DBEAFE" fill-opacity="0.35" stroke="#1E3A8A" stroke-width="2.6"/>
      <line x1="58" y1="48" x2="62" y2="48" stroke="#1E3A8A" stroke-width="2.6"/>
      <line x1="38" y1="46" x2="32" y2="44" stroke="#1E3A8A" stroke-width="2.2"/>
      <line x1="82" y1="46" x2="88" y2="44" stroke="#1E3A8A" stroke-width="2.2"/>
      <!-- Eyes -->
      <g class="blink">
        <circle cx="48" cy="48" r="3.8" fill="#0F172A"/>
        <circle cx="49.5" cy="46.5" r="1.4" fill="#FFFFFF"/>
        <circle cx="72" cy="48" r="3.8" fill="#0F172A"/>
        <circle cx="73.5" cy="46.5" r="1.4" fill="#FFFFFF"/>
      </g>
      <!-- Nose & smile -->
      <polygon points="57,57 63,57 60,60.5" fill="#F472B6"/>
      <path d="M54 63 Q57 66 60 62 Q63 66 66 63" fill="none" stroke="#334155" stroke-width="1.8" stroke-linecap="round"/>
      <!-- Whiskers -->
      <line x1="25" y1="54" x2="38" y2="56" stroke="#94A3B8" stroke-width="1.3"/>
      <line x1="25" y1="60" x2="38" y2="59" stroke="#94A3B8" stroke-width="1.3"/>
      <line x1="82" y1="56" x2="95" y2="54" stroke="#94A3B8" stroke-width="1.3"/>
      <line x1="82" y1="59" x2="95" y2="60" stroke="#94A3B8" stroke-width="1.3"/>
    </g>
  </g>
</svg>"""


def _svg_analizando() -> str:
    """Gato blanco con lentes revisando libreta con gráfico de líneas."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="104" height="104">
  {_SVG_COMMON_STYLE}
  <g class="float">
    <path class="tail" d="M84 88 Q106 88 106 70" fill="none" stroke="#CBD5E1" stroke-width="7" stroke-linecap="round"/>
    <path class="tail" d="M84 88 Q106 88 106 70" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round"/>
    <!-- Body -->
    <ellipse cx="56" cy="86" rx="23" ry="21" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
    <polygon points="53,72 59,72 61,84 56,89 51,84" fill="#1E3A8A"/>
    <!-- Head slightly tilted analyzing -->
    <g class="nod">
      <polygon points="34,42 30,17 49,30" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" stroke-linejoin="round"/>
      <polygon points="37,37 35,24 45,31" fill="#FBCFE8"/>
      <polygon points="78,42 82,17 63,30" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" stroke-linejoin="round"/>
      <polygon points="75,37 77,24 67,31" fill="#FBCFE8"/>
      <ellipse cx="56" cy="49" rx="27" ry="23" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
      <!-- Thick analytical glasses -->
      <rect x="35" y="39" width="19" height="16" rx="5" fill="#DBEAFE" fill-opacity="0.45" stroke="#0F172A" stroke-width="2.6"/>
      <rect x="58" y="39" width="19" height="16" rx="5" fill="#DBEAFE" fill-opacity="0.45" stroke="#0F172A" stroke-width="2.6"/>
      <line x1="54" y1="46" x2="58" y2="46" stroke="#0F172A" stroke-width="2.6"/>
      <!-- Focused eyes looking at clipboard -->
      <g class="blink">
        <circle cx="47" cy="48" r="3.4" fill="#0F172A"/>
        <circle cx="48.2" cy="46.8" r="1.1" fill="#FFFFFF"/>
        <circle cx="70" cy="48" r="3.4" fill="#0F172A"/>
        <circle cx="71.2" cy="46.8" r="1.1" fill="#FFFFFF"/>
      </g>
      <polygon points="53,57 59,57 56,60" fill="#F472B6"/>
      <path d="M51 63 L61 63" stroke="#334155" stroke-width="1.8" stroke-linecap="round"/>
    </g>
    <!-- Clipboard with mini chart -->
    <g transform="translate(69,62) rotate(-8)">
      <rect x="0" y="0" width="32" height="38" rx="4" fill="#FEFCE8" stroke="#64748B" stroke-width="2"/>
      <rect x="9" y="-4" width="14" height="7" rx="2" fill="#475569"/>
      <polyline points="5,26 11,20 17,23 23,12 28,15" fill="none" stroke="#2563EB" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
      <line x1="5" y1="30" x2="27" y2="30" stroke="#DC2626" stroke-width="1.6" stroke-dasharray="3,2"/>
    </g>
    <!-- Paws holding clipboard -->
    <ellipse cx="70" cy="84" rx="7" ry="5.5" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
  </g>
</svg>"""


def _svg_ups_caida() -> str:
    """Gato tropezando con lentes chuecos y cartel de '¡Ups!'."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="104" height="104">
  {_SVG_COMMON_STYLE}
  <!-- Oops sign -->
  <g transform="translate(68,6) rotate(9)">
    <rect x="0" y="0" width="44" height="24" rx="6" fill="#FEE2E2" stroke="#DC2626" stroke-width="2.2"/>
    <text x="22" y="16" font-family="system-ui, sans-serif" font-size="12" font-weight="800" fill="#991B1B" text-anchor="middle">¡Ups!</text>
  </g>
  <g class="wobble">
    <!-- Little impact lines -->
    <line x1="16" y1="98" x2="26" y2="94" stroke="#F59E0B" stroke-width="2.4" stroke-linecap="round"/>
    <line x1="19" y1="106" x2="30" y2="104" stroke="#F59E0B" stroke-width="2.4" stroke-linecap="round"/>
    <!-- Body tilted falling -->
    <ellipse cx="52" cy="82" rx="22" ry="18" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" transform="rotate(-18 52 82)"/>
    <!-- Paws up -->
    <ellipse cx="26" cy="70" rx="8" ry="6" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
    <ellipse cx="78" cy="78" rx="8" ry="6" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
    <!-- Head -->
    <g transform="rotate(-12 52 50)">
      <polygon points="30,43 24,19 44,31" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" stroke-linejoin="round"/>
      <polygon points="33,38 29,25 41,32" fill="#FBCFE8"/>
      <polygon points="74,43 80,19 60,31" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" stroke-linejoin="round"/>
      <polygon points="71,38 75,25 63,32" fill="#FBCFE8"/>
      <ellipse cx="52" cy="50" rx="26" ry="22" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
      <!-- Crooked glasses -->
      <g transform="rotate(9 52 48)">
        <circle cx="41" cy="48" r="9.5" fill="#FEF3C7" fill-opacity="0.4" stroke="#1E3A8A" stroke-width="2.4"/>
        <circle cx="63" cy="48" r="9.5" fill="#FEF3C7" fill-opacity="0.4" stroke="#1E3A8A" stroke-width="2.4"/>
        <line x1="50.5" y1="48" x2="53.5" y2="48" stroke="#1E3A8A" stroke-width="2.4"/>
      </g>
      <!-- Dizzy X / > < eyes -->
      <path d="M37 45 L44 51 M44 45 L37 51" stroke="#DC2626" stroke-width="2.2" stroke-linecap="round"/>
      <path d="M59 45 L66 51 M66 45 L59 51" stroke="#DC2626" stroke-width="2.2" stroke-linecap="round"/>
      <!-- Surprised O mouth -->
      <polygon points="49,57 55,57 52,60" fill="#F472B6"/>
      <circle cx="52" cy="65" r="3.5" fill="#334155"/>
    </g>
  </g>
</svg>"""


def _svg_veredicto_aprobado() -> str:
    """Gato blanco con lentes celebrando con un trofeo dorado."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="104" height="104">
  {_SVG_COMMON_STYLE}
  <!-- Sparkles -->
  <g class="sparkle">
    <polygon points="18,22 20,27 25,29 20,31 18,36 16,31 11,29 16,27" fill="#F59E0B"/>
    <polygon points="99,18 101,22 105,24 101,26 99,30 97,26 93,24 97,22" fill="#16A34A"/>
  </g>
  <g class="float">
    <path class="tail" d="M78 88 Q100 84 100 62" fill="none" stroke="#CBD5E1" stroke-width="7" stroke-linecap="round"/>
    <path class="tail" d="M78 88 Q100 84 100 62" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="52" cy="87" rx="22" ry="20" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
    <polygon points="49,73 55,73 57,86 52,91 47,86" fill="#16A34A"/>
    <!-- Cheering arm -->
    <g class="wave">
      <ellipse cx="26" cy="70" rx="8" ry="6" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
    </g>
    <!-- Head -->
    <polygon points="30,42 26,18 46,30" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" stroke-linejoin="round"/>
    <polygon points="33,37 31,24 42,31" fill="#FBCFE8"/>
    <polygon points="74,42 78,18 58,30" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2" stroke-linejoin="round"/>
    <polygon points="71,37 73,24 62,31" fill="#FBCFE8"/>
    <ellipse cx="52" cy="50" rx="26" ry="22" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
    <!-- Glasses -->
    <circle cx="41" cy="48" r="9.5" fill="#DCFCE7" fill-opacity="0.45" stroke="#065F46" stroke-width="2.5"/>
    <circle cx="63" cy="48" r="9.5" fill="#DCFCE7" fill-opacity="0.45" stroke="#065F46" stroke-width="2.5"/>
    <line x1="50.5" y1="48" x2="53.5" y2="48" stroke="#065F46" stroke-width="2.5"/>
    <!-- Happy ^ ^ eyes -->
    <path d="M36 50 Q41 42 46 50" fill="none" stroke="#0F172A" stroke-width="2.5" stroke-linecap="round"/>
    <path d="M58 50 Q63 42 68 50" fill="none" stroke="#0F172A" stroke-width="2.5" stroke-linecap="round"/>
    <polygon points="49,56 55,56 52,59.5" fill="#F472B6"/>
    <path d="M44 62 Q52 70 60 62" fill="none" stroke="#065F46" stroke-width="2.2" stroke-linecap="round"/>
    <!-- Trophy -->
    <g transform="translate(76,56)">
      <path d="M6,6 H26 V16 C26,24 20,28 16,28 C12,28 6,24 6,16 Z" fill="#FBBF24" stroke="#B45309" stroke-width="2"/>
      <path d="M6,10 H1 C1,16 3,18 6,18" fill="none" stroke="#B45309" stroke-width="2"/>
      <path d="M26,10 H31 C31,16 29,18 26,18" fill="none" stroke="#B45309" stroke-width="2"/>
      <rect x="13" y="28" width="6" height="6" fill="#D97706"/>
      <rect x="8" y="34" width="16" height="5" rx="2" fill="#92400E"/>
    </g>
    <ellipse cx="76" cy="86" rx="7" ry="5.5" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2"/>
  </g>
</svg>"""


def _svg_veredicto_riesgo() -> str:
    """Gato blanco con lentes, casco de seguridad amarillo y curita en la mejilla."""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="104" height="104">
  {_SVG_COMMON_STYLE}
  <g class="float">
    <path class="tail" d="M84 89 Q104 92 103 78" fill="none" stroke="#CBD5E1" stroke-width="7" stroke-linecap="round"/>
    <path class="tail" d="M84 89 Q104 92 103 78" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="60" cy="88" rx="23" ry="20" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
    <polygon points="57,74 63,74 65,86 60,91 55,86" fill="#B91C1C"/>
    <!-- Head with helmet -->
    <g class="nod">
      <!-- Ears peeking under helmet -->
      <polygon points="34,40 29,21 44,30" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2" stroke-linejoin="round"/>
      <polygon points="86,40 91,21 76,30" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2" stroke-linejoin="round"/>
      <!-- Face -->
      <ellipse cx="60" cy="54" rx="26" ry="22" fill="#FFFFFF" stroke="#94A3B8" stroke-width="2.2"/>
      <!-- Yellow safety helmet -->
      <path d="M32 42 C32 22 44 16 60 16 C76 16 88 22 88 42 Z" fill="#FACC15" stroke="#A16207" stroke-width="2.2"/>
      <rect x="27" y="40" width="66" height="6" rx="3" fill="#EAB308" stroke="#A16207" stroke-width="2"/>
      <line x1="60" y1="16" x2="60" y2="39" stroke="#FEF08A" stroke-width="3"/>
      <!-- Glasses -->
      <circle cx="49" cy="54" r="9.5" fill="#FEE2E2" fill-opacity="0.35" stroke="#1E3A8A" stroke-width="2.4"/>
      <circle cx="71" cy="54" r="9.5" fill="#FEE2E2" fill-opacity="0.35" stroke="#1E3A8A" stroke-width="2.4"/>
      <line x1="58.5" y1="54" x2="61.5" y2="54" stroke="#1E3A8A" stroke-width="2.4"/>
      <!-- Determined worried eyes -->
      <g class="blink">
        <circle cx="49" cy="54" r="3.4" fill="#0F172A"/>
        <circle cx="50" cy="52.8" r="1.2" fill="#FFFFFF"/>
        <circle cx="71" cy="54" r="3.4" fill="#0F172A"/>
        <circle cx="72" cy="52.8" r="1.2" fill="#FFFFFF"/>
      </g>
      <polygon points="57,62 63,62 60,65" fill="#F472B6"/>
      <path d="M53 69 Q60 65 67 69" fill="none" stroke="#334155" stroke-width="1.9" stroke-linecap="round"/>
      <!-- Band-aid on cheek -->
      <g transform="translate(71,62) rotate(-20)">
        <rect x="0" y="0" width="14" height="7" rx="3" fill="#FDE68A" stroke="#D97706" stroke-width="1.2"/>
        <rect x="5" y="1" width="4" height="5" fill="#FEF3C7"/>
      </g>
    </g>
  </g>
</svg>"""


def _svg_to_data_uri(svg_markup: str) -> str:
    b64 = base64.b64encode(svg_markup.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


_THEMES = {
    "guia_inicio": {
        "bg": "#EFF6FF",
        "border": "#93C5FD",
        "title_color": "#1E3A8A",
        "text_color": "#1E40AF",
        "badge": "GUÍA CUANTITATIVO",
        "svg": _svg_guia_inicio,
    },
    "analizando": {
        "bg": "#F8FAFC",
        "border": "#94A3B8",
        "title_color": "#0F172A",
        "text_color": "#334155",
        "badge": "REVISIÓN DE REGLAS",
        "svg": _svg_analizando,
    },
    "ups_caida": {
        "bg": "#FEF2F2",
        "border": "#FCA5A5",
        "title_color": "#991B1B",
        "text_color": "#7F1D1D",
        "badge": "AYUDA DE ARCHIVO",
        "svg": _svg_ups_caida,
    },
    "veredicto_ok": {
        "bg": "#ECFDF5",
        "border": "#6EE7B7",
        "title_color": "#065F46",
        "text_color": "#064E3B",
        "badge": "DICTAMEN EN LENGUAJE HUMANO",
        "svg": _svg_veredicto_aprobado,
    },
    "veredicto_riesgo": {
        "bg": "#FFFBEB",
        "border": "#FCD34D",
        "title_color": "#92400E",
        "text_color": "#78350F",
        "badge": "ALERTA DE PROTECCIÓN",
        "svg": _svg_veredicto_riesgo,
    },
}


def render_mascot_card(state: str, title: str, message: str, passed: bool | None = None) -> None:
    """Renderiza al Gato Cuantitativo Blanco con Lentes flotando sin fondo en el panel."""
    if state == "veredicto":
        theme_key = "veredicto_ok" if passed else "veredicto_riesgo"
    else:
        theme_key = state if state in _THEMES else "guia_inicio"

    theme = _THEMES[theme_key]
    img_uri = _svg_to_data_uri(theme["svg"]())
    safe_title = html.escape(str(title))
    safe_msg = html.escape(str(message))

    accent_map = {
        "guia_inicio": ("#38bdf8", "GUÍA INICIAL"),
        "analizando": ("#a78bfa", "REVISIÓN DE REGLAS"),
        "ups_caida": ("#f59e0b", "¡UPS! REVISAR ARCHIVO"),
        "veredicto_ok": ("#10b981", "VEREDICTO APROBADO"),
        "veredicto_riesgo": ("#ef4444", "ALERTA DE PROTECCIÓN"),
    }
    accent, badge_clean = accent_map.get(theme_key, ("#38bdf8", "COPILOTO PROPPAWLAB"))

    card_html = f"""
    <div style="
        display: flex;
        align-items: center;
        gap: 14px;
        background: transparent;
        padding: 4px 2px;
        margin: 6px 0 14px 0;
    ">
        <img src="{img_uri}" alt="Gato Cuantitativo PropPawLab" style="
            width: 84px;
            height: 84px;
            flex-shrink: 0;
            filter: drop-shadow(0 6px 12px rgba(0, 0, 0, 0.35));
        "/>
        <div style="
            min-width: 0;
            flex: 1;
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid {accent}55;
            border-left: 3px solid {accent};
            border-radius: 14px;
            padding: 10px 16px;
        ">
            <div style="font-size: 0.70rem; font-weight: 800; letter-spacing: 0.06em; color: {accent}; margin-bottom: 2px;">
                🐱 {badge_clean}
            </div>
            <div style="font-size: 1.00rem; font-weight: 700; color: {accent}; margin-bottom: 3px;">
                {safe_title}
            </div>
            <div style="font-size: 0.88rem; line-height: 1.42; opacity: 0.92;">
                {safe_msg}
            </div>
        </div>
    </div>
    """
    st.markdown(card_html, unsafe_allow_html=True)
