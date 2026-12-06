# -*- coding: utf-8 -*-
"""
Motor de Decisiones IA - Sistema de Domotica con Arduino
========================================================
Este script lee los datos que envia Arduino por puerto Serial y los
procesa con una RED NEURONAL (perceptron multicapa 6-12-5) que decide:

    - Encender / apagar las luces segun la luz del ambiente y el clima.
    - Encender / apagar el calefactor si hace frio.
    - Encender / apagar el aire acondicionado si hace calor.
    - Abrir / cerrar la ventana segun sea de dia y el clima.
    - Activar la alarma si la temperatura es critica.

El modo dia/noche y el clima se toman del simulador web (botones Dia /
Noche y Soleado / Lluvia / Nieve / Normal), de modo que la red recibe esa
informacion junto con las lecturas de los sensores. Las decisiones se
envian al simulador para animarlas.

Flujo: Arduino (sensores) -> Red neuronal (Python) -> Simulador Web

Requisitos previos:
    pip install -r requirements.txt

Uso:
    python ia_decisiones.py [COM4]
"""

import os
import sys
import time

import requests
import serial

from red_neuronal import decidir, describir, resumen_modelo

# ==================== CONFIGURACION ====================
# Puerto del Arduino: se puede cambiar de 3 formas (en orden de prioridad):
#   1. Argumento de linea de comandos: python ia_decisiones.py COM4
#   2. Variable de entorno: set PUERTO_ARDUINO=COM4 (Windows) o export PUERTO_ARDUINO=COM4 (Linux/Mac)
#   3. Valor por defecto: COM3
PUERTO_POR_DEFECTO = "COM6"
PUERTO_ARDUINO = (
    sys.argv[1]
    if len(sys.argv) > 1
    else os.environ.get("PUERTO_ARDUINO", PUERTO_POR_DEFECTO)
)
BAUDIOS = 9600

# URLs del simulador web (Flask corriendo en localhost)
URL_SIMULADOR = "http://localhost:5001/comando"
URL_ESTADO = "http://localhost:5001/estado"

# Sesion HTTP reutilizable (keep-alive): evita abrir una conexion nueva en
# cada ciclo GET+POST, lo que reduce la latencia de cada actualizacion.
SESION_HTTP = requests.Session()

# Tiempo de espera entre procesamientos (segundos). Muy bajo porque la
# lectura del puerto ya marca el ritmo real (el Arduino envia cada 0.1 s).
TIEMPO_ENTRE_LECTURAS = 0.005
# =======================================================


def conectar_arduino():
    """Intenta conectar con Arduino por puerto Serial."""
    try:
        # timeout corto para no bloquear si el buffer se vacia (respuesta rapida)
        arduino = serial.Serial(PUERTO_ARDUINO, BAUDIOS, timeout=0.25)
        print(f"Conectado a Arduino en {PUERTO_ARDUINO} ({BAUDIOS} baudios)")
        time.sleep(2)  # esperar a que Arduino se reinicie
        # Descartar lo que el Arduino haya enviado durante el reinicio
        # (ARDUINO_LISTO, mensajes viejos, etc.).
        if hasattr(arduino, "reset_input_buffer"):
            arduino.reset_input_buffer()
        return arduino
    except serial.SerialException as e:
        print(f"Error al conectar con Arduino: {e}")
        print("Asegurate de que:")
        print("  1. El Arduino este conectado por USB")
        print("  2. El puerto COM sea el correcto")
        print("  3. El Monitor Serial de Arduino IDE este CERRADO")
        return None


def _parsear_linea(linea):
    """Convierte una linea CSV del Arduino en un diccionario de sensores."""
    if not linea:
        return None

    # Ignorar mensajes de estado de Arduino
    if (
        linea.startswith("ARDUINO_LISTO")
        or linea.startswith("Esperando")
        or linea.startswith("ERROR")
    ):
        print(f"> {linea}")
        return None

    partes = linea.split(",")
    if len(partes) != 4:
        print(f"Formato invalido: {linea}")
        return None

    try:
        return {
            "temperatura": float(partes[0]),
            "humedad": float(partes[1]),
            "luz": int(float(partes[2])),
            "movimiento": 1 if int(float(partes[3])) else 0,
        }
    except (ValueError, UnicodeDecodeError) as e:
        print(f"Error leyendo datos: {e}")
        return None


def leer_datos_arduino(arduino):
    """
    Devuelve la lectura MAS RECIENTE disponible del Arduino.

    Si el puerto acumulo varias lineas (porque el Arduino envia mas rapido
    de lo que se procesan, o porque se abrio el Monitor Serial antes), se
    descartan las viejas y se usa solo la ultima. Asi el simulador siempre
    refleja el estado actual de los sensores y no datos atrasados.
    """
    ultima = None

    # Drenar todo lo que ya este en el buffer y quedarse con la ultima valida.
    # El limite evita un bucle infinito si el puerto entrega bytes sueltos.
    for _ in range(100):
        if not getattr(arduino, "in_waiting", 0):
            break
        linea = arduino.readline().decode("utf-8", errors="ignore").strip()
        if linea:
            datos = _parsear_linea(linea)
            if datos is not None:
                ultima = datos

    if ultima is not None:
        return ultima

    # No habia nada en el buffer: esperar una linea nueva. Se saltan los
    # mensajes de arranque (ARDUINO_LISTO, "Esperando...") hasta el primer CSV.
    while True:
        linea = arduino.readline().decode("utf-8", errors="ignore").strip()
        if not linea:
            return None
        datos = _parsear_linea(linea)
        if datos is not None:
            return datos


def obtener_estado_simulador():
    """
    Consulta el modo dia/noche y el clima elegido en el simulador.
    Si el simulador no responde, se asume de dia y clima normal.
    """
    try:
        respuesta = SESION_HTTP.get(URL_ESTADO, timeout=2)
        if respuesta.status_code == 200:
            datos = respuesta.json()
            modo = "noche" if datos.get("modo") == "noche" else "dia"
            clima = datos.get("clima", "normal")
            if clima not in ("soleado", "lluvia", "nieve", "normal"):
                clima = "normal"
            return modo, clima
    except requests.RequestException:
        pass
    return "dia", "normal"


def enviar_al_simulador(datos_sensores, decisiones, modo, clima):
    """
    Envia las lecturas, el modo, el clima y la decision de la red
    neuronal al simulador web para que anime los actuadores.
    """
    datos = dict(datos_sensores)
    datos["modo"] = modo
    datos["clima"] = clima
    datos["origen"] = "arduino"
    datos["accion"] = "decision_red_neuronal"
    for nombre in (
        "luz_encendida",
        "calefactor",
        "aire",
        "ventana_abierta",
        "alarma",
    ):
        datos[nombre] = bool(decisiones[nombre])

    try:
        respuesta = SESION_HTTP.post(URL_SIMULADOR, json=datos, timeout=3)
        if respuesta.status_code != 200:
            print(f"Error del simulador: {respuesta.status_code}")
    except requests.ConnectionError:
        print("No se pudo conectar con el simulador web.")
        print("Asegurate de ejecutar primero: python simulador_web/servidor.py")
    except requests.RequestException as e:
        print(f"Error enviando decision: {e}")


def main():
    print("=" * 56)
    print("MOTOR DE DECISIONES CON RED NEURONAL - DOMOTICA ARDUINO")
    print("=" * 56)

    info = resumen_modelo()
    print(f"Red neuronal: {info['arquitectura']}  "
          f"(precision {info['precision']}%, epocas {info['epocas']})")
    print(f"Salidas: {', '.join(info['salidas'])}")
    print("=" * 56)

    arduino = conectar_arduino()
    if arduino is None:
        sys.exit(1)

    print("\nEsperando datos de Arduino...")
    print("Presiona Ctrl+C para detener\n")
    print("-" * 56)

    # La consola de Windows es lenta: imprimir en cada ciclo a 10 Hz frenaria
    # el procesamiento. Se imprime como maximo ~2 veces por segundo, mientras
    # la red, el envio al simulador y los LEDs se actualizan a maxima velocidad.
    INTERVALO_IMPRESION = 0.5
    ultima_impresion = 0.0
    led_amarillo_prev = None
    led_rojo_prev = None

    try:
        while True:
            datos = leer_datos_arduino(arduino)

            if datos is not None:
                modo, clima = obtener_estado_simulador()
                es_dia = modo == "dia"

                decisiones = decidir(
                    datos["temperatura"],
                    datos["humedad"],
                    datos["luz"],
                    datos["movimiento"],
                    es_dia,
                    clima,
                )

                enviar_al_simulador(datos, decisiones, modo, clima)

                # Enviar comandos a los LEDs fisicos en Arduino (solo si cambian,
                # para no saturar el puerto serie). Usa la misma conexion abierta.
                amarillo = bool(decisiones["luz_encendida"])
                rojo = bool(decisiones["alarma"])
                try:
                    if amarillo != led_amarillo_prev:
                        arduino.write(b"L1\n" if amarillo else b"L0\n")
                        led_amarillo_prev = amarillo
                    if rojo != led_rojo_prev:
                        arduino.write(b"A1\n" if rojo else b"A0\n")
                        led_rojo_prev = rojo
                except serial.SerialException as e:
                    print(f"Error enviando a Arduino: {e}")

                # Impresion de consola limitada en frecuencia.
                ahora = time.time()
                if ahora - ultima_impresion >= INTERVALO_IMPRESION:
                    ultima_impresion = ahora
                    print(
                        f"T: {datos['temperatura']:.1f} C | H: {datos['humedad']:.0f}% | "
                        f"Luz: {datos['luz']} | "
                        f"Movimiento: {'SI' if datos['movimiento'] else 'NO'}"
                    )
                    print(f"Red neuronal: {describir(decisiones, es_dia, clima)}")
                    print("-" * 56)

            time.sleep(TIEMPO_ENTRE_LECTURAS)

    except KeyboardInterrupt:
        print("\n\nDeteniendo el sistema...")
    finally:
        arduino.close()
        print("Conexion cerrada.")


if __name__ == "__main__":
    main()
