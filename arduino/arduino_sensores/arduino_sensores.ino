/*
  Proyecto: Sistema de Domotica con Arduino + IA + Simulador Web
  Descripcion: Arduino Uno monitorea el ambiente (temperatura, humedad,
               luz y movimiento) y envia las lecturas por el puerto Serial
               (USB) a la PC, donde la red neuronal decide y el simulador
               web anima la casa.

  Conexiones:
  - DHT11: pin 2 (temperatura y humedad)
  - LDR (fotorresistencia): pin A0 (nivel de luz) con resistencia de 10k a GND
  - Movimiento: pin 3
      * Boton pulsador entre pin 3 y GND (INPUT_PULLUP)  <-- kit basico
      * o sensor PIR HC-SR501 OUT -> pin 3 (pon USAR_PIR 1)
  - Alimentacion: 5V y GND del Arduino

  Formato de salida (una linea cada 0.1 segundos = 10 por segundo):
      temperatura,humedad,luz,movimiento
      Ejemplo: 24.5,55.0,720,0

  Entrada (comandos desde la PC, controlan los LEDs):
      L1 / L0  -> LED amarillo encendido / apagado (luces del simulador)
      A1 / A0  -> LED rojo encendido / apagado (alarma)
*/

#include <DHT.h>

// ==================== CONFIGURACION ====================
#define DHTPIN 2
#define DHTTYPE DHT11
#define LDR_PIN A0
#define MOV_PIN 3
#define LED_AMARILLO 4
#define LED_ROJO 5

// 1 = sensor PIR HC-SR501 (activo en HIGH)
// 0 = boton pulsador del kit (activo en LOW con INPUT_PULLUP)
#define USAR_PIR 0

// Tiempo que se mantiene "movimiento = 1" despues de pulsar el boton
const unsigned long MOVIMIENTO_SOSTENIDO_MS = 8000;
// Cada cuanto se envia una linea por Serial (rapido para el simulador)
// 100 ms = 10 lecturas por segundo -> cambios casi en tiempo real.
const unsigned long INTERVALO_ENVIO_MS = 100;
// Cada cuanto se lee el DHT11 (es lento; no conviene leerlo mas seguido).
// El DHT11 entrega como maximo ~1 lectura/segundo, por eso 2 s es seguro.
const unsigned long INTERVALO_DHT_MS = 2000;
// =======================================================

DHT dht(DHTPIN, DHTTYPE);

#if USAR_PIR
  #define MOV_ACTIVO HIGH
#else
  #define MOV_ACTIVO LOW
#endif

// Ultimas lecturas validas (si el DHT11 falla no cortamos el envio)
float temperatura = 24.0;
float humedad = 55.0;
bool huboMovimiento = false;
unsigned long ultimoMovimiento = 0;
unsigned long ultimoEnvio = 0;
unsigned long ultimaLecturaDHT = 0;

// Buffer para armar los comandos que llegan de la PC (ej: "L1", "A0")
char bufferComando[16];
uint8_t indiceComando = 0;

// Lee los comandos seriales completos (terminados en salto de linea) y
// actualiza los LEDs. Se llama en cada iteracion para que responda al
// instante, sin esperar a la siguiente lectura de sensores.
void procesarComandosSerial() {
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (indiceComando > 0) {
        char cmd = bufferComando[0];
        bool tieneValor = false;
        long valor = 0;
        for (uint8_t i = 1; i < indiceComando; i++) {
          char d = bufferComando[i];
          if (d >= '0' && d <= '9') {
            valor = valor * 10 + (d - '0');
            tieneValor = true;
          }
        }
        bool encender = tieneValor && (valor != 0);
        if (cmd == 'L') {
          digitalWrite(LED_AMARILLO, encender ? HIGH : LOW);  // luces
        } else if (cmd == 'A') {
          digitalWrite(LED_ROJO, encender ? HIGH : LOW);      // alarma
        }
        indiceComando = 0;
      }
    } else if (indiceComando < sizeof(bufferComando) - 1) {
      bufferComando[indiceComando++] = c;
    }
  }
}

void setup() {
  Serial.begin(9600);
  dht.begin();

  pinMode(LDR_PIN, INPUT);
  pinMode(LED_AMARILLO, OUTPUT);
  pinMode(LED_ROJO, OUTPUT);
#if USAR_PIR
  pinMode(MOV_PIN, INPUT);
#else
  // Boton: un lado al pin 3 y el otro a GND. Sin resistencia externa.
  pinMode(MOV_PIN, INPUT_PULLUP);
#endif

  delay(400);
  Serial.println("ARDUINO_LISTO");
  Serial.println("Esperando lecturas de sensores...");
}

void loop() {
  unsigned long ahora = millis();

  // Atender primero los comandos de la PC (LEDs): respuesta inmediata.
  procesarComandosSerial();

  // El DHT11 es lento: se lee cada 2 s y se conserva el ultimo valor valido.
  if (ahora - ultimaLecturaDHT >= INTERVALO_DHT_MS) {
    ultimaLecturaDHT = ahora;
    float t = dht.readTemperature();
    float h = dht.readHumidity();
    if (!isnan(t) && !isnan(h)) {
      temperatura = t;
      humedad = h;
    }
  }

  // Luz y movimiento se envian cada INTERVALO_ENVIO_MS (100 ms) para que el
  // simulador refleje los cambios casi en tiempo real.
  if (ahora - ultimoEnvio < INTERVALO_ENVIO_MS) {
    return;
  }
  ultimoEnvio = ahora;

  // Leer nivel de luz (0 a 1023)
  int luz = analogRead(LDR_PIN);

  // Leer movimiento con memoria corta para que la red lo note
  bool detectado = (digitalRead(MOV_PIN) == MOV_ACTIVO);
  if (detectado) {
    huboMovimiento = true;
    ultimoMovimiento = ahora;
  }
  bool sostenido = huboMovimiento &&
                   (ahora - ultimoMovimiento < MOVIMIENTO_SOSTENIDO_MS);
  int movimiento = (detectado || sostenido) ? 1 : 0;

  // Enviar datos por Serial en formato CSV:
  // temperatura,humedad,luz,movimiento
  Serial.print(temperatura, 1);
  Serial.print(",");
  Serial.print(humedad, 1);
  Serial.print(",");
  Serial.print(luz);
  Serial.print(",");
  Serial.println(movimiento);
}
