# -*- coding: utf-8 -*-
"""
Red Neuronal de Decisiones - Sistema de Domotica
================================================
Perceptron multicapa (6 entradas -> 12 neuronas ocultas -> 5 salidas)
entrenado para decidir el estado de los actuadores de la casa:

    Entradas                          Salidas
    ----------------------------      -------------------------
    temperatura (normalizada)         luces encendidas / apagadas
    humedad (normalizada)             calefactor encendido / apagado
    luz ambiental (0-1023)            aire acondicionado encendido / apagado
    movimiento (0/1)                  ventana abierta / cerrada
    es de dia (0/1)                   alarma de temperatura
    estado del clima (0-1)            afecta luces y ventanas

El entrenamiento usa ejemplos generados a partir del sentido comun del
proyecto (dia = ventanas abiertas, poca luz = luces encendidas, frio =
calefactor, calor = aire, calor extremo = alarma, lluvia/nieve =
ventanas cerradas y luces encendidas, soleado = ventanas abiertas y
luces apagadas). La red aprende esos patrones y generaliza, de modo que
las decisiones no son reglas "if" escritas a mano sino la salida de la
red neuronal.

La primera vez se entrena y guarda en modelo_red_neuronal.json.
Las siguientes ejecuciones cargan los pesos ya aprendidos.

Uso:
    python red_neuronal.py            # entrena y muestra una demo
    python red_neuronal.py --entrenar # fuerza un nuevo entrenamiento
"""

import json
import os
import sys

import numpy as np

# ==================== CONFIGURACION ====================
SEMILLA = 2026
ENTRADAS = 6
OCULTAS = 12
SALIDAS = 5
EPOCAS = 700
TASA_APRENDIZAJE = 2.0
MUESTRAS_ENTRENAMIENTO = 2400
MUESTRAS_PRUEBA = 600

RUTA_MODELO = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "modelo_red_neuronal.json"
)

NOMBRES_SALIDAS = [
    "luz_encendida",
    "calefactor",
    "aire",
    "ventana_abierta",
    "alarma",
]

_modelo = None


# ==================== UTILIDADES ====================
def _sigmoide(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -60, 60)))


def normalizar_entradas(temperatura, humedad, luz, movimiento, es_dia, clima="normal"):
    """Convierte las lecturas reales a valores entre 0 y 1.

    'clima' puede ser: 'soleado', 'lluvia', 'nieve', 'normal'.
    Se codifica como un numero entre 0 y 1 para la red neuronal.
    """
    codigos_clima = {"soleado": 0.0, "lluvia": 1.0, "nieve": 2.0, "normal": 3.0}
    clima_valor = codigos_clima.get(clima, 3.0) / 3.0
    return np.array(
        [
            (float(temperatura) - 10.0) / 30.0,
            float(humedad) / 100.0,
            min(max(float(luz), 0.0), 1023.0) / 1023.0,
            1.0 if movimiento else 0.0,
            1.0 if es_dia else 0.0,
            clima_valor,
        ],
        dtype=float,
    )


def _generar_datos(cantidad, rng):
    """
    Genera ejemplos de entrenamiento con el comportamiento esperado.
    Las variables se generan de forma independiente para que la red no
    confunda "dia" con "luz alta" y aprenda cada salida por separado.
    """
    temperatura = rng.uniform(8.0, 42.0, cantidad)
    humedad = rng.uniform(15.0, 95.0, cantidad)
    luz = rng.uniform(0.0, 1023.0, cantidad)
    movimiento = rng.integers(0, 2, cantidad).astype(float)
    es_dia = rng.integers(0, 2, cantidad).astype(float)
    clima = rng.integers(0, 4, cantidad).astype(float)  # 0 soleado, 1 lluvia, 2 nieve, 3 normal

    luz_pct = luz / 1023.0 * 100.0
    clima_lluvia_nieve = (clima == 1.0) | (clima == 2.0)

    objetivos = np.stack(
        [
            ((luz_pct < 40.0) | clima_lluvia_nieve).astype(float),   # poca luz o lluvia/nieve -> luces ON
            (temperatura < 20.0).astype(float),  # frio -> calefactor
            (temperatura > 30.0).astype(float),  # calor -> aire acondicionado
            ((es_dia == 1.0) & ~clima_lluvia_nieve).astype(float),  # dia y sin lluvia/nieve -> ventana abierta
            (temperatura > 35.0).astype(float),  # calor extremo -> alarma
        ],
        axis=1,
    )

    entradas = np.stack(
        [
            (temperatura - 10.0) / 30.0,
            humedad / 100.0,
            luz / 1023.0,
            movimiento,
            es_dia,
            clima / 3.0,
        ],
        axis=1,
    )
    return entradas, objetivos


def _precision(modelo, X, Y):
    probabilidades = _propagar(modelo, X)
    aciertos = ((probabilidades >= 0.5) == (Y >= 0.5)).mean()
    return float(aciertos)


def _propagar(modelo, X):
    ocultas = np.tanh(X @ modelo["W1"] + modelo["b1"])
    return _sigmoide(ocultas @ modelo["W2"] + modelo["b2"])


# ==================== ENTRENAMIENTO ====================
def entrenar(verbose=True):
    """Entrena la red con descenso de gradiente y guarda los pesos."""
    rng = np.random.default_rng(SEMILLA)
    X, Y = _generar_datos(MUESTRAS_ENTRENAMIENTO, rng)

    W1 = rng.normal(0.0, np.sqrt(2.0 / ENTRADAS), (ENTRADAS, OCULTAS))
    b1 = np.zeros(OCULTAS)
    W2 = rng.normal(0.0, np.sqrt(2.0 / OCULTAS), (OCULTAS, SALIDAS))
    b2 = np.zeros(SALIDAS)
    modelo = {"W1": W1, "b1": b1, "W2": W2, "b2": b2}

    for epoca in range(1, EPOCAS + 1):
        ocultas = np.tanh(X @ W1 + b1)
        salidas = _sigmoide(ocultas @ W2 + b2)

        # Error de entropia cruzada + retropropagacion
        d_salidas = (salidas - Y) / len(Y)
        dW2 = ocultas.T @ d_salidas
        db2 = d_salidas.sum(axis=0)
        d_ocultas = (d_salidas @ W2.T) * (1.0 - ocultas ** 2)
        dW1 = X.T @ d_ocultas
        db1 = d_ocultas.sum(axis=0)

        W2 -= TASA_APRENDIZAJE * dW2
        b2 -= TASA_APRENDIZAJE * db2
        W1 -= TASA_APRENDIZAJE * dW1
        b1 -= TASA_APRENDIZAJE * db1

        if verbose and (epoca % 100 == 0 or epoca == 1):
            perdida = -np.mean(
                Y * np.log(salidas + 1e-9) + (1 - Y) * np.log(1 - salidas + 1e-9)
            )
            print(f"  epoca {epoca:4d}  perdida={perdida:.4f}")

    Xv, Yv = _generar_datos(MUESTRAS_PRUEBA, rng)
    precision = _precision(modelo, Xv, Yv)

    datos = {
        "arquitectura": [ENTRADAS, OCULTAS, SALIDAS],
        "epocas": EPOCAS,
        "muestras": MUESTRAS_ENTRENAMIENTO,
        "precision": round(precision, 4),
        "salidas": NOMBRES_SALIDAS,
        "W1": W1.tolist(),
        "b1": b1.tolist(),
        "W2": W2.tolist(),
        "b2": b2.tolist(),
    }

    try:
        with open(RUTA_MODELO, "w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=1)
        if verbose:
            print(f"  modelo guardado en {RUTA_MODELO}")
    except OSError as error:
        if verbose:
            print(f"  aviso: no se pudo guardar el modelo ({error})")

    modelo.update({"precision": precision, "epocas": EPOCAS})
    if verbose:
        print(f"  precision de validacion: {precision * 100:.2f}%")
    return modelo


def cargar_modelo():
    """Carga los pesos guardados; si no existen, entrena la red."""
    try:
        with open(RUTA_MODELO, "r", encoding="utf-8") as archivo:
            datos = json.load(archivo)
        if datos.get("arquitectura") != [ENTRADAS, OCULTAS, SALIDAS]:
            raise ValueError("arquitectura distinta")
        modelo = {
            "W1": np.array(datos["W1"], dtype=float),
            "b1": np.array(datos["b1"], dtype=float),
            "W2": np.array(datos["W2"], dtype=float),
            "b2": np.array(datos["b2"], dtype=float),
            "precision": datos.get("precision", 0.0),
            "epocas": datos.get("epocas", 0),
        }
        return modelo
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        print("Entrenando la red neuronal por primera vez...")
        return entrenar(verbose=True)


def _obtener_modelo():
    global _modelo
    if _modelo is None:
        _modelo = cargar_modelo()
    return _modelo


def resumen_modelo():
    """Datos utiles para mostrar en consola o en el simulador."""
    modelo = _obtener_modelo()
    return {
        "arquitectura": f"{ENTRADAS}-{OCULTAS}-{SALIDAS}",
        "precision": round(float(modelo.get("precision", 0.0)) * 100, 2),
        "epocas": int(modelo.get("epocas", 0)),
        "salidas": list(NOMBRES_SALIDAS),
    }


# ==================== DECISIONES ====================
def decidir(temperatura, humedad, luz, movimiento, es_dia, clima="normal"):
    """
    Ejecuta la red neuronal y devuelve el estado de cada actuador.
    'luz' se recibe en escala del LDR (0-1023); 'es_dia' es True/False.
    'clima' puede ser: 'soleado', 'lluvia', 'nieve', 'normal'.
    """
    modelo = _obtener_modelo()
    entrada = normalizar_entradas(temperatura, humedad, luz, movimiento, es_dia, clima)
    probabilidades = _propagar(modelo, entrada.reshape(1, -1))[0]

    decisiones = {
        nombre: bool(probabilidad >= 0.5)
        for nombre, probabilidad in zip(NOMBRES_SALIDAS, probabilidades)
    }
    decisiones["probabilidades"] = {
        nombre: round(float(probabilidad), 4)
        for nombre, probabilidad in zip(NOMBRES_SALIDAS, probabilidades)
    }
    return decisiones


def describir(decisiones, es_dia, clima="normal"):
    """Texto corto con la decision de la red, para consola."""
    partes = [
        "luces " + ("ON" if decisiones["luz_encendida"] else "OFF"),
        "calefactor " + ("ON" if decisiones["calefactor"] else "OFF"),
        "aire " + ("ON" if decisiones["aire"] else "OFF"),
        "ventana " + ("ABIERTA" if decisiones["ventana_abierta"] else "CERRADA"),
        "alarma " + ("ON" if decisiones["alarma"] else "OFF"),
    ]
    return f"[{'DIA' if es_dia else 'NOCHE'} · {clima.upper()}] " + " | ".join(partes)


if __name__ == "__main__":
    forzar = "--entrenar" in sys.argv
    if forzar:
        modelo = entrenar(verbose=True)
    else:
        print("Red neuronal de domotica")
        print("=" * 52)
        info = resumen_modelo()
        print(f"Arquitectura: {info['arquitectura']}")
        print(f"Precision: {info['precision']}%  (epocas: {info['epocas']})")
        print("=" * 52)
        print("Pruebas de ejemplo:")
        casos = [
            (17.0, 55, 120, 1, False, "noche", "normal"),  # noche, oscuro y frio
            (28.0, 50, 800, 1, True, "dia", "soleado"),    # dia, claro y caluroso
            (24.0, 60, 700, 0, True, "dia", "lluvia"),     # dia, llueve
            (20.0, 70, 300, 0, False, "noche", "nieve"),   # noche, nieva
            (35.0, 40, 300, 1, True, "dia", "soleado"),    # dia, calor extremo
        ]
        for temp, hum, luz, mov, dia, modo, clima in casos:
            decision = decidir(temp, hum, luz, mov, dia, clima)
            print(f"  {temp:>4.1f}C hum={hum}% luz={luz:>4} mov={mov} -> "
                  + describir(decision, dia, clima))
            print(f"       probabilidades: {decision['probabilidades']}")
