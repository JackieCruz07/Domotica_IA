/*
 * ============================================================
 *  SUN CLUB - Sensores con ESP32 por WiFi
 * ============================================================
 *  Flujo:
 *
 *    DHT11 + LDR + boton  ->  ESP32  ->  WiFi  ->  Flask
 *                                                  |
 *                                    red neuronal 6-12-5
 *                                                  |
 *                                             simulador web
 *
 *  La ESP32 NO ejecuta la red neuronal: solo lee los sensores y
 *  envia las lecturas por HTTP a la PC, donde el simulador ejecuta
 *  la red neuronal y actualiza la casa. El clima (soleado, lluvia,
 *  nieve, normal) se elige en la pagina web, no en la ESP32.
 *
 *  Placa: ESP32 DevKit (cualquier modulo con WiFi)
 *  Arduino IDE: instala el paquete "esp32 by Espressif Systems"
 *  Librerias: DHT sensor library + Adafruit Unified Sensor
 *
 *  Conexiones (ver README para el diagrama):
 *
 *    DHT11 VCC  -> 3V3        DHT11 DATA -> GPIO 4
 *    DHT11 GND  -> GND
 *
 *    LDR: 3V3 -> LDR -> GPIO 34 -> resistencia 10k -> GND
 *
 *    Boton pulsador: GPIO 25 -> boton -> GND  (usa INPUT_PULLUP)
 *    (si tienes PIR HC-SR501: VCC -> VIN 5V, GND, OUT -> GPIO 25)
 * ============================================================
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <DHT.h>

// ==================== CONFIGURA AQUI ====================
const char* WIFI_SSID     = "TU_RED_WIFI";       // red de 2.4 GHz
const char* WIFI_PASSWORD = "TU_CONTRASENA";

// IP de la computadora que ejecuta servidor.py (ipconfig -> IPv4)
// Puede cambiar si el router asigna otra IP por DHCP: verifica antes de subir.
const char* SERVIDOR = "192.168.0.105";
const uint16_t PUERTO = 5001;

// ==================== PINES ====================
#define PIN_DHT          4     // DATA del DHT11
#define TIPO_DHT         DHT11
#define PIN_LUZ          34    // ADC1 (GPIO 32-39); no usar ADC2 con WiFi
#define PIN_MOVIMIENTO   25    // boton pulsador del kit (a GND)

// 1 = PIR HC-SR501 (no viene en el kit, recomendado)
// 0 = boton pulsador del kit (INPUT_PULLUP, se pulsa para simular movimiento)
#define USAR_PIR 0

// 1 = el modo dia/noche se calcula con la luz medida
// 0 = el modo lo controla el boton Dia/Noche del simulador
#define MODO_AUTOMATICO 1

// ==================== CALIBRACION DEL LDR ====================
// Abre el Monitor Serie, tapa el LDR y anota el valor "ADC".
// Luego iluminalo fuerte y anota el otro valor. Ajusta aqui.
const int LUZ_ADC_OSCURO = 150;    // lectura ADC con poca luz
const int LUZ_ADC_CLARO  = 3600;   // lectura ADC con luz fuerte

// Umbrales del modo automatico (escala 0-1023, con histeresis)
const int UMBRAL_NOCHE = 260;
const int UMBRAL_DIA   = 420;

// ==================== TIEMPOS ====================
const unsigned long INTERVALO_MS = 2000;   // envio cada 2 segundos
const unsigned long MOVIMIENTO_SOSTENIDO_MS = 8000;  // mantener "Si" 8 s

// ==================== OBJETOS ====================
DHT dht(PIN_DHT, TIPO_DHT);

#if USAR_PIR
  #define MOVIMIENTO_ACTIVO HIGH
#else
  #define MOVIMIENTO_ACTIVO LOW
#endif

// Ultimas lecturas validas (si el DHT11 falla, no rompemos el envio)
float temperatura = 24.0;
float humedad     = 55.0;
bool  modoDia     = true;
bool  huboMovimiento = false;
unsigned long ultimoMovimiento = 0;
unsigned long ultimoEnvio = 0;

// ==================== WIFI ====================
void conectarWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.print("Conectando a WiFi");
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);          // mas estable para HTTP cada 2 s
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  unsigned long inicio = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - inicio < 15000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("WiFi conectado. IP de la ESP32: ");
    Serial.println(WiFi.localIP());
    Serial.print("Enviando a: http://");
    Serial.print(SERVIDOR);
    Serial.print(":");
    Serial.print(PUERTO);
    Serial.println("/esp32");
  } else {
    Serial.println("No se pudo conectar.");
    Serial.println("Revisa: red de 2.4 GHz, SSID, contrasena y que el router no aisle clientes.");
  }
}

// ==================== SENSORES ====================
int leerLuz() {
  long suma = 0;
  for (int i = 0; i < 8; i++) {
    suma += analogRead(PIN_LUZ);
    delay(2);
  }
  int crudo = suma / 8;

  // Convertir la lectura ADC (0-4095) a la escala 0-1023 del Arduino
  float luz = (crudo - LUZ_ADC_OSCURO) * 1023.0 /
              (LUZ_ADC_CLARO - LUZ_ADC_OSCURO);
  if (luz < 0) luz = 0;
  if (luz > 1023) luz = 1023;
  Serial.print("  LDR ADC=");
  Serial.print(crudo);
  Serial.print(" -> luz=");
  Serial.println((int)luz);
  return (int)luz;
}

bool leerMovimiento() {
  bool detectado = (digitalRead(PIN_MOVIMIENTO) == MOVIMIENTO_ACTIVO);
  if (detectado) {
    huboMovimiento = true;
    ultimoMovimiento = millis();
  }
  bool sostenido = huboMovimiento &&
                   (millis() - ultimoMovimiento < MOVIMIENTO_SOSTENIDO_MS);
  return detectado || sostenido;
}

void leerDHT() {
  float t = dht.readTemperature();
  float h = dht.readHumidity();

  if (!isnan(t)) temperatura = t;
  if (!isnan(h)) humedad = h;

  if (isnan(t) || isnan(h)) {
    Serial.println("  DHT11: lectura invalida, uso el ultimo valor valido.");
  }
}

String calcularModo(int luz) {
  // Histeresis: evita parpadeos cerca del umbral
  if (luz < UMBRAL_NOCHE) modoDia = false;
  else if (luz > UMBRAL_DIA) modoDia = true;
  return modoDia ? "dia" : "noche";
}

// ==================== ENVIO AL SIMULADOR ====================
void enviarLecturas() {
  leerDHT();
  int luz = leerLuz();
  bool movimiento = leerMovimiento();
  String modo = calcularModo(luz);

  String payload = "{\"temperatura\":" + String(temperatura, 1) +
                   ",\"humedad\":" + String(humedad, 1) +
                   ",\"luz\":" + String(luz) +
                   ",\"movimiento\":" + String(movimiento ? 1 : 0);
#if MODO_AUTOMATICO
  payload += ",\"modo\":\"" + modo + "\"";
#endif
  payload += "}";

  Serial.print("T: ");
  Serial.print(temperatura, 1);
  Serial.print(" C | H: ");
  Serial.print(humedad, 1);
  Serial.print(" % | Luz: ");
  Serial.print(luz);
  Serial.print(" | Mov: ");
  Serial.print(movimiento ? "SI" : "NO");
  Serial.print(" | Modo: ");
  Serial.println(modo);

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("  Sin WiFi: no se envio la lectura.");
    return;
  }

  HTTPClient http;
  String url = String("http://") + SERVIDOR + ":" + String(PUERTO) + "/esp32";

  http.begin(url);
  http.setTimeout(4000);
  http.addHeader("Content-Type", "application/json");

  int codigo = http.POST(payload);
  if (codigo == 200) {
    Serial.println("  Enviado al simulador (HTTP 200).");
  } else if (codigo > 0) {
    Serial.print("  Respuesta HTTP inesperada: ");
    Serial.println(codigo);
    Serial.println(http.getString());
  } else {
    Serial.print("  Error de conexion: ");
    Serial.println(http.errorToString(codigo));
  }
  http.end();
}

// ==================== SETUP / LOOP ====================
void setup() {
  Serial.begin(115200);
  delay(600);
  Serial.println();
  Serial.println("SUN CLUB - ESP32 + sensores -> red neuronal");

  dht.begin();
  analogReadResolution(12);   // 0-4095

  pinMode(PIN_LUZ, INPUT);
#if USAR_PIR
  pinMode(PIN_MOVIMIENTO, INPUT);
  Serial.println("Movimiento: PIR HC-SR501 (deja calentar 30-60 s)");
#else
  pinMode(PIN_MOVIMIENTO, INPUT_PULLUP);
  Serial.println("Movimiento: boton pulsador del kit (GPIO 25)");
#endif

  conectarWiFi();
  Serial.println("Listo. Esperando lecturas...");
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    conectarWiFi();
    delay(500);
    return;
  }

  if (millis() - ultimoEnvio >= INTERVALO_MS) {
    ultimoEnvio = millis();
    enviarLecturas();
  }

  delay(10);
}
