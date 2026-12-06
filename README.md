# 🏠 Proyecto de Domotica con Arduino + Red Neuronal + Simulador Web

Proyecto escolar de Inteligencia Artificial. Arquitectura:

```
ARDUINO UNO (sensores, USB)  ->  RED NEURONAL (Python)  ->  SIMULADOR WEB (animaciones)
```

La red neuronal recibe las lecturas de los sensores, el modo dia/noche y el
**clima** (soleado, lluvia, nieve, normal) y decide, sin reglas escritas a
mano, el estado de:

- Las **luces** (encendidas si hay poca luz o si llueve/nieva).
- El **calefactor** (encendido si hace frio).
- El **aire acondicionado** (encendido si hace calor).
- La **ventana** (abierta de dia y sin lluvia/nieve; cerrada de noche o con mal clima).
- La **alarma** (activada si la temperatura es critica).

Este proyecto es **bajo costo, facil de armar y muy vistoso** para presentar
en la escuela. **La placa elegida para la instalacion es el Arduino Uno por
USB**; tambien se incluye una version opcional para **ESP32 por WiFi**. El
simulador dibuja la casa y anima la lluvia y la nieve segun el clima elegido.

---

## 📋 Materiales necesarios (bajo costo)

| Componente | Cantidad | Uso aproximado |
|------------|----------|----------------|
| **Arduino Uno (o clon)** | 1 | Placa principal elegida (USB) |
| ESP32 DevKit | opcional | Alternativa por WiFi |
| Protoboard (minibreadboard) | 1 | Conexiones sin soldadura |
| Cables jumpers (macho-macho) | Varios | Conectar componentes |
| Sensor DHT11 | 1 | Temperatura y humedad |
| LDR (fotorresistencia) + resistencia 10 kΩ | 1 | Nivel de luz |
| Boton pulsador | 1 | Entrada de "movimiento" (el kit no trae PIR) |
| Sensor PIR (movimiento HC-SR501) | opcional | Sustituye al boton si lo consigues |
| LED RGB (o 3 LED: rojo, verde, azul) | 1 | Indicador de estado (opcional) |
| Buzzer (zumbador piezoelectrico) | 1 | Alarma de temperatura critica (opcional) |
| Cable USB (A a B) | 1 | Alimentar y programar el Arduino |
| Computadora con Windows/Mac/Linux | 1 | Ejecutar la red y el simulador |

**Costo estimado:** Muy bajo (todos son componentes de kits de iniciacion de Arduino).

---

## 🔧 Paso 1: Armado del hardware (sin soldadura)

Para este proyecto **la placa elegida es el Arduino Uno por USB** (Opcion A):
es la mas facil de instalar y no depende del WiFi. La **ESP32 por WiFi**
(Opcion B) queda como alternativa si prefieres no usar cable a la PC.

### Opcion A: Arduino Uno por USB (placa elegida)

![Esquema de conexiones del Arduino Uno](../imagenes/esquema_conexiones_arduino.png)

```
ARDUINO UNO        COMPONENTE
-----------        ----------
5V --------------- VCC de todos los sensores
GND -------------- GND de todos los sensores
D2 --------------- DATA del DHT11
A0 --------------- Pata larga del LDR (con resistencia 10k a GND)
D3 --------------- Boton pulsador a GND (INPUT_PULLUP)
                    o OUT del PIR si consigues un HC-SR501
```

1. **DHT11 (temperatura/humedad):** VCC → 5V, GND → GND, DATA → D2.
2. **LDR (sensor de luz):** un lado → 5V; el otro → A0 **y** a GND con 10 kΩ.
3. **Movimiento (boton):** un lado del boton → D3; el otro → GND. El sketch usa
   `INPUT_PULLUP`, asi que no hace falta resistencia externa: al pulsarlo se
   reporta "movimiento" y se mantiene 8 segundos para que la red lo note.
   > El kit no incluye PIR. Si consigues un **HC-SR501**, conectalo a 5 V, su
   > salida a D3 y pon `#define USAR_PIR 1` en el sketch.
4. **Opcional:** buzzer/LED a otro pin para avisos locales.

> **Nota:** No necesitas soldar nada. Todo se arma con cables jumpers en la protoboard.

### Opcion B: ESP32 por WiFi (alternativa, sin cable a la PC)

```
ESP32 DEVKIT        COMPONENTE
-----------        ----------
3V3 -------------- VCC del DHT11 y un lado del LDR
GND -------------- GND del DHT11, resistencia 10k y un lado del boton
GPIO 4 ------------ DATA del DHT11
GPIO 34 ----------- union LDR / resistencia 10k (medicion de luz)
GPIO 25 ----------- otro lado del boton pulsador (INPUT_PULLUP)
```

1. **DHT11:** VCC → 3V3, GND → GND, DATA → GPIO 4.
2. **LDR:** 3V3 → LDR → GPIO 34 → resistencia 10 kΩ → GND.
3. **Boton pulsador:** GPIO 25 → boton → GND. Al pulsarlo se reporta
   "movimiento" durante unos segundos.
   > El kit no incluye PIR. Si consigues un **HC-SR501**, conectalo a 5 V y su
   > salida a GPIO 25, y pon `#define USAR_PIR 1` en el sketch.
4. **Opcional:** buzzer/LED a otro GPIO para avisos locales.

---

## 💻 Paso 2: Instalacion de software en la computadora

### 2.1 Instalar Python

Si no tienes Python, descargalo de: https://www.python.org/

Durante la instalacion, marca la casilla **"Add Python to PATH"**.

### 2.2 Instalar librerias de Python

Abre una terminal (PowerShell o CMD) en la carpeta `codigo/python/` y ejecuta:

```bash
pip install -r requirements.txt
```

Esto instalara:

- `pyserial` – para comunicarse con Arduino
- `requests` – para enviar decisiones al simulador
- `flask` – servidor web del simulador
- `numpy` – calculo de la red neuronal (matrices y entrenamiento)

### 2.3 Instalar Arduino IDE

Descarga e instala Arduino IDE desde: https://www.arduino.cc/

---

## 📤 Paso 3: Cargar el codigo en la placa

### Opcion A: Arduino Uno por USB (placa elegida)

1. Conecta el Arduino a tu PC con el cable USB.
2. En Arduino IDE selecciona la placa "Arduino Uno" y **anota el puerto COM**
   (Herramientas > Puerto).
3. Abre `codigo/arduino/arduino_sensores/arduino_sensores.ino` y pulsa **Subir**.
4. Abre el **Monitor Serial** a 9600 baudios; veras lineas como:

   ```
   26.5,45.2,150,1
   ```

   El orden es: temperatura, humedad, luz (0-1023), movimiento (0/1).

   El Arduino envia una linea **cada 0.1 s (10 veces por segundo)** para que el
   simulador refleje los cambios casi en tiempo real. La temperatura y la
   humedad se leen del DHT11 cada 2 s (el sensor es lento); la luz y el boton
   se actualizan en cada envio.

> **Importante:** Mientras uses `ia_decisiones.py`, el Monitor Serial debe
> estar **cerrado**, porque solo un programa puede usar el puerto COM a la vez.

### Opcion B: ESP32 por WiFi (alternativa)

1. Abre Arduino IDE e instala el paquete **"esp32 by Espressif Systems"**
   (Archivo > Preferencias > Gestor de tarjetas).
2. Instala las librerias **DHT sensor library** y **Adafruit Unified Sensor**.
3. Abre `codigo/esp32/esp32_sensores.ino`.
4. Cambia al inicio del archivo:
   - `WIFI_SSID` y `WIFI_PASSWORD` (red de **2.4 GHz**).
   - `SERVIDOR`: la IPv4 de tu PC que ejecuta `servidor.py`
     (`ipconfig` en Windows → "Direccion IPv4", ej. `192.168.0.105`).
5. Selecciona la placa **ESP32 Dev Module**, el puerto COM y pulsa **Subir**.
6. Abre el **Monitor Serie** a **115200 baudios**. Deberias ver:

   ```
   WiFi conectado. IP de la ESP32: 192.168.0.57
   Enviando a: http://192.168.0.105:5001/esp32
   T: 24.0 C | H: 55.0 % | Luz: 700 | Mov: NO | Modo: dia
     Enviado al simulador (HTTP 200).
   ```

> La ESP32 y la PC deben estar en la misma red WiFi. Si el router aisla
> clientes, desactiva esa opcion o usa un punto de acceso movil.

---

## 🔌 Paso 4 (opcional): Cambiar el puerto COM si esta en uso

Si el puerto predeterminado (COM3) lo esta usando otro proyecto, puedes usar
otro puerto de 3 formas:

### Opcion A: Argumento de linea de comandos (mas rapido)
```bash
python ia_decisiones.py COM4
```
Reemplaza `COM4` por el puerto que use tu Arduino.

### Opcion B: Variable de entorno (Windows)
```powershell
set PUERTO_ARDUINO=COM4
python ia_decisiones.py
```

### Opcion C: Variable de entorno (Linux/Mac)
```bash
export PUERTO_ARDUINO=/dev/ttyUSB0
python ia_decisiones.py
```

### Opcion D: Editar el codigo
Abre `codigo/python/ia_decisiones.py` y cambia la linea:

```python
PUERTO_POR_DEFECTO = "COM3"
```

por el puerto que necesites, por ejemplo `"COM4"` o `"COM5"`.

---

## 🧠 La red neuronal

El archivo `codigo/python/red_neuronal.py` implementa un **perceptron
multicapa** con `numpy`:

```
Entradas (6)                  Capa oculta (12, tanh)        Salidas (5, sigmoide)
------------------            ----------------------        ---------------------
temperatura normalizada  -->                          -->  luces ON/OFF
humedad normalizada      -->                          -->  calefactor ON/OFF
luz ambiental (0-1023)   -->      12 neuronas        -->  aire acondicionado ON/OFF
movimiento (0/1)         -->                          -->  ventana abierta/cerrada
es de dia (0/1)          -->                          -->  alarma ON/OFF
clima (soleado/lluvia/
      nieve/normal)      -->
```

El clima se codifica como `soleado = 0.0`, `lluvia = 1.0`, `nieve = 2.0`,
`normal = 3.0` (dividido entre 3 para la red). La red aprende que:

- **Lluvia / nieve** → luces encendidas y ventana cerrada.
- **Soleado / normal** → luces apagadas con luz suficiente y ventana abierta de dia.
- **Frio** (< 20 °C) → calefactor; **calor** (> 26 °C) → aire; **> 33 °C** → alarma.

- Se entrena con descenso de gradiente y retropropagacion.
- Usa 2400 ejemplos de entrenamiento y 600 de validacion.
- Precision de validacion: **98.4 %**.
- La primera vez se entrena solo y guarda los pesos en
  `codigo/python/modelo_red_neuronal.json`.
- En las siguientes ejecuciones carga el modelo ya entrenado (arranque inmediato).
- Si cambia el numero de entradas (por ejemplo, al agregar el clima), el
  modelo viejo se descarta y se reentrena automaticamente.

Puedes probar la red sola:

```bash
cd codigo/python
python red_neuronal.py
```

Salida de ejemplo:

```
Arquitectura: 6-12-5
Precision: 98.4%  (epocas: 700)
 24.0C hum=60% luz= 700 mov=0 -> [DIA · LLUVIA] luces ON | calefactor OFF | aire OFF | ventana CERRADA | alarma OFF
```

Si quieres reentrenarla desde cero:

```bash
python red_neuronal.py --entrenar
```

---

## 🚀 Paso 5: Ejecutar el sistema completo

Primero inicia siempre el **simulador web**. Luego:

- Con **Arduino Uno por USB** (placa elegida): abre tambien el motor de IA en otra terminal.
- Con **ESP32 por WiFi** (alternativa): no hace falta nada mas.

### Terminal A – Simulador web (SUN CLUB)

```bash
cd codigo/simulador_web
python servidor.py
```

Veras algo como:

```
SUN CLUB - SIMULADOR WEB CASA DOMOTICA
==================================================
Abriendo en: http://localhost:5001
Presiona Ctrl+C para detener
==================================================
```

Luego abre tu navegador en: **http://localhost:5001**

Veras una **casita de munecas estilo Haricot Vert** con el branding
**SUN CLUB**. La pagina tiene tres paneles:

| Panel | Que muestra |
|-------|-------------|
| **Estado del sistema** | Modo (dia/noche), clima actual, chips de cada actuador (luces, calefactor, aire, ventana, alarma) y la precision de la red |
| **Sensores** | Temperatura (°C), humedad (%), luz (%) y movimiento (Si/No) |
| **Modo y sensores** | Botones **Dia / Noche**, botones de **clima** (Soleado / Lluvia / Nieve / Normal) y controles deslizantes para simular las lecturas sin hardware |

> **Ideal para ensayar la presentacion:** los botones **Dia / Noche**, los
> botones de **clima** y los deslizadores de temperatura, luz y humedad
> permiten mostrar como la red cambia sus decisiones aunque la placa no este
> conectada. El boton **Reiniciar simulacion** vuelve al estado inicial.

### Terminal B – Motor de IA (red neuronal)

Solo si usas **Arduino Uno por USB** (la placa elegida). Con la ESP32 por WiFi
no necesitas este programa: la placa envia directo a `/esp32` y el servidor
ejecuta la red.

```bash
cd codigo/python
python ia_decisiones.py
```

El script:

1. Carga la red neuronal (o la entrena la primera vez).
2. Lee las lecturas del Arduino por el puerto Serial.
3. Consulta el modo **dia/noche** y el **clima** elegidos en el simulador (`GET /estado`).
4. Ejecuta la red con temperatura, humedad, luz, movimiento, modo y clima.
5. Envia las lecturas y la decision al simulador (`POST /comando`).

Veras las lecturas y la decision de la red en tiempo real:

```
T: 19.0 C | H: 55% | Luz: 100 | Movimiento: SI
Red neuronal: [NOCHE · LLUVIA] luces ON | calefactor ON | aire OFF | ventana CERRADA | alarma OFF
Decision enviada al simulador.
```

### ¿Que se envian entre programas?

La IA manda cada decision al simulador con un `POST` a
`http://localhost:5001/comando` en formato JSON, incluyendo el modo, el clima,
las lecturas y el estado de cada actuador:

```json
{
  "accion": "decision_red_neuronal",
  "origen": "arduino",
  "modo": "noche",
  "clima": "lluvia",
  "temperatura": 19.0,
  "humedad": 55,
  "luz": 100,
  "movimiento": 1,
  "luz_encendida": true,
  "calefactor": true,
  "aire": false,
  "ventana_abierta": false,
  "alarma": false
}
```

El simulador guarda ese estado y la pagina lo consulta cada segundo en
`GET /estado`, de modo que los valores de los sensores y las animaciones
siempre coinciden con lo que midio la placa. El propio servidor vuelve a
evaluar la red con las lecturas recibidas, asi que las decisiones que se
muestran siempre salen de la red neuronal.

### Endpoints del simulador

| Metodo | Ruta | Uso |
|--------|------|-----|
| `GET` | `/` | Pagina de la casa |
| `GET` | `/estado` | Sensores, modo, clima, actuadores y datos del modelo |
| `POST` | `/comando` | Recibe sensores desde `ia_decisiones.py` (Arduino) |
| `POST` | `/sensor` | Recibe sensores simulados desde la interfaz |
| `POST` | `/esp32` | Recibe las lecturas de la ESP32 por WiFi |
| `POST` | `/modo` | Cambia entre `dia` y `noche` |
| `POST` | `/clima` | Cambia el clima: `soleado`, `lluvia`, `nieve`, `normal` |
| `POST` | `/reiniciar` | Vuelve al estado inicial de la demo |

---

## 🧪 Paso 6: Pruebas reales

Prueba cada caso moviendo los sensores o cambiando el ambiente:

| Prueba | Que hacer | Que debe pasar en el simulador |
|--------|-----------|-------------------------------|
| **Modo noche** | Pulsar **Noche** | Fondo oscuro, luna y estrellas, **ventana cerrada** |
| **Modo dia** | Pulsar **Dia** | Fondo claro y **ventana abierta** si no llueve ni nieva |
| **Soleado** | Pulsar **Soleado** con luz alta | **Luces apagadas** y **ventana abierta** |
| **Lluvia** | Pulsar **Lluvia** (aunque haya luz alta) | **Luces encendidas** y **ventana cerrada** |
| **Nieve** | Pulsar **Nieve** | **Luces encendidas**, **ventana cerrada** y **calefactor** si hace frio |
| **Normal** | Pulsar **Normal** | Se comporta como un dia comun: decide segun luz y temperatura |
| **Poca luz** | Tapar el LDR con la mano (o bajar el deslizador de luz) | **Luces encendidas** (halo amarillo en la sala) |
| **Mucha luz** | Iluminar el LDR (o subir el deslizador) | **Luces apagadas** |
| **Frio** | Enfriar el DHT11 por debajo de 20 °C (o bajar el deslizador) | **Calefactor encendido** (resistencia naranja y ondas de calor) |
| **Calor** | Calentar el DHT11 por encima de 26 °C (o subir el deslizador) | **Aire acondicionado encendido** (flujo azul) |
| **Calor extremo** | Superar 33 °C | **Alarma** parpadeando en el techo |
| **Movimiento** | Pulsar el boton (o moverte frente al PIR, o marcar la casilla) | Se refleja en las lecturas que recibe la red |

Puedes ver los cambios tanto en el simulador web (navegador) como en la
consola del motor de IA.

### Prueba sin hardware

Si todavia no tienes la placa a mano, usa los paneles **Modo y sensores** del
simulador. Tambien puedes enviar lecturas desde PowerShell:

```powershell
Invoke-RestMethod -Uri "http://localhost:5001/sensor" -Method Post `
  -ContentType "application/json" `
  -Body '{"temperatura":16,"humedad":60,"luz":60,"movimiento":1,"modo":"noche"}'
```

Para cambiar el modo:

```powershell
Invoke-RestMethod -Uri "http://localhost:5001/modo" -Method Post `
  -ContentType "application/json" -Body '{"modo":"noche"}'
```

Para cambiar el clima:

```powershell
Invoke-RestMethod -Uri "http://localhost:5001/clima" -Method Post `
  -ContentType "application/json" -Body '{"clima":"lluvia"}'
```

---

## 📁 Estructura de archivos

```
codigo/
├── arduino/
│   └── arduino_sensores/
│       └── arduino_sensores.ino  # Arduino Uno -> Serial (4 valores, cada 0.1 s)
├── esp32/
│   └── esp32_sensores.ino        # ESP32 -> WiFi HTTP /esp32
├── python/
│   ├── red_neuronal.py            # Red neuronal 6-12-5 (entrena y decide)
│   ├── modelo_red_neuronal.json   # Pesos entrenados (se genera solo)
│   ├── ia_decisiones.py           # Lectura serial + red neuronal + envio
│   └── requirements.txt           # Librerias de Python necesarias
└── simulador_web/
    └── servidor.py                # Flask: casa animada y endpoints
```

---

## ✅ Lista de verificacion antes de presentar

- [ ] Arduino Uno conectado por USB y `arduino_sensores.ino` subido
- [ ] Monitor Serial cerrado y puerto COM correcto
- [ ] Librerias instaladas (`pip install -r requirements.txt`)
- [ ] Simulador web ejecutandose (`python servidor.py`)
- [ ] Navegador abierto en `http://localhost:5001`
- [ ] Red neuronal 6-12-5 cargada (se ve la precision en el panel)
- [ ] Motor de IA ejecutandose (`python ia_decisiones.py`)
- [ ] Modo **Dia** y **Noche** probados
- [ ] Clima **Soleado**, **Lluvia**, **Nieve** y **Normal** probados (lluvia y nieve se animan en la casa)
- [ ] Sensores respondiendo (lecturas cambiantes en consola o `/estado`)
- [ ] (Opcional, ESP32) `SERVIDOR` apunta a la IPv4 de la PC

---

## 🎯 ¿Por que este proyecto es bueno para presentar?

1. **Bajo costo:** No necesitas equipos caros.
2. **Sin soldadura:** Todo se arma en minutos en una protoboard.
3. **Inteligencia artificial real:** Las decisiones no son `if` escritos a
   mano, sino la salida de una red neuronal entrenada.
4. **Vistoso:** La casa anima ventana, luces, calefactor, aire, alarma y ademas
   la **lluvia** y la **nieve** al elegir el clima.
5. **Tiempo real:** Se ve la reaccion inmediata al cambiar el ambiente.
6. **Facil de instalar:** Basta un **Arduino Uno** con cable USB (la placa
   elegida); la ESP32 por WiFi queda como alternativa.
7. **Facil de explicar:** Arduino mide → red neuronal decide → simulador anima.

¡Exito con tu presentacion escolar!
