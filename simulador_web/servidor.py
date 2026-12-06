# -*- coding: utf-8 -*-
"""
Simulador Web - Casa Domótica SUN CLUB / Haricot Vert
=====================================================
Servidor Flask que muestra una casita de munecas ilustrada (estilo Haricot
Vert) con el branding SUN CLUB. La red neuronal decide el estado de las
luces, el calefactor, el aire acondicionado, la ventana y la alarma a
partir de los sensores y del modo dia/noche.

La interfaz permite:
  - Cambiar entre dia y noche.
  - Elegir el clima (soleado, lluvia, nieve, normal) que recibe la red.
  - Simular las lecturas de los sensores (temperatura, luz, humedad y
    movimiento) cuando no hay Arduino conectado.
  - Ver las decisiones de la red neuronal en tiempo real.

Flujo real: Arduino/ESP32 -> red neuronal (6-12-5) -> POST /comando.

Uso:
    python servidor.py
    Navegador: http://localhost:5001
"""

import os
import sys
import time

from flask import Flask, render_template_string, request, jsonify

# Permitir importar la red neuronal que vive en codigo/python
RUTA_PYTHON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python")
if RUTA_PYTHON not in sys.path:
    sys.path.insert(0, RUTA_PYTHON)

from red_neuronal import decidir, resumen_modelo

app = Flask(__name__)

ACTUADORES = ("luz_encendida", "calefactor", "aire", "ventana_abierta", "alarma")
SENSORES = ("temperatura", "humedad", "luz", "movimiento")
CLIMAS = ("soleado", "lluvia", "nieve", "normal")

# Lecturas iniciales de la demostracion: de dia, templado y con luz
SENSORES_INICIALES = {
    "temperatura": 24.0,
    "humedad": 55.0,
    "luz": 720,
    "movimiento": 0,
}

# Ultimo estado conocido de la casa
estado_actual = {
    "modo": "dia",
    "clima": "soleado",
    **SENSORES_INICIALES,
    "luz_encendida": False,
    "calefactor": False,
    "aire": False,
    "ventana_abierta": True,
    "alarma": False,
    "accion": "decision_red_neuronal",
    "origen": "demo",
    "timestamp": 0,
}

INFO_RED = resumen_modelo()

# Control de frecuencia de los mensajes de consola: a 10 lecturas/segundo,
# imprimir cada una saturaria la terminal y frenaria el servidor. Se imprime
# como maximo cada 0.5 s.
_INTERVALO_LOG = 0.5
_ultimo_log_arduino = 0.0
_ultimo_log_esp32 = 0.0


def decidir_actuadores(datos, modo=None, clima=None):
    """Ejecuta la red neuronal con las lecturas, el modo y el clima indicado."""
    es_dia = (modo or datos.get("modo", "dia")) == "dia"
    clima_usar = clima or datos.get("clima", "soleado")
    return decidir(
        datos["temperatura"],
        datos["humedad"],
        datos["luz"],
        datos["movimiento"],
        es_dia,
        clima_usar,
    )


def _aplicar_decision(nuevo):
    """Calcula y asigna el estado de todos los actuadores."""
    decision = decidir_actuadores(nuevo)
    for nombre in ACTUADORES:
        nuevo[nombre] = bool(decision[nombre])
    return nuevo


def _leer_sensores(datos, destino):
    """Copia y valida las lecturas de sensores recibidas por HTTP."""
    for clave in SENSORES:
        if clave in datos and datos[clave] is not None:
            valor = float(datos[clave])
            if clave == "temperatura":
                valor = min(max(valor, -10.0), 60.0)
            elif clave == "humedad":
                valor = min(max(valor, 0.0), 100.0)
            elif clave == "luz":
                valor = min(max(valor, 0.0), 1023.0)
            elif clave == "movimiento":
                valor = 1 if valor else 0
            destino[clave] = int(valor) if clave == "movimiento" else round(valor, 1)

    if "clima" in datos and datos["clima"] in CLIMAS:
        destino["clima"] = datos["clima"]

    return destino


# Estado inicial calculado por la red neuronal (modo dia)
estado_actual = _aplicar_decision(estado_actual)

HTML_CASA = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Casa Domótica</title>
<style>
  :root{
    --pistachio:#DAE097; --peony:#E9ACC8; --cream:#FCF7E7; --cloud:#BFD1F4;
    --green:#C9E667; --pink:#DA74A3; --sun:#F4D77A; --sky:#94B2ED;
    --poppy:#E8837A; --purple:#6D3A52; --orange:#F8B553; --storm:#5E6A7A;
    --ink:#4E5A68; --muted:#A79C86; --line:#EDE3CB; --paper:#FFFDF7;
    --sans:'Century Gothic','Poppins','Trebuchet MS','Segoe UI',sans-serif;
    --script:'Lucida Handwriting','Segoe Script','Brush Script MT',cursive;
  }
  *{box-sizing:border-box}
  html,body{margin:0}
  body{
    min-height:100vh; background:var(--cream); color:var(--ink);
    font-family:var(--sans); -webkit-font-smoothing:antialiased;
    padding:clamp(16px,2.6vw,30px) clamp(12px,3vw,28px) 34px;
    display:flex; flex-direction:column; align-items:center;
    transition:background-color .7s ease, color .7s ease;
  }
  body.noche{background:#2C2947; color:#EDE6DA}
  body.noche .wordmark{color:#CBDE84}
  body.noche .tagline{color:#F0DCEB}
  body.noche .subline{color:#C9BFD8}
  body.noche footer{color:#B4A9C8}
  body.noche footer b{color:#CBDE84}
  body.noche .panel{box-shadow:0 26px 70px -28px rgba(0,0,0,.7)}
  .shell{width:100%; max-width:1080px; margin:0 auto}

  /* ---------- Cabecera SUN CLUB ---------- */
  .brand{display:flex; flex-direction:column; align-items:center; text-align:center; gap:7px}
  .lockup{display:flex; align-items:center; gap:8px}
  .wordmark{
    font-family:Georgia,'Times New Roman',serif; font-weight:700;
    font-size:clamp(38px,5vw,54px); line-height:.82; letter-spacing:.01em;
    color:#B4C96D; text-align:left;
  }
  .wordmark span{display:block}
  .logomark{width:clamp(62px,8.4vw,82px); height:auto; margin-left:2px}
  .tagline{
    margin:5px 0 0; font-size:clamp(10px,1.2vw,12px); letter-spacing:.34em;
    font-weight:700; color:var(--purple); text-transform:uppercase;
  }
  .subline{margin:0; font-size:11.5px; letter-spacing:.05em; color:#948B79}

  /* ---------- Escena de la casita ---------- */
  .scene{width:min(930px,100%); margin:2px auto 0}
  .casa{display:block; width:100%; height:auto}
  .rotulo{
    font-family:var(--script); font-size:42px; fill:#C2A26A; opacity:.92;
  }

  /* ---------- Ventana animada ---------- */
  .ventana .hoja{
    transform-box:fill-box;
    transition:transform .95s cubic-bezier(.22,.8,.25,1);
  }
  .ventana .hoja.izq{transform-origin:0% 50%}
  .ventana .hoja.der{transform-origin:100% 50%}
  .ventana.abierta .hoja.izq{transform:scaleX(.16) skewY(5deg)}
  .ventana.abierta .hoja.der{transform:scaleX(.16) skewY(-5deg)}
  .ventana .sol-abierto{opacity:0; transition:opacity .45s ease .3s}
  .ventana.abierta .sol-abierto{opacity:1}
  .ventana .cortina-i,.ventana .cortina-d{
    transform-box:fill-box; transition:transform .85s cubic-bezier(.22,.8,.25,1);
  }
  .ventana .cortina-i{transform-origin:0% 50%}
  .ventana .cortina-d{transform-origin:100% 50%}
  .ventana.abierta .cortina-i{transform:translateX(-30px)}
  .ventana.abierta .cortina-d{transform:translateX(30px)}
  .ventana.abierta{filter:drop-shadow(0 0 12px rgba(255,243,196,.9))}

  /* ---------- Lampara ---------- */
  #haloSala{opacity:0; transition:opacity .7s ease}
  #casa.luz-encendida #haloSala{opacity:1}
  #casa .calidez{opacity:0; transition:opacity .7s ease}
  #casa.luz-encendida .calidez{opacity:.16}
  #casa .pantalla{transition:fill .5s ease}
  #casa.luz-encendida .pantalla{fill:#F4D77A}
  #casa .bombilla{transition:fill .5s ease, filter .5s ease}
  #casa.luz-encendida .bombilla{fill:#FFF7CE; filter:drop-shadow(0 0 10px #F4D77A)}

  /* ---------- Dia / noche ---------- */
  #casa .solo-dia{opacity:1; transition:opacity .6s ease}
  #casa .solo-noche{opacity:0; transition:opacity .6s ease}
  #casa.noche .solo-dia{opacity:0}
  #casa.noche .solo-noche{opacity:1}
  #casa.noche .flores-fondo{opacity:.12}
  .ventana .cielo-dia{opacity:1; transition:opacity .6s ease}
  .ventana .cielo-noche{opacity:0; transition:opacity .6s ease}
  #casa.noche .ventana .cielo-dia{opacity:0}
  #casa.noche .ventana .cielo-noche{opacity:1}
  .ventana .luna-abierta{opacity:0; transition:opacity .45s ease .3s}
  #casa.noche .ventana.abierta .luna-abierta{opacity:1}
  #casa.noche .ventana .sol-abierto{opacity:0}
  #casa .estrella{animation:titilar 3.2s ease-in-out infinite}
  #casa .estrella:nth-of-type(2n){animation-delay:1.1s}
  #casa .estrella:nth-of-type(3n){animation-delay:2s}
  @keyframes titilar{0%,100%{opacity:.25}50%{opacity:1}}

  /* ---------- Clima: lluvia y nieve ---------- */
  body.clima-lluvia{background:#E8EBEF}
  body.clima-nieve{background:#EAF1FA}
  body.noche.clima-lluvia{background:#262A3D}
  body.noche.clima-nieve{background:#2B304A}

  #casa .clima-capa{opacity:0; transition:opacity .7s ease; pointer-events:none}
  #casa.clima-lluvia .clima-lluvia{opacity:1}
  #casa.clima-nieve .clima-nieve{opacity:1}

  #casa .gota{
    stroke:#6B97C9; stroke-width:2.2; stroke-linecap:round;
    animation:caerLluvia 1.05s linear infinite;
  }
  @keyframes caerLluvia{
    0%{transform:translateY(-80px); opacity:0}
    14%{opacity:.95}
    100%{transform:translateY(670px); opacity:.12}
  }

  #casa .copo{
    fill:#FFFFFF; stroke:#C9DCF0; stroke-width:.7;
    animation:caerNieve 6.5s linear infinite;
    filter:drop-shadow(0 1px 1.6px rgba(110,140,180,.45));
  }
  @keyframes caerNieve{
    0%{transform:translate(0,-70px); opacity:0}
    12%{opacity:1}
    50%{transform:translate(18px,300px); opacity:.95}
    100%{transform:translate(-8px,670px); opacity:0}
  }

  @media (prefers-reduced-motion: reduce){
    #casa .gota, #casa .copo{animation:none; opacity:.5}
  }

  /* ---------- Calefactor ---------- */
  #casa .calefactor .brillo-calor{opacity:0; transition:opacity .6s ease}
  #casa.calefactor-on .calefactor .brillo-calor{opacity:1}
  #casa .calefactor .resistencia{fill:#C2C9D2; transition:fill .45s ease}
  #casa.calefactor-on .calefactor .resistencia{fill:#F08A5D}
  #casa .calefactor .onda-calor{opacity:0}
  #casa.calefactor-on .calefactor .onda-calor{animation:subirCalor 1.6s ease-in-out infinite}
  #casa.calefactor-on .calefactor .onda-calor:nth-of-type(2){animation-delay:.45s}
  @keyframes subirCalor{
    0%{opacity:0; transform:translateY(4px)}
    25%{opacity:.85}
    100%{opacity:0; transform:translateY(-16px)}
  }

  /* ---------- Aire acondicionado ---------- */
  #casa .aire .brillo-aire{opacity:0; transition:opacity .6s ease}
  #casa.aire-on .aire .brillo-aire{opacity:1}
  #casa .aire .lampara-aire{fill:#D7DDE4; transition:fill .45s ease}
  #casa.aire-on .aire .lampara-aire{fill:#7FB3E8}
  #casa .aire .flujo{opacity:0}
  #casa.aire-on .aire .flujo{animation:soplarAire 1.5s linear infinite}
  #casa.aire-on .aire .flujo:nth-of-type(2){animation-delay:.35s}
  #casa.aire-on .aire .flujo:nth-of-type(3){animation-delay:.7s}
  @keyframes soplarAire{
    0%{opacity:0; transform:translateY(-2px)}
    30%{opacity:.9}
    100%{opacity:0; transform:translateY(14px)}
  }

  /* ---------- Alarma ---------- */
  #casa .alarma .glow{opacity:0}
  #casa .alarma .anillo{opacity:0; transform-box:fill-box; transform-origin:center}
  #casa.alarma-activa .alarma .glow{animation:pulsoAlarma .85s ease-in-out infinite alternate}
  #casa.alarma-activa .alarma .domo{animation:domoAlarma .5s ease-in-out infinite alternate}
  #casa.alarma-activa .alarma .anillo{animation:anilloAlarma 1.15s ease-out infinite}
  @keyframes pulsoAlarma{from{opacity:.25}to{opacity:1}}
  @keyframes domoAlarma{from{fill:#E8837A}to{fill:#FFD3C7}}
  @keyframes anilloAlarma{from{opacity:.9; transform:scale(.55)}to{opacity:0; transform:scale(1.9)}}

  /* ---------- Panel inferior ---------- */
  .panel{
    width:min(1052px,100%); margin:clamp(4px,1.4vw,14px) auto 0;
    display:grid; grid-template-columns:.97fr 1.12fr 1.36fr;
    background:var(--paper); border:1px solid var(--line);
    border-radius:22px; box-shadow:0 26px 60px -40px rgba(109,58,82,.6);
    overflow:hidden;
  }
  .panel > section{padding:15px 22px}
  .panel > section + section{border-left:1px solid #F2E9D4}
  .eyebrow{
    display:block; font-size:9px; letter-spacing:.3em; text-transform:uppercase;
    color:var(--muted); font-weight:700; margin-bottom:8px;
  }
  .estado-titulo{
    margin:0; font-size:clamp(16px,1.7vw,19px); font-weight:700;
    color:var(--purple); line-height:1.2;
  }
  .estado-detalle{margin:3px 0 9px; font-size:11.5px; color:#8B8578; min-height:15px}
  .pill{
    display:inline-flex; align-items:center; gap:6px; font-size:10.5px;
    font-weight:700; padding:5px 11px; border-radius:999px;
    background:#F4F1E4; color:var(--storm);
  }
  .pill::before{content:''; width:6px; height:6px; border-radius:50%; background:currentColor; opacity:.7}
  .pill.cloud{background:#E9F1FE; color:#4D6CA8}
  .pill.pist{background:#F1F6DC; color:#71873A}
  .pill.sun{background:#FDF1CD; color:#9A7A16}
  .pill.poppy{background:#FBE4E0; color:#B4534A}

  .sensores{display:grid; grid-template-columns:1fr 1fr; gap:7px}
  .sensor{
    display:flex; align-items:center; gap:9px; padding:6px 10px;
    border-radius:12px; background:#FDFBF3; border:1px solid #F1EAD6;
  }
  .sensor svg{width:17px; height:17px; flex:none}
  .sensor .txt{display:flex; flex-direction:column; line-height:1.15; min-width:0}
  .sensor .lbl{font-size:8.5px; letter-spacing:.13em; text-transform:uppercase; color:var(--muted); font-weight:700}
  .sensor .val{font-size:13.5px; font-weight:700; color:var(--purple); white-space:nowrap}

  .chips{display:flex; flex-wrap:wrap; gap:5px; margin:8px 0 9px}
  .chip{
    display:inline-flex; align-items:center; gap:5px; font-size:9.5px;
    font-weight:700; padding:4px 8px; border-radius:999px;
    background:#F4F1E4; color:#8B8474; border:1px solid #ECE5D2;
    transition:background .3s ease, color .3s ease, border-color .3s ease;
  }
  .chip::before{content:''; width:6px; height:6px; border-radius:50%; background:currentColor; opacity:.45}
  .chip.on{background:#EDF5D8; color:#5F7A2C; border-color:#DCE9BC}
  .chip.on::before{opacity:1}
  .chip.on.luz{background:#FDF1CD; color:#96761A; border-color:#F3E2AB}
  .chip.on.aire{background:#E9F1FE; color:#3F63A6; border-color:#D4E3FA}
  .chip.on.calef{background:#FBE7DA; color:#B4603A; border-color:#F5D6C3}
  .chip.on.alarma{background:#FBE4E0; color:#B4534A; border-color:#F5CFC9}

  .modo{display:flex; gap:4px; padding:3px; background:#F4F1E4; border-radius:11px; margin-bottom:9px}
  .modo button{
    flex:1; font-family:inherit; font-size:10.5px; font-weight:700; color:#948B79;
    background:transparent; border:0; border-radius:8px; padding:5px 4px;
    cursor:pointer; transition:background .2s ease, color .2s ease, box-shadow .2s ease;
  }
  .modo button:hover{color:var(--purple)}
  .modo button.activo{background:#FFFDF6; color:var(--purple); box-shadow:0 3px 10px -6px rgba(109,58,82,.8)}
  .modo button:focus-visible{outline:2px solid var(--sky); outline-offset:1px}

  .clima{display:flex; gap:4px; padding:3px; background:#F4F1E4; border-radius:11px; margin-bottom:9px}
  .clima button{
    flex:1; font-family:inherit; font-size:10.5px; font-weight:700; color:#948B79;
    background:transparent; border:0; border-radius:8px; padding:5px 4px;
    cursor:pointer; transition:background .2s ease, color .2s ease, box-shadow .2s ease;
  }
  .clima button:hover{color:var(--purple)}
  .clima button.activo{background:#FFFDF6; color:var(--purple); box-shadow:0 3px 10px -6px rgba(109,58,82,.8)}
  .clima button:focus-visible{outline:2px solid var(--sky); outline-offset:1px}

  .controles{display:grid; grid-template-columns:1fr 1fr; gap:7px 12px}
  .control{display:flex; flex-direction:column; gap:1px; min-width:0}
  .control .fila{display:flex; justify-content:space-between; align-items:baseline; gap:4px}
  .control .fila span{font-size:8px; letter-spacing:.12em; text-transform:uppercase; color:var(--muted); font-weight:700}
  .control .fila b{font-size:10.5px; color:var(--purple); white-space:nowrap}
  .control input[type=range]{width:100%; height:14px; accent-color:#DA74A3; cursor:pointer}
  .control.mov{grid-column:1/-1; flex-direction:row; align-items:center; justify-content:space-between;
    margin-top:1px; padding:2px 2px 0}
  .control.mov span{font-size:10px; font-weight:700; color:#7E7668}
  .control.mov input{width:16px; height:16px; accent-color:#DA74A3; cursor:pointer}
  .control.ancho{grid-column:1/-1}

  .reset-boton{
    grid-column:1/-1; width:100%; margin-top:9px; font-family:inherit; font-size:10px;
    font-weight:700; color:#857C6A; background:transparent; border:1px dashed #D6CCB2;
    border-radius:9px; padding:5px; cursor:pointer;
    transition:background .2s ease, color .2s ease;
  }
  .reset-boton:hover{background:#FBF7EA; color:#7E7668}
  .reset-boton:focus-visible{outline:2px solid var(--sky); outline-offset:2px}

  footer{
    margin-top:16px; font-size:10px; letter-spacing:.17em; text-transform:uppercase;
    color:var(--muted); text-align:center; line-height:1.9;
  }
  footer b{color:#B4C96D; font-weight:700}

  @media (max-width:900px){
    .panel{grid-template-columns:1fr}
    .panel > section + section{border-left:none; border-top:1px solid #F2E9D4}
    .sensores{grid-template-columns:1fr 1fr 1fr 1fr}
  }
  @media (max-width:620px){
    .sensores{grid-template-columns:1fr 1fr}
    .rotulo{font-size:44px}
  }
</style>
</head>
<body>

<header class="brand">
  <div class="lockup">
    <div class="wordmark"><span>SUN</span><span>CLUB</span></div>
    <svg class="logomark" viewBox="0 0 120 120" aria-hidden="true">
      <defs>
        <path id="aroLogo" d="M60,60 m-43,0 a43,43 0 1,1 86,0 a43,43 0 1,1 -86,0"/>
      </defs>
      <circle cx="60" cy="60" r="55" fill="#FFFDF7" stroke="#DAE097" stroke-width="2"/>
      <circle cx="60" cy="60" r="47" fill="none" stroke="#E9ACC8" stroke-width="2" stroke-dasharray="4 5"/>
      <text font-family="Century Gothic, Segoe UI, sans-serif" font-size="10.5"
            font-weight="700" letter-spacing="2.6" fill="#6D3A52">
        <textPath href="#aroLogo" startOffset="4%">JACKIE · CRUZ · JACKIE · CRUZ ·</textPath>
      </text>
      <g transform="translate(60,60)">
        <g fill="#DA74A3">
          <ellipse cx="0" cy="-15" rx="7" ry="11"/>
          <ellipse cx="0" cy="-15" rx="7" ry="11" transform="rotate(45)"/>
          <ellipse cx="0" cy="-15" rx="7" ry="11" transform="rotate(90)"/>
          <ellipse cx="0" cy="-15" rx="7" ry="11" transform="rotate(135)"/>
          <ellipse cx="0" cy="-15" rx="7" ry="11" transform="rotate(180)"/>
          <ellipse cx="0" cy="-15" rx="7" ry="11" transform="rotate(225)"/>
          <ellipse cx="0" cy="-15" rx="7" ry="11" transform="rotate(270)"/>
          <ellipse cx="0" cy="-15" rx="7" ry="11" transform="rotate(315)"/>
        </g>
        <circle r="9" fill="#F4D77A"/>
        <circle r="4.5" fill="#E8837A"/>
      </g>
    </svg>
  </div>
  <p class="tagline">Casa domótica inteligente</p>
  <p class="subline">Arduino · Inteligencia Artificial · Simulador web</p>
</header>

<main class="shell">
  <div class="scene">
    <svg class="casa" id="casa" viewBox="30 80 940 630" role="img" aria-labelledby="tituloCasa">
      <title id="tituloCasa">Casita de munecas inteligente</title>
      <defs>
        <linearGradient id="cielo" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#DDEFFB"/><stop offset="1" stop-color="#A9CFEA"/>
        </linearGradient>
        <linearGradient id="cieloNoche" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#2E2A50"/><stop offset="1" stop-color="#6A60A0"/>
        </linearGradient>
        <radialGradient id="calorNaranja">
          <stop offset="0" stop-color="#F8B553" stop-opacity=".85"/>
          <stop offset="1" stop-color="#F8B553" stop-opacity="0"/>
        </radialGradient>
        <radialGradient id="frioAzul">
          <stop offset="0" stop-color="#94B2ED" stop-opacity=".8"/>
          <stop offset="1" stop-color="#94B2ED" stop-opacity="0"/>
        </radialGradient>
        <mask id="mascaraLuna">
          <rect x="0" y="0" width="116" height="140" fill="#000"/>
          <circle cx="70" cy="42" r="12" fill="#fff"/>
          <circle cx="77" cy="37" r="10" fill="#000"/>
        </mask>
        <mask id="mascaraLunaExterior" maskUnits="userSpaceOnUse" x="856" y="84" width="56" height="56">
          <circle cx="884" cy="112" r="19" fill="#fff"/>
          <circle cx="895" cy="104" r="16" fill="#000"/>
        </mask>
        <linearGradient id="cristal" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#F4FAFE"/><stop offset=".55" stop-color="#E1EFFA"/><stop offset="1" stop-color="#CFE5F4"/>
        </linearGradient>
        <radialGradient id="brillo">
          <stop offset="0" stop-color="#FFF6D2" stop-opacity=".95"/>
          <stop offset=".45" stop-color="#F4D77A" stop-opacity=".55"/>
          <stop offset="1" stop-color="#F4D77A" stop-opacity="0"/>
        </radialGradient>
        <radialGradient id="alarmaRojo">
          <stop offset="0" stop-color="#FF8A76" stop-opacity=".9"/>
          <stop offset="1" stop-color="#E8837A" stop-opacity="0"/>
        </radialGradient>
        <clipPath id="clipVentana">
          <rect x="4" y="4" width="108" height="132" rx="2"/>
        </clipPath>

        <pattern id="papelDormitorio" width="38" height="38" patternUnits="userSpaceOnUse">
          <rect width="38" height="38" fill="#FBF2C8"/>
          <g transform="translate(10,10)" fill="#F08A5D">
            <circle cx="0" cy="-3.1" r="1.9"/><circle cx="2.9" cy="-1" r="1.9"/><circle cx="1.8" cy="2.6" r="1.9"/>
            <circle cx="-1.8" cy="2.6" r="1.9"/><circle cx="-2.9" cy="-1" r="1.9"/>
            <circle r="1.4" fill="#F4D77A"/>
          </g>
          <g transform="translate(29,29)" fill="#E9ACC8">
            <circle cx="0" cy="-3" r="1.8"/><circle cx="2.8" cy="-1" r="1.8"/><circle cx="1.7" cy="2.4" r="1.8"/>
            <circle cx="-1.7" cy="2.4" r="1.8"/><circle cx="-2.8" cy="-1" r="1.8"/>
            <circle r="1.3" fill="#FFF6E6"/>
          </g>
          <circle cx="29" cy="8" r="1.1" fill="#9DB86A"/>
          <circle cx="10" cy="29" r="1.1" fill="#9DB86A"/>
          <path d="M22 17 q3 -3 6 0" stroke="#9DB86A" stroke-width="1" fill="none"/>
        </pattern>

        <pattern id="papelSala" width="24" height="24" patternUnits="userSpaceOnUse">
          <rect width="24" height="24" fill="#F6CBD8"/>
          <circle cx="6" cy="6" r="1.5" fill="#C9789A" opacity=".75"/>
          <circle cx="18" cy="18" r="1.5" fill="#C9789A" opacity=".75"/>
          <circle cx="18" cy="6" r=".9" fill="#FFF6E6"/>
          <circle cx="6" cy="18" r=".9" fill="#FFF6E6"/>
        </pattern>

        <pattern id="papelComedor" width="16" height="16" patternUnits="userSpaceOnUse">
          <rect width="16" height="16" fill="#EAF3F8"/>
          <line x1="0" y1="0" x2="0" y2="16" stroke="#DCEAF2" stroke-width="1.4"/>
        </pattern>

        <pattern id="papelCocina" width="24" height="24" patternUnits="userSpaceOnUse">
          <rect width="24" height="24" fill="#D2E4AB"/>
          <rect x="9" width="7" height="24" fill="#C4DA96"/>
          <line x1="9" y1="0" x2="9" y2="24" stroke="#EDF5DA" stroke-width=".9" opacity=".8"/>
          <line x1="16" y1="0" x2="16" y2="24" stroke="#EDF5DA" stroke-width=".9" opacity=".8"/>
        </pattern>

        <pattern id="pisoMadera" width="44" height="22" patternUnits="userSpaceOnUse">
          <rect width="44" height="22" fill="#F4E6CC"/>
          <line x1="0" y1="11" x2="44" y2="11" stroke="#E7D3B0" stroke-width="1"/>
          <line x1="22" y1="0" x2="22" y2="11" stroke="#E7D3B0" stroke-width="1"/>
          <line x1="0" y1="11" x2="0" y2="22" stroke="#E7D3B0" stroke-width="1"/>
        </pattern>

        <pattern id="pisoCocina" width="22" height="22" patternUnits="userSpaceOnUse">
          <rect width="22" height="22" fill="#F1E9D8"/>
          <rect width="11" height="11" fill="#E7DCC6"/>
          <rect x="11" y="11" width="11" height="11" fill="#E7DCC6"/>
        </pattern>

        <pattern id="encaje" width="30" height="14" patternUnits="userSpaceOnUse">
          <path d="M0 1.5 A7.5 7.5 0 0 0 15 1.5 A7.5 7.5 0 0 0 30 1.5"
                fill="none" stroke="#DB8F70" stroke-width="1.5" stroke-linecap="round"/>
          <circle cx="15" cy="11" r="1.3" fill="#DB8F70"/>
        </pattern>

        <g id="florRosa">
          <g fill="#DA74A3">
            <ellipse cx="0" cy="-22" rx="9" ry="15"/>
            <ellipse cx="0" cy="-22" rx="9" ry="15" transform="rotate(45)"/>
            <ellipse cx="0" cy="-22" rx="9" ry="15" transform="rotate(90)"/>
            <ellipse cx="0" cy="-22" rx="9" ry="15" transform="rotate(135)"/>
            <ellipse cx="0" cy="-22" rx="9" ry="15" transform="rotate(180)"/>
            <ellipse cx="0" cy="-22" rx="9" ry="15" transform="rotate(225)"/>
            <ellipse cx="0" cy="-22" rx="9" ry="15" transform="rotate(270)"/>
            <ellipse cx="0" cy="-22" rx="9" ry="15" transform="rotate(315)"/>
          </g>
          <circle r="9" fill="#F4D77A"/><circle r="4.5" fill="#E8837A"/>
        </g>
        <g id="florLima">
          <g fill="#C9E667">
            <ellipse cx="0" cy="-15" rx="6.5" ry="11"/>
            <ellipse cx="0" cy="-15" rx="6.5" ry="11" transform="rotate(60)"/>
            <ellipse cx="0" cy="-15" rx="6.5" ry="11" transform="rotate(120)"/>
            <ellipse cx="0" cy="-15" rx="6.5" ry="11" transform="rotate(180)"/>
            <ellipse cx="0" cy="-15" rx="6.5" ry="11" transform="rotate(240)"/>
            <ellipse cx="0" cy="-15" rx="6.5" ry="11" transform="rotate(300)"/>
          </g>
          <circle r="7" fill="#FFF6E6"/><circle r="3.4" fill="#F8B553"/>
        </g>
        <g id="florAmarilla">
          <g fill="#F4D77A">
            <ellipse cx="0" cy="-17" rx="7" ry="12"/>
            <ellipse cx="0" cy="-17" rx="7" ry="12" transform="rotate(72)"/>
            <ellipse cx="0" cy="-17" rx="7" ry="12" transform="rotate(144)"/>
            <ellipse cx="0" cy="-17" rx="7" ry="12" transform="rotate(216)"/>
            <ellipse cx="0" cy="-17" rx="7" ry="12" transform="rotate(288)"/>
          </g>
          <circle r="7" fill="#E8837A"/><circle r="3" fill="#FFF6E6"/>
        </g>
        <path id="hoja" d="M0 0 C12 -9 25 -7 32 3 C21 12 8 11 0 0 Z" fill="#C9E667"/>

        <symbol id="silla" viewBox="0 0 30 52" overflow="visible">
          <rect x="2" y="1" width="26" height="6" rx="3" fill="#C9A46B" stroke="#8B6A52" stroke-width="1"/>
          <rect x="3.5" y="6" width="4" height="21" fill="#C9A46B" stroke="#8B6A52" stroke-width="1"/>
          <rect x="22.5" y="6" width="4" height="21" fill="#C9A46B" stroke="#8B6A52" stroke-width="1"/>
          <rect x="1" y="26" width="28" height="6" rx="2" fill="#B58A52" stroke="#8B6A52" stroke-width="1"/>
          <rect x="3.5" y="32" width="4" height="18" fill="#8B6A52"/>
          <rect x="22.5" y="32" width="4" height="18" fill="#8B6A52"/>
        </symbol>
      </defs>
      <symbol id="ventanaEstatica" viewBox="0 0 116 140">
        <rect x="0" y="0" width="116" height="140" rx="2" fill="#FFFDF6" stroke="#DB8F70" stroke-width="3"/>
        <rect x="6" y="6" width="104" height="128" fill="url(#cristal)"/>
        <rect x="8" y="8" width="48" height="124" fill="none" stroke="#DB8F70" stroke-width="1.5"/>
        <rect x="60" y="8" width="48" height="124" fill="none" stroke="#DB8F70" stroke-width="1.5"/>
        <line x1="6" y1="70" x2="110" y2="70" stroke="#DB8F70" stroke-width="3"/>
        <line x1="58" y1="6" x2="58" y2="134" stroke="#DB8F70" stroke-width="2.5"/>
        <path d="M8 8 L44 8 C40 30 38 52 34 70 L48 80 C44 100 46 118 50 132 L8 132 Z"
              fill="#FFFDF8" stroke="#E2D6C4" stroke-width="1"/>
        <path d="M108 8 L72 8 C76 30 78 52 82 70 L68 80 C72 100 70 118 66 132 L108 132 Z"
              fill="#FFFDF8" stroke="#E2D6C4" stroke-width="1"/>
        <path d="M20 12 C18 40 17 70 22 82 C24 100 24 116 24 130" fill="none" stroke="#EFE6D6" stroke-width="1.2"/>
        <path d="M96 12 C98 40 99 70 94 82 C92 100 92 116 92 130" fill="none" stroke="#EFE6D6" stroke-width="1.2"/>
        <rect x="31" y="73" width="20" height="7" rx="3.5" fill="#DB8F70" transform="rotate(-6 41 76)"/>
        <rect x="65" y="73" width="20" height="7" rx="3.5" fill="#DB8F70" transform="rotate(6 75 76)"/>
      </symbol>

      <!-- flores de fondo -->
      <g class="flores-fondo" opacity=".5">
        <use href="#florRosa" transform="translate(108,128) scale(.95) rotate(-8)"/>
        <use href="#florLima" transform="translate(902,116) scale(.9) rotate(12)"/>
        <use href="#florAmarilla" transform="translate(100,628) scale(.75) rotate(18)"/>
        <use href="#florRosa" transform="translate(908,648) scale(.8) rotate(-14)"/>
        <use href="#hoja" transform="translate(150,168) scale(.9) rotate(22)"/>
        <use href="#hoja" transform="translate(842,166) scale(.9) rotate(158)"/>
        <use href="#hoja" transform="translate(132,590) scale(.8) rotate(-24)"/>
        <use href="#hoja" transform="translate(866,596) scale(.8) rotate(200)"/>
      </g>

      <!-- cielo nocturno exterior -->
      <g class="solo-noche" aria-hidden="true">
        <circle cx="884" cy="112" r="34" fill="url(#brillo)" opacity=".6"/>
        <circle cx="884" cy="112" r="19" fill="#FFF3C4" mask="url(#mascaraLunaExterior)"/>
        <g fill="#FFF6D8">
          <circle class="estrella" cx="72" cy="104" r="2"/>
          <circle class="estrella" cx="118" cy="132" r="1.4"/>
          <circle class="estrella" cx="176" cy="98" r="1.7"/>
          <circle class="estrella" cx="226" cy="136" r="1.2"/>
          <circle class="estrella" cx="318" cy="104" r="1.5"/>
          <circle class="estrella" cx="392" cy="132" r="1.1"/>
          <circle class="estrella" cx="520" cy="104" r="1.7"/>
          <circle class="estrella" cx="596" cy="130" r="1.2"/>
          <circle class="estrella" cx="684" cy="102" r="1.5"/>
          <circle class="estrella" cx="792" cy="134" r="1.3"/>
          <circle class="estrella" cx="836" cy="96" r="1.8"/>
          <circle class="estrella" cx="942" cy="124" r="1.4"/>
          <circle class="estrella" cx="52" cy="206" r="1.3"/>
          <circle class="estrella" cx="948" cy="212" r="1.5"/>
          <circle class="estrella" cx="46" cy="402" r="1.1"/>
          <circle class="estrella" cx="952" cy="452" r="1.2"/>
          <circle class="estrella" cx="64" cy="648" r="1.3"/>
          <circle class="estrella" cx="936" cy="620" r="1.1"/>
        </g>
      </g>

      <!-- nombre de la casita -->
      <text class="rotulo" x="228" y="230" text-anchor="end">Haricot</text>
      <text class="rotulo" x="772" y="230">Vert</text>

      <ellipse cx="500" cy="696" rx="438" ry="12" fill="#E6DBC2" opacity=".5"/>

      <!-- ala izquierda -->
      <g id="alaIzq">
        <rect x="58" y="250" width="192" height="440" rx="6" fill="#C6DDEE" stroke="#DB8F70" stroke-width="3"/>
        <rect x="67" y="259" width="174" height="422" rx="4" fill="none" stroke="#DB8F70" stroke-width="1" opacity=".4"/>

        <g class="ventana" id="ventanaAnim" transform="translate(79,280) scale(1.29)">
          <rect x="0" y="0" width="116" height="140" rx="2" fill="#FFFDF6" stroke="#DB8F70" stroke-width="3"/>
          <g clip-path="url(#clipVentana)">
            <rect class="cielo-dia" x="6" y="6" width="104" height="128" fill="url(#cielo)"/>
            <rect class="cielo-noche" x="6" y="6" width="104" height="128" fill="url(#cieloNoche)"/>
            <g class="sol-abierto">
              <circle cx="58" cy="74" r="12" fill="#F4D77A" stroke="#E8B84D" stroke-width="2"/>
              <g stroke="#E8B84D" stroke-width="2" stroke-linecap="round">
                <line x1="58" y1="54" x2="58" y2="60"/><line x1="58" y1="88" x2="58" y2="94"/>
                <line x1="38" y1="74" x2="44" y2="74"/><line x1="72" y1="74" x2="78" y2="74"/>
                <line x1="44" y1="60" x2="48" y2="64"/><line x1="68" y1="84" x2="72" y2="88"/>
                <line x1="72" y1="60" x2="68" y2="64"/><line x1="48" y1="84" x2="44" y2="88"/>
              </g>
              <ellipse cx="28" cy="40" rx="14" ry="6" fill="#FFFDF6" opacity=".95"/>
              <ellipse cx="86" cy="30" rx="11" ry="5" fill="#FFFDF6" opacity=".95"/>
            </g>
            <g class="luna-abierta">
              <circle cx="70" cy="42" r="12" fill="#FFF3C4" mask="url(#mascaraLuna)"/>
              <circle cx="26" cy="24" r="1.4" fill="#FFF6D8"/>
              <circle cx="96" cy="20" r="1.1" fill="#FFF6D8"/>
              <circle cx="34" cy="62" r="1" fill="#FFF6D8"/>
              <circle cx="88" cy="72" r="1.3" fill="#FFF6D8"/>
              <circle cx="54" cy="18" r="1" fill="#FFF6D8"/>
              <circle cx="22" cy="104" r="1.2" fill="#FFF6D8"/>
              <circle cx="94" cy="108" r="1.1" fill="#FFF6D8"/>
            </g>
            <g class="hoja izq">
              <rect x="6" y="6" width="52" height="128" fill="url(#cristal)" stroke="#DB8F70" stroke-width="1.8"/>
              <rect x="10" y="10" width="44" height="120" fill="none" stroke="#DB8F70" stroke-width="1.2" opacity=".8"/>
              <line x1="6" y1="70" x2="58" y2="70" stroke="#DB8F70" stroke-width="2.6"/>
              <line x1="32" y1="6" x2="32" y2="70" stroke="#DB8F70" stroke-width="1.6"/>
              <line x1="32" y1="70" x2="32" y2="134" stroke="#DB8F70" stroke-width="1.6"/>
            </g>
            <g class="hoja der">
              <rect x="58" y="6" width="52" height="128" fill="url(#cristal)" stroke="#DB8F70" stroke-width="1.8"/>
              <rect x="62" y="10" width="44" height="120" fill="none" stroke="#DB8F70" stroke-width="1.2" opacity=".8"/>
              <line x1="58" y1="70" x2="110" y2="70" stroke="#DB8F70" stroke-width="2.6"/>
              <line x1="84" y1="6" x2="84" y2="70" stroke="#DB8F70" stroke-width="1.6"/>
              <line x1="84" y1="70" x2="84" y2="134" stroke="#DB8F70" stroke-width="1.6"/>
            </g>
            <g class="cortinas">
              <g class="cortina-i">
                <path d="M8 8 L52 8 C48 30 44 52 40 70 L54 80 C50 100 54 118 54 132 L8 132 Z"
                      fill="#FFFDF8" stroke="#E2D6C4" stroke-width="1"/>
                <path d="M20 12 C18 40 17 70 22 82 C24 100 24 116 24 130" fill="none" stroke="#EFE6D6" stroke-width="1.2"/>
                <rect x="31" y="73" width="20" height="7" rx="3.5" fill="#DB8F70" transform="rotate(-6 41 76)"/>
              </g>
              <g class="cortina-d">
                <path d="M108 8 L64 8 C68 30 72 52 76 70 L64 80 C68 100 64 118 62 132 L108 132 Z"
                      fill="#FFFDF8" stroke="#E2D6C4" stroke-width="1"/>
                <path d="M96 12 C98 40 99 70 94 82 C92 100 92 116 92 130" fill="none" stroke="#EFE6D6" stroke-width="1.2"/>
                <rect x="65" y="73" width="20" height="7" rx="3.5" fill="#DB8F70" transform="rotate(6 75 76)"/>
              </g>
            </g>
          </g>
        </g>

        <use href="#ventanaEstatica" x="79" y="490" width="150" height="180"/>
      </g>

      <!-- ala derecha -->
      <g id="alaDer">
        <rect x="750" y="250" width="192" height="440" rx="6" fill="#C6DDEE" stroke="#DB8F70" stroke-width="3"/>
        <rect x="759" y="259" width="174" height="422" rx="4" fill="none" stroke="#DB8F70" stroke-width="1" opacity=".4"/>
        <use href="#ventanaEstatica" x="771" y="280" width="150" height="180"/>
        <use href="#ventanaEstatica" x="771" y="490" width="150" height="180"/>
      </g>

      <!-- techo -->
      <g id="techo">
        <path d="M238 252 L238 198 Q238 184 254 182 L420 170 Q438 168 444 160 L474 148 Q500 138 526 148 L556 160 Q562 168 580 170 L746 182 Q762 184 762 198 L762 252 Z"
              fill="#A9C7E4" stroke="#DB8F70" stroke-width="3" stroke-linejoin="round"/>
        <rect x="250" y="184" width="500" height="14" fill="url(#encaje)"/>
        <line x1="250" y1="198" x2="750" y2="198" stroke="#DB8F70" stroke-width="1" opacity=".4"/>

        <g transform="translate(368,0)">
          <path d="M-30 218 L0 184 L30 218 Z" fill="#C6DDEE" stroke="#DB8F70" stroke-width="2.5" stroke-linejoin="round"/>
          <rect x="-27" y="216" width="54" height="34" fill="#FFFDF6" stroke="#DB8F70" stroke-width="2.5"/>
          <rect x="-22" y="222" width="18" height="22" fill="#DCEBF7" stroke="#DB8F70" stroke-width="1.8"/>
          <rect x="4" y="222" width="18" height="22" fill="#DCEBF7" stroke="#DB8F70" stroke-width="1.8"/>
          <line x1="-13" y1="222" x2="-13" y2="244" stroke="#DB8F70" stroke-width="1.6"/>
          <line x1="13" y1="222" x2="13" y2="244" stroke="#DB8F70" stroke-width="1.6"/>
          <line x1="-22" y1="233" x2="-4" y2="233" stroke="#DB8F70" stroke-width="1.4"/>
          <line x1="4" y1="233" x2="22" y2="233" stroke="#DB8F70" stroke-width="1.4"/>
        </g>
        <g transform="translate(632,0)">
          <path d="M-30 218 L0 184 L30 218 Z" fill="#C6DDEE" stroke="#DB8F70" stroke-width="2.5" stroke-linejoin="round"/>
          <rect x="-27" y="216" width="54" height="34" fill="#FFFDF6" stroke="#DB8F70" stroke-width="2.5"/>
          <rect x="-22" y="222" width="18" height="22" fill="#DCEBF7" stroke="#DB8F70" stroke-width="1.8"/>
          <rect x="4" y="222" width="18" height="22" fill="#DCEBF7" stroke="#DB8F70" stroke-width="1.8"/>
          <line x1="-13" y1="222" x2="-13" y2="244" stroke="#DB8F70" stroke-width="1.6"/>
          <line x1="13" y1="222" x2="13" y2="244" stroke="#DB8F70" stroke-width="1.6"/>
          <line x1="-22" y1="233" x2="-4" y2="233" stroke="#DB8F70" stroke-width="1.4"/>
          <line x1="4" y1="233" x2="22" y2="233" stroke="#DB8F70" stroke-width="1.4"/>
        </g>

        <ellipse cx="500" cy="214" rx="20" ry="26" fill="#FFF6E0" stroke="#DB8F70" stroke-width="3"/>
        <ellipse cx="500" cy="214" rx="12" ry="18" fill="#CFE4F4" stroke="#DB8F70" stroke-width="1.6"/>

        <rect x="236" y="146" width="8" height="28" rx="2" fill="#C6DDEE" stroke="#DB8F70" stroke-width="2"/>
        <circle cx="240" cy="143" r="5" fill="#C6DDEE" stroke="#DB8F70" stroke-width="2"/>
        <rect x="756" y="146" width="8" height="28" rx="2" fill="#C6DDEE" stroke="#DB8F70" stroke-width="2"/>
        <circle cx="760" cy="143" r="5" fill="#C6DDEE" stroke="#DB8F70" stroke-width="2"/>

        <g class="alarma" transform="translate(500,0)">
          <circle class="glow" cx="0" cy="126" r="44" fill="url(#alarmaRojo)"/>
          <circle class="anillo" cx="0" cy="125" r="16" fill="none" stroke="#E8837A" stroke-width="2.5"/>
          <rect x="-11" y="133" width="22" height="9" rx="2" fill="#C9A46B" stroke="#8B6A52" stroke-width="1.4"/>
          <path class="domo" d="M-10 134 A10 10 0 0 1 10 134 Z" fill="#E8837A" stroke="#6D3A52" stroke-width="1.6"/>
        </g>
      </g>

      <!-- cuerpo central -->
      <g id="cuerpo">
        <rect x="250" y="250" width="500" height="440" fill="#FFF6E0" stroke="#DB8F70" stroke-width="4"/>

        <!-- Dormitorio -->
        <g transform="translate(250,250)">
          <rect width="250" height="220" fill="url(#papelDormitorio)"/>
          <rect y="176" width="250" height="44" fill="url(#pisoMadera)"/>
          <line x1="0" y1="176" x2="250" y2="176" stroke="#FFF9E5" stroke-width="2"/>
          <ellipse cx="92" cy="197" rx="72" ry="13" fill="#E9ACC8" opacity=".45"/>

          <g>
            <rect x="74" y="30" width="58" height="40" rx="2" fill="#FFFDF6" stroke="#C9A46B" stroke-width="3"/>
            <rect x="80" y="36" width="46" height="28" fill="#CFE8F5"/>
            <path d="M80 56 Q96 47 112 55 T126 54 L126 64 L80 64 Z" fill="#9DB86A"/>
            <circle cx="117" cy="43" r="4" fill="#F4D77A"/>
          </g>

          <line x1="168" y1="0" x2="168" y2="33" stroke="#B96A82" stroke-width="1.5"/>
          <path d="M157 33 L179 33 L174 48 L162 48 Z" fill="#F4D77A" stroke="#B96A82" stroke-width="1.4"/>
          <circle cx="168" cy="51" r="2.5" fill="#FFF3C4"/>

          <g>
            <rect x="14" y="112" width="8" height="64" rx="3" fill="#C9A46B" stroke="#8B6A52" stroke-width="1.2"/>
            <rect x="22" y="140" width="106" height="34" rx="6" fill="#F3CBD9" stroke="#B96A82" stroke-width="1.5"/>
            <rect x="24" y="132" width="102" height="14" rx="6" fill="#FFFDF7" stroke="#B96A82" stroke-width="1.4"/>
            <rect x="58" y="132" width="68" height="42" rx="6" fill="#E9ACC8" stroke="#B96A82" stroke-width="1.4"/>
            <circle cx="72" cy="150" r="3" fill="#FFF6E6" opacity=".9"/>
            <circle cx="94" cy="162" r="2.5" fill="#FFF6E6" opacity=".9"/>
            <circle cx="110" cy="147" r="2.5" fill="#FFF6E6" opacity=".9"/>
            <rect x="28" y="126" width="30" height="16" rx="7" fill="#FFFDF7" stroke="#B96A82" stroke-width="1.2"/>
            <rect x="30" y="174" width="6" height="8" fill="#8B6A52"/>
            <rect x="118" y="174" width="6" height="8" fill="#8B6A52"/>
          </g>

          <g>
            <rect x="174" y="84" width="62" height="94" rx="2" fill="#BFD1F4" stroke="#7C93B8" stroke-width="1.5"/>
            <rect x="171" y="79" width="68" height="9" rx="2" fill="#A9BEE0" stroke="#7C93B8" stroke-width="1.2"/>
            <line x1="205" y1="90" x2="205" y2="176" stroke="#7C93B8" stroke-width="1.4"/>
            <line x1="179" y1="90" x2="179" y2="176" stroke="#DCE8F8" stroke-width="1.2"/>
            <line x1="231" y1="90" x2="231" y2="176" stroke="#DCE8F8" stroke-width="1.2"/>
            <circle cx="201" cy="132" r="2" fill="#6D3A52"/>
            <circle cx="209" cy="132" r="2" fill="#6D3A52"/>
            <rect x="178" y="178" width="7" height="6" fill="#8B6A52"/>
            <rect x="225" y="178" width="7" height="6" fill="#8B6A52"/>
          </g>
        </g>

        <!-- Sala -->
        <g transform="translate(500,250)">
          <rect width="250" height="220" fill="url(#papelSala)"/>
          <rect y="176" width="250" height="44" fill="url(#pisoMadera)"/>
          <line x1="0" y1="176" x2="250" y2="176" stroke="#FFF9E5" stroke-width="2"/>
          <circle id="haloSala" cx="124" cy="104" r="102" fill="url(#brillo)"/>
          <ellipse cx="120" cy="197" rx="86" ry="13" fill="#F4D77A" opacity=".4"/>

          <g>
            <rect x="18" y="62" width="78" height="118" rx="2" fill="#C9A46B" stroke="#8B6A52" stroke-width="1.5"/>
            <rect x="23" y="67" width="68" height="108" fill="#EAD6B6"/>
            <line x1="23" y1="94" x2="91" y2="94" stroke="#8B6A52" stroke-width="2"/>
            <line x1="23" y1="120" x2="91" y2="120" stroke="#8B6A52" stroke-width="2"/>
            <line x1="23" y1="146" x2="91" y2="146" stroke="#8B6A52" stroke-width="2"/>
            <rect x="28" y="72" width="7" height="21" fill="#DA74A3"/>
            <rect x="37" y="76" width="6" height="17" fill="#94B2ED"/>
            <rect x="45" y="70" width="8" height="23" fill="#C9E667"/>
            <rect x="55" y="77" width="5" height="16" fill="#F8B553"/>
            <rect x="27" y="98" width="8" height="21" fill="#E8837A"/>
            <rect x="37" y="102" width="6" height="17" fill="#FFF6E6"/>
            <rect x="45" y="96" width="7" height="23" fill="#6D3A52"/>
            <rect x="54" y="101" width="6" height="18" fill="#BFD1F4"/>
            <rect x="28" y="124" width="6" height="21" fill="#F4D77A"/>
            <rect x="36" y="127" width="8" height="18" fill="#DA74A3"/>
            <rect x="46" y="122" width="5" height="23" fill="#9DB86A"/>
            <path d="M70 172 L70 160 Q70 154 78 154 Q86 154 86 160 L86 172 Z" fill="#C9E667" stroke="#8B6A52" stroke-width="1"/>
            <path d="M78 154 Q78 146 84 144 M78 154 Q76 146 70 145" fill="none" stroke="#8B6A52" stroke-width="1.2"/>
          </g>

          <g>
            <rect x="164" y="110" width="60" height="40" rx="10" fill="#F4D77A" stroke="#B58A52" stroke-width="1.4"/>
            <rect x="158" y="140" width="72" height="26" rx="8" fill="#F4D77A" stroke="#B58A52" stroke-width="1.4"/>
            <rect x="152" y="142" width="14" height="24" rx="6" fill="#F4D77A" stroke="#B58A52" stroke-width="1.4"/>
            <rect x="222" y="142" width="14" height="24" rx="6" fill="#F4D77A" stroke="#B58A52" stroke-width="1.4"/>
            <line x1="166" y1="150" x2="220" y2="150" stroke="#D9B25B" stroke-width="1.2"/>
            <rect x="161" y="166" width="6" height="10" fill="#8B6A52"/>
            <rect x="221" y="166" width="6" height="10" fill="#8B6A52"/>
          </g>

          <g>
            <rect x="164" y="52" width="46" height="34" fill="#FFFDF6" stroke="#C9A46B" stroke-width="3"/>
            <line x1="170" y1="64" x2="202" y2="64" stroke="#DA74A3" stroke-width="2"/>
            <line x1="170" y1="71" x2="196" y2="71" stroke="#94B2ED" stroke-width="2"/>
            <line x1="170" y1="78" x2="190" y2="78" stroke="#F8B553" stroke-width="2"/>
          </g>
          <circle cx="124" cy="50" r="13" fill="#FFF9E5" stroke="#DA74A3" stroke-width="2"/>
          <circle cx="124" cy="50" r="6" fill="#E9ACC8"/>

          <line x1="124" y1="0" x2="124" y2="34" stroke="#B58A52" stroke-width="1.5"/>
          <path class="pantalla" d="M113 34 L135 34 L130 50 L118 50 Z" fill="#F1E9D8" stroke="#B58A52" stroke-width="1.4"/>
          <circle class="bombilla" cx="124" cy="53" r="3" fill="#E8E1D2"/>
          <rect class="calidez" width="250" height="220" fill="#F4D77A"/>

          <!-- aire acondicionado (lo controla la red neuronal) -->
          <g class="aire" transform="translate(188,6)">
            <ellipse class="brillo-aire" cx="27" cy="24" rx="46" ry="38" fill="url(#frioAzul)"/>
            <rect x="0" y="0" width="54" height="22" rx="5" fill="#FFFDF6" stroke="#9FB0C0" stroke-width="1.6"/>
            <rect class="lampara-aire" x="5" y="14" width="44" height="5" rx="2.5"/>
            <circle cx="8" cy="6.5" r="1.7" fill="#C9E667"/>
            <circle cx="46" cy="7" r="1.2" fill="#9FB0C0"/>
            <g fill="none" stroke="#7FB3E8" stroke-width="2.2" stroke-linecap="round">
              <path class="flujo" d="M13 27 q-4 8 2 14"/>
              <path class="flujo" d="M27 27 q-4 8 2 14"/>
              <path class="flujo" d="M41 27 q-4 8 2 14"/>
            </g>
          </g>
        </g>
        <!-- Comedor -->
        <g transform="translate(250,470)">
          <rect width="250" height="220" fill="url(#papelComedor)"/>
          <rect y="168" width="250" height="8" fill="#FFFDF6" opacity=".85"/>
          <rect y="176" width="250" height="44" fill="url(#pisoMadera)"/>
          <line x1="0" y1="176" x2="250" y2="176" stroke="#FFF9E5" stroke-width="2"/>
          <ellipse cx="132" cy="197" rx="82" ry="13" fill="#BFD1F4" opacity=".4"/>

          <g>
            <rect x="48" y="24" width="66" height="42" fill="#FFFDF6" stroke="#C9A46B" stroke-width="3"/>
            <rect x="54" y="30" width="54" height="30" fill="#CFE8F5"/>
            <rect x="54" y="30" width="54" height="16" fill="#BFD1F4"/>
            <circle cx="96" cy="38" r="4" fill="#F4D77A"/>
            <path d="M54 48 Q66 42 78 48 T108 47 L108 60 L54 60 Z" fill="#9DB86A"/>
          </g>

          <use href="#silla" x="106" y="102" width="24" height="42"/>
          <use href="#silla" x="146" y="102" width="24" height="42"/>

          <g>
            <rect x="10" y="100" width="48" height="76" rx="2" fill="#C9A46B" stroke="#8B6A52" stroke-width="1.4"/>
            <rect x="7" y="95" width="54" height="7" rx="2" fill="#B58A52" stroke="#8B6A52" stroke-width="1.2"/>
            <rect x="15" y="105" width="17" height="28" fill="#EAD6B6" stroke="#8B6A52" stroke-width="1"/>
            <rect x="36" y="105" width="17" height="28" fill="#EAD6B6" stroke="#8B6A52" stroke-width="1"/>
            <rect x="15" y="139" width="17" height="30" fill="#EAD6B6" stroke="#8B6A52" stroke-width="1"/>
            <rect x="36" y="139" width="17" height="30" fill="#EAD6B6" stroke="#8B6A52" stroke-width="1"/>
            <circle cx="30" cy="120" r="1.6" fill="#6D3A52"/>
            <circle cx="39" cy="120" r="1.6" fill="#6D3A52"/>
            <rect x="14" y="176" width="6" height="7" fill="#8B6A52"/>
            <rect x="48" y="176" width="6" height="7" fill="#8B6A52"/>
          </g>

          <g>
            <ellipse cx="132" cy="154" rx="54" ry="14" fill="#B58A52" stroke="#8B6A52" stroke-width="1.2"/>
            <ellipse cx="132" cy="148" rx="54" ry="14" fill="#D9B383" stroke="#8B6A52" stroke-width="1.4"/>
            <ellipse cx="132" cy="148" rx="44" ry="9" fill="none" stroke="#C9A46B" stroke-width="1"/>
            <rect x="102" y="154" width="6" height="32" fill="#B58A52" stroke="#8B6A52" stroke-width=".8"/>
            <rect x="156" y="154" width="6" height="32" fill="#B58A52" stroke="#8B6A52" stroke-width=".8"/>
            <ellipse cx="132" cy="144" rx="9" ry="4" fill="#FFFDF6" stroke="#C9A46B" stroke-width="1"/>
            <path d="M132 144 v-8" stroke="#9DB86A" stroke-width="1.6"/>
          </g>

          <use href="#silla" x="86" y="140" width="30" height="48"/>
          <use href="#silla" x="152" y="140" width="30" height="48"/>

          <g>
            <line x1="132" y1="0" x2="132" y2="30" stroke="#B58A52" stroke-width="1.5"/>
            <path d="M132 30 C132 40 118 38 116 44 M132 30 C132 40 146 38 148 44 M132 30 L132 40" fill="none" stroke="#B58A52" stroke-width="1.4"/>
            <circle cx="116" cy="42" r="2.4" fill="#F4D77A" stroke="#B58A52" stroke-width="1"/>
            <circle cx="132" cy="38" r="2.4" fill="#F4D77A" stroke="#B58A52" stroke-width="1"/>
            <circle cx="148" cy="42" r="2.4" fill="#F4D77A" stroke="#B58A52" stroke-width="1"/>
          </g>

          <!-- calefactor (lo controla la red neuronal) -->
          <g class="calefactor" transform="translate(192,76)">
            <ellipse class="brillo-calor" cx="24" cy="34" rx="54" ry="58" fill="url(#calorNaranja)"/>
            <rect x="0" y="0" width="48" height="66" rx="5" fill="#FFFDF6" stroke="#9FB0C0" stroke-width="2"/>
            <rect class="resistencia" x="7" y="8" width="34" height="50" rx="3"/>
            <g stroke="#FFFDF6" stroke-width="1.3" opacity=".6">
              <line x1="7" y1="18" x2="41" y2="18"/>
              <line x1="7" y1="28" x2="41" y2="28"/>
              <line x1="7" y1="38" x2="41" y2="38"/>
              <line x1="7" y1="48" x2="41" y2="48"/>
            </g>
            <rect x="6" y="70" width="8" height="8" rx="2" fill="#9FB0C0"/>
            <rect x="34" y="70" width="8" height="8" rx="2" fill="#9FB0C0"/>
            <g fill="none" stroke="#F08A5D" stroke-width="2.4" stroke-linecap="round">
              <path class="onda-calor" d="M12 -6 q6 -8 0 -16 q-6 -8 0 -16"/>
              <path class="onda-calor" d="M24 0 q6 -8 0 -16 q-6 -8 0 -16"/>
              <path class="onda-calor" d="M36 -6 q6 -8 0 -16 q-6 -8 0 -16"/>
            </g>
          </g>
        </g>

        <!-- Cocina -->
        <g transform="translate(500,470)">
          <rect width="250" height="220" fill="url(#papelCocina)"/>
          <rect y="176" width="250" height="44" fill="url(#pisoCocina)"/>
          <line x1="0" y1="176" x2="250" y2="176" stroke="#FFF9E5" stroke-width="2"/>

          <rect x="70" y="46" width="84" height="5" rx="1" fill="#C9A46B" stroke="#8B6A52" stroke-width="1"/>
          <g>
            <rect x="78" y="29" width="14" height="17" rx="2" fill="#FFFDF6" stroke="#B9C4CF" stroke-width="1.2"/>
            <rect x="77" y="26" width="16" height="4" rx="1.5" fill="#DA74A3"/>
            <rect x="98" y="25" width="13" height="21" rx="2" fill="#FFFDF6" stroke="#B9C4CF" stroke-width="1.2"/>
            <rect x="97" y="22" width="15" height="4" rx="1.5" fill="#C9E667"/>
            <rect x="117" y="31" width="15" height="15" rx="2" fill="#FFFDF6" stroke="#B9C4CF" stroke-width="1.2"/>
            <rect x="116" y="28" width="17" height="4" rx="1.5" fill="#94B2ED"/>
            <ellipse cx="144" cy="41" rx="8" ry="5" fill="#FFFDF6" stroke="#B9C4CF" stroke-width="1.2"/>
          </g>

          <g>
            <rect x="176" y="38" width="50" height="36" fill="#FFFDF6" stroke="#C9A46B" stroke-width="2.5"/>
            <rect x="181" y="43" width="40" height="26" fill="#F4E6CC"/>
            <circle cx="194" cy="52" r="4" fill="#F8B553"/>
            <path d="M181 62 L194 55 L205 61 L221 54 L221 69 L181 69 Z" fill="#9DB86A"/>
          </g>

          <g>
            <rect x="12" y="72" width="52" height="104" rx="3" fill="#FFFDF6" stroke="#B9C4CF" stroke-width="2"/>
            <line x1="12" y1="104" x2="64" y2="104" stroke="#B9C4CF" stroke-width="1.4"/>
            <rect x="55" y="86" width="3.5" height="13" rx="1.7" fill="#9FB0C0"/>
            <rect x="55" y="112" width="3.5" height="13" rx="1.7" fill="#9FB0C0"/>
            <rect x="16" y="176" width="7" height="7" fill="#8B6A52"/>
            <rect x="52" y="176" width="7" height="7" fill="#8B6A52"/>
          </g>

          <g>
            <rect x="68" y="140" width="88" height="36" fill="#FFFDF6" stroke="#B9C4CF" stroke-width="1.5"/>
            <rect x="66" y="134" width="92" height="8" rx="2" fill="#E8EEF3" stroke="#B9C4CF" stroke-width="1.2"/>
            <rect x="94" y="140" width="38" height="16" rx="3" fill="#CFE8F5" stroke="#9FB0C0" stroke-width="1.4"/>
            <path d="M113 140 v-8 q0 -6 8 -6" fill="none" stroke="#9FB0C0" stroke-width="2.4" stroke-linecap="round"/>
            <line x1="112" y1="160" x2="112" y2="174" stroke="#DCE4EC" stroke-width="1.2"/>
            <line x1="68" y1="160" x2="156" y2="160" stroke="#DCE4EC" stroke-width="1.2"/>
          </g>

          <g>
            <rect x="160" y="124" width="78" height="52" rx="2" fill="#FFFDF6" stroke="#B9C4CF" stroke-width="1.8"/>
            <rect x="158" y="124" width="82" height="10" rx="2" fill="#E8EEF3" stroke="#B9C4CF" stroke-width="1.2"/>
            <circle cx="172" cy="129" r="5" fill="#C9CDD2" stroke="#9AA6B0" stroke-width="1"/>
            <circle cx="187" cy="129" r="5" fill="#C9CDD2" stroke="#9AA6B0" stroke-width="1"/>
            <circle cx="206" cy="129" r="5" fill="#C9CDD2" stroke="#9AA6B0" stroke-width="1"/>
            <circle cx="221" cy="129" r="5" fill="#C9CDD2" stroke="#9AA6B0" stroke-width="1"/>
            <rect x="166" y="144" width="66" height="26" rx="2" fill="#FFFDF6" stroke="#B9C4CF" stroke-width="1.4"/>
            <rect x="172" y="148" width="54" height="14" rx="2" fill="#CFE8F5" stroke="#B9C4CF" stroke-width="1.2"/>
            <line x1="166" y1="140" x2="232" y2="140" stroke="#9FB0C0" stroke-width="2.2"/>
          </g>
        </g>

        <line x1="500" y1="250" x2="500" y2="690" stroke="#DB8F70" stroke-width="4"/>
        <line x1="250" y1="470" x2="750" y2="470" stroke="#DB8F70" stroke-width="4"/>
      </g>

      <!-- clima atmosferico: particulas de lluvia y nieve (lo controla el clima) -->
      <g class="clima-capa clima-lluvia" id="capaLluvia" aria-hidden="true"></g>
      <g class="clima-capa clima-nieve" id="capaNieve" aria-hidden="true"></g>
    </svg>
  </div>

  <section class="panel" aria-label="Panel de control del simulador">
    <section>
      <span class="eyebrow">Estado del sistema</span>
      <p class="estado-titulo" id="textoEstado" aria-live="polite">Casa de día</p>
      <p class="estado-detalle" id="textoDetalle">La red neuronal calcula los actuadores.</p>
      <div class="chips">
        <span class="chip luz" id="chipLuz">Luces</span>
        <span class="chip calef" id="chipCalefactor">Calefactor</span>
        <span class="chip aire" id="chipAire">Aire</span>
        <span class="chip" id="chipVentana">Ventana</span>
        <span class="chip alarma" id="chipAlarma">Alarma</span>
      </div>
      <span class="pill" id="textoAccion">Red neuronal 6-12-5</span>
    </section>

    <section>
      <span class="eyebrow">Sensores</span>
      <div class="sensores">
        <div class="sensor">
          <svg viewBox="0 0 20 20" fill="none" stroke="#E8837A" stroke-width="1.6" stroke-linecap="round"><path d="M10 3a2 2 0 0 1 2 2v7.2a3.8 3.8 0 1 1-4 0V5a2 2 0 0 1 2-2z"/><circle cx="10" cy="15" r="1.6" fill="#E8837A" stroke="none"/></svg>
          <span class="txt"><span class="lbl">Temperatura</span><span class="val" id="valTemp">—</span></span>
        </div>
        <div class="sensor">
          <svg viewBox="0 0 20 20" fill="none" stroke="#94B2ED" stroke-width="1.6" stroke-linecap="round"><path d="M10 2.5c2.6 3.3 4.6 5.5 4.6 8.2a4.6 4.6 0 1 1-9.2 0c0-2.7 2-4.9 4.6-8.2z"/></svg>
          <span class="txt"><span class="lbl">Humedad</span><span class="val" id="valHum">—</span></span>
        </div>
        <div class="sensor">
          <svg viewBox="0 0 20 20" fill="none" stroke="#D9AC3A" stroke-width="1.6" stroke-linecap="round"><circle cx="10" cy="10" r="3.4"/><path d="M10 1.8v2M10 16.2v2M1.8 10h2M16.2 10h2M4.2 4.2l1.4 1.4M14.4 14.4l1.4 1.4M15.8 4.2l-1.4 1.4M5.6 14.4l-1.4 1.4"/></svg>
          <span class="txt"><span class="lbl">Luz</span><span class="val" id="valLuz">—</span></span>
        </div>
        <div class="sensor">
          <svg viewBox="0 0 20 20" fill="none" stroke="#6D3A52" stroke-width="1.6" stroke-linecap="round"><circle cx="10" cy="5.5" r="2.3"/><path d="M10 8.2v4.6M10 12.8l-3 3.6M10 12.8l3 3.6M6.4 10.2 10 11.4l3.6-1.2"/></svg>
          <span class="txt"><span class="lbl">Movimiento</span><span class="val" id="valMov">—</span></span>
        </div>
      </div>
    </section>

    <section>
      <span class="eyebrow">Modo y sensores</span>
      <div class="modo" role="group" aria-label="Cambiar entre dia y noche">
        <button type="button" data-modo="dia" class="activo">Día</button>
        <button type="button" data-modo="noche">Noche</button>
      </div>
      <div class="clima" role="group" aria-label="Estado del clima">
        <button type="button" data-clima="soleado" class="activo">Soleado</button>
        <button type="button" data-clima="lluvia">Lluvia</button>
        <button type="button" data-clima="nieve">Nieve</button>
        <button type="button" data-clima="normal">Normal</button>
      </div>
      <div class="controles">
        <label class="control">
          <span class="fila"><span>Temperatura</span><b id="lblTemp">24.0 °C</b></span>
          <input type="range" id="sliderTemp" min="8" max="42" step="0.5" value="24">
        </label>
        <label class="control">
          <span class="fila"><span>Luz ambiental</span><b id="lblLuz">70 %</b></span>
          <input type="range" id="sliderLuz" min="0" max="1023" step="1" value="720">
        </label>
        <label class="control ancho">
          <span class="fila"><span>Humedad</span><b id="lblHum">55 %</b></span>
          <input type="range" id="sliderHum" min="0" max="100" step="1" value="55">
        </label>
        <label class="control mov">
          <span>Movimiento detectado</span>
          <input type="checkbox" id="checkMov">
        </label>
        <button type="button" class="reset-boton" id="botonReiniciar">Reiniciar simulación</button>
      </div>
    </section>
  </section>

  <footer><b></b> · Proyecto escolar de Inteligencia Artificial · Arduino → IA → Simulador</footer>
</main>

<script>
  const casa = document.getElementById('casa');
  const ventana = document.getElementById('ventanaAnim');
  const titulo = document.getElementById('textoEstado');
  const detalle = document.getElementById('textoDetalle');
  const pill = document.getElementById('textoAccion');
  const valTemp = document.getElementById('valTemp');
  const valHum = document.getElementById('valHum');
  const valLuz = document.getElementById('valLuz');
  const valMov = document.getElementById('valMov');

  const chipLuz = document.getElementById('chipLuz');
  const chipCalefactor = document.getElementById('chipCalefactor');
  const chipAire = document.getElementById('chipAire');
  const chipVentana = document.getElementById('chipVentana');
  const chipAlarma = document.getElementById('chipAlarma');

  const sliderTemp = document.getElementById('sliderTemp');
  const sliderLuz = document.getElementById('sliderLuz');
  const sliderHum = document.getElementById('sliderHum');
  const checkMov = document.getElementById('checkMov');
  const lblTemp = document.getElementById('lblTemp');
  const lblLuz = document.getElementById('lblLuz');
  const lblHum = document.getElementById('lblHum');
  const botonesModo = Array.from(document.querySelectorAll('[data-modo]'));
  const botonesClima = Array.from(document.querySelectorAll('[data-clima]'));
  const botonReiniciar = document.getElementById('botonReiniciar');

  const NOMBRES_CLIMA = { soleado: 'Soleado', lluvia: 'Lluvia', nieve: 'Nieve', normal: 'Normal' };

  const capaLluvia = document.getElementById('capaLluvia');
  const capaNieve = document.getElementById('capaNieve');

  function crearClima() {
    const NS = 'http://www.w3.org/2000/svg';
    if (capaLluvia && !capaLluvia.childElementCount) {
      for (let i = 0; i < 48; i += 1) {
        const x = 36 + Math.random() * 928;
        const gota = document.createElementNS(NS, 'line');
        gota.setAttribute('class', 'gota');
        gota.setAttribute('x1', x.toFixed(1));
        gota.setAttribute('y1', 96);
        gota.setAttribute('x2', (x - 7).toFixed(1));
        gota.setAttribute('y2', 118);
        gota.style.animationDelay = (-Math.random() * 1.3).toFixed(2) + 's';
        gota.style.animationDuration = (0.85 + Math.random() * 0.45).toFixed(2) + 's';
        capaLluvia.appendChild(gota);
      }
    }
    if (capaNieve && !capaNieve.childElementCount) {
      for (let i = 0; i < 60; i += 1) {
        const x = 36 + Math.random() * 928;
        const copo = document.createElementNS(NS, 'circle');
        copo.setAttribute('class', 'copo');
        copo.setAttribute('cx', x.toFixed(1));
        copo.setAttribute('cy', (80 + Math.random() * 26).toFixed(1));
        copo.setAttribute('r', (2.2 + Math.random() * 2.8).toFixed(1));
        copo.style.animationDelay = (-Math.random() * 6.5).toFixed(2) + 's';
        copo.style.animationDuration = (5 + Math.random() * 3).toFixed(2) + 's';
        capaNieve.appendChild(copo);
      }
    }
  }

  const numero = v => {
    if (v === null || v === undefined || v === '') return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  };

  let ultimoCambioLocal = 0;
  let temporizadorEnvio = null;

  function marcarCambioLocal() {
    ultimoCambioLocal = Date.now();
  }

  function actualizarEtiquetas() {
    lblTemp.textContent = Number(sliderTemp.value).toFixed(1) + ' °C';
    lblLuz.textContent = Math.round(Number(sliderLuz.value) / 1023 * 100) + ' %';
    lblHum.textContent = Math.round(Number(sliderHum.value)) + ' %';
  }

  function fmtTemp(v) {
    const n = numero(v);
    return n === null ? '—' : n.toFixed(1) + ' °C';
  }

  function aplicarEstado(d) {
    if (!d) return;
    const esDia = (d.modo || 'dia') === 'dia';
    const clima = NOMBRES_CLIMA[d.clima] ? d.clima : 'soleado';

    casa.classList.toggle('noche', !esDia);
    document.body.classList.toggle('noche', !esDia);
    botonesModo.forEach(b => {
      b.classList.toggle('activo', b.dataset.modo === (esDia ? 'dia' : 'noche'));
    });
    botonesClima.forEach(b => {
      b.classList.toggle('activo', b.dataset.clima === clima);
    });
    casa.classList.toggle('clima-lluvia', clima === 'lluvia');
    casa.classList.toggle('clima-nieve', clima === 'nieve');
    document.body.classList.toggle('clima-lluvia', clima === 'lluvia');
    document.body.classList.toggle('clima-nieve', clima === 'nieve');

    casa.classList.toggle('luz-encendida', Boolean(d.luz_encendida));
    casa.classList.toggle('calefactor-on', Boolean(d.calefactor));
    casa.classList.toggle('aire-on', Boolean(d.aire));
    ventana.classList.toggle('abierta', Boolean(d.ventana_abierta));
    casa.classList.toggle('alarma-activa', Boolean(d.alarma));

    chipLuz.textContent = 'Luces ' + (d.luz_encendida ? 'ON' : 'OFF');
    chipLuz.classList.toggle('on', Boolean(d.luz_encendida));
    chipCalefactor.textContent = 'Calefactor ' + (d.calefactor ? 'ON' : 'OFF');
    chipCalefactor.classList.toggle('on', Boolean(d.calefactor));
    chipAire.textContent = 'Aire ' + (d.aire ? 'ON' : 'OFF');
    chipAire.classList.toggle('on', Boolean(d.aire));
    chipVentana.textContent = 'Ventana ' + (d.ventana_abierta ? 'abierta' : 'cerrada');
    chipVentana.classList.toggle('on', Boolean(d.ventana_abierta));
    chipAlarma.textContent = 'Alarma ' + (d.alarma ? 'ON' : 'OFF');
    chipAlarma.classList.toggle('on', Boolean(d.alarma));

    if (d.alarma) {
      titulo.textContent = 'Alerta de temperatura';
      detalle.textContent = 'La red detectó ' + fmtTemp(d.temperatura) + ' y activó la alarma.';
      pill.className = 'pill poppy';
    } else if (!esDia) {
      titulo.textContent = 'Casa en modo noche · ' + NOMBRES_CLIMA[clima];
      detalle.textContent = 'Ventanas cerradas y actuadores decididos por la red.';
      pill.className = 'pill cloud';
    } else if (clima === 'lluvia' || clima === 'nieve') {
      titulo.textContent = 'Casa de día · ' + NOMBRES_CLIMA[clima];
      detalle.textContent = 'La red cierra la ventana y enciende las luces por el clima.';
      pill.className = 'pill cloud';
    } else {
      titulo.textContent = 'Casa de día · ' + NOMBRES_CLIMA[clima];
      detalle.textContent = 'La red neuronal calcula luces, clima y ventanas.';
      pill.className = 'pill pist';
    }
    const precision = d.modelo && d.modelo.precision;
    const etiquetaOrigen = d.origen === 'arduino' ? ' · Arduino'
      : d.origen === 'esp32' ? ' · ESP32 WiFi'
      : ' · simulación';
    pill.textContent = 'Red 6-12-5' + (precision ? ' · ' + precision + '%' : '') + etiquetaOrigen;

    valTemp.textContent = fmtTemp(d.temperatura);
    valHum.textContent = numero(d.humedad) === null ? '—' : Math.round(d.humedad) + ' %';
    valLuz.textContent = numero(d.luz) === null ? '—'
      : Math.round(Math.max(0, Math.min(100, d.luz / 1023 * 100))) + ' %';
    valMov.textContent = numero(d.movimiento) === null ? '—' : (d.movimiento ? 'Sí' : 'No');

    if (Date.now() - ultimoCambioLocal > 800) {
      if (numero(d.temperatura) !== null) sliderTemp.value = d.temperatura;
      if (numero(d.luz) !== null) sliderLuz.value = d.luz;
      if (numero(d.humedad) !== null) sliderHum.value = d.humedad;
      checkMov.checked = Boolean(d.movimiento);
      actualizarEtiquetas();
    }
  }

  async function obtenerEstado() {
    try {
      const respuesta = await fetch('/estado', { cache: 'no-store' });
      if (!respuesta.ok) return;
      aplicarEstado(await respuesta.json());
    } catch (error) {
      titulo.textContent = 'Sin conexión';
      detalle.textContent = 'No se pudo leer el estado del simulador.';
    }
  }

  async function enviarSensores(parcial) {
    const cuerpo = {
      temperatura: Number(sliderTemp.value),
      humedad: Number(sliderHum.value),
      luz: Number(sliderLuz.value),
      movimiento: checkMov.checked ? 1 : 0,
      origen: 'demo'
    };
    Object.assign(cuerpo, parcial || {});
    try {
      const respuesta = await fetch('/sensor', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(cuerpo)
      });
      if (respuesta.ok) aplicarEstado(await respuesta.json());
    } catch (error) {
      titulo.textContent = 'Sin conexión';
      detalle.textContent = 'No se pudo enviar la lectura de los sensores.';
    }
  }

  function programarEnvio() {
    clearTimeout(temporizadorEnvio);
    temporizadorEnvio = setTimeout(() => enviarSensores(), 160);
  }

  [sliderTemp, sliderLuz, sliderHum].forEach(slider => {
    slider.addEventListener('input', () => {
      marcarCambioLocal();
      actualizarEtiquetas();
      programarEnvio();
    });
    slider.addEventListener('pointerdown', marcarCambioLocal);
    slider.addEventListener('pointerup', marcarCambioLocal);
  });

  checkMov.addEventListener('change', () => {
    marcarCambioLocal();
    enviarSensores({ movimiento: checkMov.checked ? 1 : 0 });
  });

  botonesModo.forEach(boton => {
    boton.addEventListener('click', async () => {
      marcarCambioLocal();
      try {
        const respuesta = await fetch('/modo', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ modo: boton.dataset.modo })
        });
        if (respuesta.ok) aplicarEstado(await respuesta.json());
      } catch (error) {
        titulo.textContent = 'Sin conexión';
        detalle.textContent = 'No se pudo cambiar el modo.';
      }
    });
  });

  botonesClima.forEach(boton => {
    boton.addEventListener('click', async () => {
      marcarCambioLocal();
      try {
        const respuesta = await fetch('/clima', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ clima: boton.dataset.clima })
        });
        if (respuesta.ok) aplicarEstado(await respuesta.json());
      } catch (error) {
        titulo.textContent = 'Sin conexión';
        detalle.textContent = 'No se pudo cambiar el clima.';
      }
    });
  });

  botonReiniciar.addEventListener('click', async () => {
    try {
      const respuesta = await fetch('/reiniciar', { method: 'POST' });
      if (respuesta.ok) {
        ultimoCambioLocal = 0;
        aplicarEstado(await respuesta.json());
      }
    } catch (error) {
      titulo.textContent = 'Sin conexión';
      detalle.textContent = 'No se pudo reiniciar la simulación.';
    }
  });

  actualizarEtiquetas();
  crearClima();
  obtenerEstado();
  // Sondeo rapido (200 ms) para que los cambios se vean casi en tiempo real.
  setInterval(obtenerEstado, 200);
</script>
</body>
</html>"""


@app.after_request
def sin_cache(respuesta):
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@app.route('/')
def index():
    return render_template_string(HTML_CASA)


def _estado_publico():
    """Estado completo + informacion de la red neuronal."""
    datos = dict(estado_actual)
    datos["modelo"] = INFO_RED
    return datos


def _procesar_lecturas(datos, origen, accion="decision_red_neuronal"):
    """Actualiza sensores y modo; la red neuronal decide los actuadores."""
    global estado_actual
    nuevo = dict(estado_actual)
    _leer_sensores(datos, nuevo)
    if datos.get("modo") in ("dia", "noche"):
        nuevo["modo"] = datos["modo"]
    nuevo["accion"] = datos.get("accion") or accion
    nuevo["origen"] = origen
    nuevo["timestamp"] = time.time()
    # La red se ejecuta aqui, aunque las lecturas lleguen por WiFi.
    _aplicar_decision(nuevo)
    estado_actual = nuevo
    return nuevo


@app.route('/comando', methods=['POST'])
def recibir_comando():
    """Recibe las lecturas del Arduino (via ia_decisiones.py)."""
    global _ultimo_log_arduino
    datos = request.get_json(silent=True) or {}
    nuevo = _procesar_lecturas(datos, "arduino")

    ahora = time.time()
    if ahora - _ultimo_log_arduino >= _INTERVALO_LOG:
        _ultimo_log_arduino = ahora
        print("Arduino -> red neuronal: modo=%s temp=%s hum=%s luz=%s mov=%s | %s" % (
            nuevo.get("modo"), nuevo.get("temperatura"), nuevo.get("humedad"),
            nuevo.get("luz"), nuevo.get("movimiento"),
            ", ".join("%s=%s" % (k, "ON" if nuevo.get(k) else "OFF") for k in ACTUADORES)))
    return jsonify(_estado_publico())


@app.route('/sensor', methods=['POST'])
def recibir_sensores():
    """Sensores simulados desde la interfaz web (sin hardware)."""
    datos = request.get_json(silent=True) or {}
    _procesar_lecturas(datos, datos.get("origen", "demo"))
    return jsonify(_estado_publico())


@app.route('/esp32', methods=['POST'])
def recibir_esp32():
    """Lecturas reales enviadas por la ESP32 por WiFi."""
    global _ultimo_log_esp32
    datos = request.get_json(silent=True) or {}
    nuevo = _procesar_lecturas(datos, "esp32")

    ahora = time.time()
    if ahora - _ultimo_log_esp32 >= _INTERVALO_LOG:
        _ultimo_log_esp32 = ahora
        print("ESP32 WiFi -> red neuronal: modo=%s temp=%s hum=%s luz=%s mov=%s | %s" % (
            nuevo.get("modo"), nuevo.get("temperatura"), nuevo.get("humedad"),
            nuevo.get("luz"), nuevo.get("movimiento"),
            ", ".join("%s=%s" % (k, "ON" if nuevo.get(k) else "OFF") for k in ACTUADORES)))
    return jsonify(_estado_publico())


@app.route('/modo', methods=['POST'])
def cambiar_modo():
    """Cambia entre dia y noche y ajusta la luz ambiental de la demo."""
    global estado_actual
    datos = request.get_json(silent=True) or {}
    modo = datos.get("modo")
    if modo not in ("dia", "noche"):
        return jsonify({"status": "error", "detalle": "modo invalido"}), 400

    nuevo = dict(estado_actual)
    nuevo["modo"] = modo
    # Preset de luz ambiental para que las luces reaccionen al cambio.
    nuevo["luz"] = 760 if modo == "dia" else 60
    nuevo["accion"] = "cambio_modo"
    nuevo["origen"] = "demo"
    nuevo["timestamp"] = time.time()
    _aplicar_decision(nuevo)
    estado_actual = nuevo

    print("Modo cambiado a %s (luz=%s) -> %s" % (
        modo, nuevo["luz"],
        ", ".join("%s=%s" % (k, "ON" if nuevo.get(k) else "OFF") for k in ACTUADORES)))
    return jsonify(_estado_publico())


@app.route('/reiniciar', methods=['POST'])
def reiniciar():
    """Vuelve a las lecturas iniciales de la demostracion."""
    global estado_actual
    nuevo = {
        "modo": "dia",
        "clima": "soleado",
        **SENSORES_INICIALES,
        "luz_encendida": False,
        "calefactor": False,
        "aire": False,
        "ventana_abierta": True,
        "alarma": False,
        "accion": "reinicio",
        "origen": "demo",
        "timestamp": time.time(),
    }
    _aplicar_decision(nuevo)
    estado_actual = nuevo
    return jsonify(_estado_publico())


@app.route('/clima', methods=['POST'])
def cambiar_clima():
    """Cambia el estado del clima (soleado, lluvia, nieve, normal)."""
    global estado_actual
    datos = request.get_json(silent=True) or {}
    clima = datos.get("clima")
    if clima not in CLIMAS:
        return jsonify({"status": "error", "detalle": "clima invalido"}), 400

    nuevo = dict(estado_actual)
    nuevo["clima"] = clima
    nuevo["accion"] = "cambio_clima"
    nuevo["origen"] = "demo"
    nuevo["timestamp"] = time.time()
    _aplicar_decision(nuevo)
    estado_actual = nuevo

    print("Clima cambiado a %s -> %s" % (
        clima,
        ", ".join("%s=%s" % (k, "ON" if nuevo.get(k) else "OFF") for k in ACTUADORES)))
    return jsonify(_estado_publico())


@app.route('/estado', methods=['GET'])
def obtener_estado():
    return jsonify(_estado_publico())


if __name__ == '__main__':
    print("=" * 52)
    print("SIMULADOR WEB CASA DOMOTICA")
    print("=" * 52)
    print("Abriendo en: http://localhost:5001")
    print("Presiona Ctrl+C para detener")
    print("=" * 52)
    app.run(host='0.0.0.0', port=5001, debug=False)
