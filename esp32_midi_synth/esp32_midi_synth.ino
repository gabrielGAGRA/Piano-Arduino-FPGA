// Sintetizador MIDI 1.0 em tempo real para ESP32-S3 com TinySoundFont (tsf.h)
// e saida de audio digital I2S para DAC externo PCM5102A (44.1 kHz, 16-bit,
// Estereo).
//
// Usa bibliotecas já existentes (tsf.h) para simples uso do soundfont.
//
// Arquitetura:
//   - Recebe pacotes MIDI 1.0 de 24 bits (3 bytes) via UART1 em 115200 bps
//     (8N1) provenientes do FPGA Cyclone V (DE0-CV).
//   - Sincroniza os frames de 24 bits automaticamente pelo MSB:
//       * Status (MSB = 1, >= 0x80): inicia novo frame e guarda status.
//       * Dados  (MSB = 0, <  0x80): guarda nota (Byte 1) e vel (Byte 2).
//   - Enfileira os eventos MIDI em fila FreeRTOS thread-safe (sem bloqueio)
//     e protege o estado interno do TinySoundFont (tsf*) com mutex.
//   - Renderiza blocos curtos de 64 frames (~1.45 ms por bloco) em 44100 Hz
//     Estereo e transmite via DMA I2S ao DAC PCM5102A.
//
// Compatibilidade:
//   - ESP32-S3 (Arduino IDE / PlatformIO - Core ESP32 v2.x e v3.x).
//   - Requer `tsf.h` (TinySoundFont) e `piano_sf2.h` (gerado pelo script
//     `sf2_to_header.py`) na mesma pasta do sketch.

#include <Arduino.h>
#include <driver/i2s.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/semphr.h>

#define TSF_IMPLEMENTATION
#include "tsf.h"
#include "piano_sf2.h"

// Configuracao de Pinos e Parametros de Hardware (ESP32-S3)

// Pinos da UART1 conectada ao pino `saida_serial` do FPGA DE0-CV (3.3V LVTTL).
#ifndef UART_RX_PIN
#define UART_RX_PIN 18
#endif

#ifndef UART_TX_PIN
#define UART_TX_PIN 17
#endif

constexpr int kUartRxPin = UART_RX_PIN;
constexpr int kUartTxPin = UART_TX_PIN;
constexpr uint32_t kUartBaudRate = 115200;
constexpr int kUartRxBufSize = 1024;

// Pinos do barramento I2S conectados ao modulo DAC PCM5102A.
// (PCM5102A: SCK no GND, LCK -> LRCK, DIN -> DOUT, BCK -> BCLK).
#ifndef I2S_LRCK_PIN
#define I2S_LRCK_PIN 4
#endif

#ifndef I2S_DOUT_PIN
#define I2S_DOUT_PIN 5
#endif

#ifndef I2S_BCLK_PIN
#define I2S_BCLK_PIN 6
#endif

constexpr int kI2sLrckPin = I2S_LRCK_PIN;
constexpr int kI2sDoutPin = I2S_DOUT_PIN;
constexpr int kI2sBclkPin = I2S_BCLK_PIN;
constexpr i2s_port_t kI2sPortNum = I2S_NUM_0;

// Parametros de sintese e baixa latencia (< 6 ms).
constexpr int kSampleRateHz = 48000;   // 48 kHz (razao exata 2:1 sobre SoundFont 24 kHz).
constexpr int kAudioBlockFrames = 256; // ~5.33 ms por bloco @ 48 kHz (margem robusta contra jitter de Flash).
constexpr int kMaxPolyphonyVoices = 7; // 7 vozes mono (7 notas simultaneas).
constexpr float kGlobalGainDb = 4.0f;  // +4 dB: compensa kVelRef=64 mantendo headroom contra clipping digital em picos.
constexpr UBaseType_t kMidiQueueLength = 128;

// Estruturas e Variaveis Globais

struct MidiEvent
{
  uint8_t status;
  uint8_t data1; // Nota MIDI (0..127) ou numero do Control Change.
  uint8_t data2; // Velocity (0..127) ou valor do Control Change.
};

static tsf *tsf_inst = nullptr;
static SemaphoreHandle_t tsf_mutex = nullptr;
static QueueHandle_t midi_queue = nullptr;

// Estado do parser MIDI 1.0 com sincronismo pelo MSB (bit 7).
static uint8_t status_byte = 0;
static uint8_t data_buf[2] = {0, 0};
static uint8_t data_idx = 0;

// Buffer mono em float para DSP + buffer intercalado L=R de 16 bits assinado.
static float mono_buf[kAudioBlockFrames];
static int16_t audio_buf[kAudioBlockFrames * 2];

// Reverb de sala leve (Schroeder: 4 comb com damping + 2 all-pass em serie @ 48 kHz).
namespace
{
  constexpr int kCombDelays[4] = {1687, 1601, 2053, 2251};
  constexpr int kAllpassDelays[2] = {347, 113};
  constexpr float kCombFeedback = 0.72f;
  constexpr float kCombDamp = 0.35f;
  constexpr float kAllpassFeedback = 0.50f;
  constexpr float kReverbDry = 0.92f;
  constexpr float kReverbWet = 0.14f;

  float comb_buf0[kCombDelays[0]];
  float comb_buf1[kCombDelays[1]];
  float comb_buf2[kCombDelays[2]];
  float comb_buf3[kCombDelays[3]];
  float *const kCombPtrs[4] = {comb_buf0, comb_buf1, comb_buf2, comb_buf3};
  int comb_idx[4] = {0, 0, 0, 0};
  float comb_lp[4] = {0.0f, 0.0f, 0.0f, 0.0f};

  float allpass_buf0[kAllpassDelays[0]];
  float allpass_buf1[kAllpassDelays[1]];
  float *const kAllpassPtrs[2] = {allpass_buf0, allpass_buf1};
  int allpass_idx[2] = {0, 0};

  inline float Undenormalize(float x)
  {
    return (x > -1e-15f && x < 1e-15f) ? 0.0f : x;
  }

  void ApplyRoomReverb(float *buf, int frames)
  {
    for (int i = 0; i < frames; ++i)
    {
      const float in = buf[i];
      float wet = 0.0f;

      for (int c = 0; c < 4; ++c)
      {
        const int idx = comb_idx[c];
        const float delayed = kCombPtrs[c][idx];
        comb_lp[c] = Undenormalize(delayed * (1.0f - kCombDamp) + comb_lp[c] * kCombDamp);
        kCombPtrs[c][idx] = Undenormalize(in + comb_lp[c] * kCombFeedback);
        comb_idx[c] = (idx + 1 >= kCombDelays[c]) ? 0 : (idx + 1);
        wet += delayed;
      }
      wet *= 0.25f;

      for (int a = 0; a < 2; ++a)
      {
        const int idx = allpass_idx[a];
        const float delayed = kAllpassPtrs[a][idx];
        const float out_ap = delayed - wet;
        kAllpassPtrs[a][idx] = Undenormalize(wet + delayed * kAllpassFeedback);
        allpass_idx[a] = (idx + 1 >= kAllpassDelays[a]) ? 0 : (idx + 1);
        wet = out_ap;
      }

      buf[i] = in * kReverbDry + wet * kReverbWet;
    }
  }
} // namespace

// Inicializacao do Periferico I2S (PCM5102A)

static bool InitI2sPcm5102a()
{
  i2s_config_t i2s_cfg = {};
  i2s_cfg.mode = static_cast<i2s_mode_t>(I2S_MODE_MASTER | I2S_MODE_TX);
  i2s_cfg.sample_rate = kSampleRateHz;
  i2s_cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
  i2s_cfg.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
  i2s_cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  i2s_cfg.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
  i2s_cfg.dma_buf_count = 6;
  i2s_cfg.dma_buf_len = kAudioBlockFrames;
  i2s_cfg.use_apll = false;
  i2s_cfg.tx_desc_auto_clear = true;

  if (i2s_driver_install(kI2sPortNum, &i2s_cfg, 0, nullptr) != ESP_OK)
  {
    return false;
  }

  i2s_pin_config_t pin_cfg = {};
  // PCM5102A gera MCLK internamente via PLL (SCK conectado ao GND).
  pin_cfg.mck_io_num = I2S_PIN_NO_CHANGE;
  pin_cfg.bck_io_num = kI2sBclkPin;
  pin_cfg.ws_io_num = kI2sLrckPin;
  pin_cfg.data_out_num = kI2sDoutPin;
  pin_cfg.data_in_num = I2S_PIN_NO_CHANGE;

  if (i2s_set_pin(kI2sPortNum, &pin_cfg) != ESP_OK)
  {
    return false;
  }

  i2s_zero_dma_buffer(kI2sPortNum);
  return true;
}

// Aplicacao Thread-Safe de Eventos MIDI no TinySoundFont

static void ApplyMidiEvent(const MidiEvent *ev)
{
  if (tsf_inst == nullptr || ev == nullptr)
  {
    return;
  }

  const uint8_t cmd_type = ev->status & 0xF0;
  const uint8_t nota = ev->data1 & 0x7F;
  const uint8_t velocity = ev->data2 & 0x7F;

  if (cmd_type == 0x90)
  {
    if (velocity > 0)
    {
      // Note On (0x90 com velocity > 0). Curva quadratica para loudness perceptual natural.
      const float norm_vel = static_cast<float>(velocity) / 127.0f;
      tsf_note_on(tsf_inst, 0, nota, norm_vel * norm_vel);
    }
    else
    {
      // Note On com velocity == 0 equivale a Note Off no padrao MIDI 1.0.
      tsf_note_off(tsf_inst, 0, nota);
    }
  }
  else if (cmd_type == 0x80)
  {
    // Note Off (0x80).
    tsf_note_off(tsf_inst, 0, nota);
  }
  else if (cmd_type == 0xB0)
  {
    // Control Change (0xB0), ex: CC 64 (Sustain) ou CC 123 (All Notes Off).
    tsf_channel_midi_control(tsf_inst, 0, nota, velocity);
  }
}

// Parser UART MIDI 1.0 (Sincronismo Automatico de 24 bits pelo MSB)

static void EnqueueMidiEvent(uint8_t status, uint8_t d1, uint8_t d2)
{
  if (midi_queue != nullptr)
  {
    MidiEvent ev;
    ev.status = status;
    ev.data1 = d1;
    ev.data2 = d2;
    xQueueSend(midi_queue, &ev, 0);
  }
}

static void ProcessMidiByte(uint8_t byte_in)
{
  // Mensagens System Real-Time (0xF8..0xFF) tem 1 byte e nao afetam status.
  if (byte_in >= 0xF8)
  {
    return;
  }

  if ((byte_in & 0x80) != 0)
  {
    // Byte de Status (MSB == 1): alinha imediatamente o frame de 24 bits.
    status_byte = byte_in;
    data_idx = 0;
  }
  else if (status_byte != 0)
  {
    // Byte de Dados (MSB == 0): acumula nota e velocity.
    data_buf[data_idx++] = byte_in;

    if (data_idx >= 2)
    {
      EnqueueMidiEvent(status_byte, data_buf[0], data_buf[1]);
      data_idx = 0;
    }
  }
}

static void PollUartMidi()
{
  // Leitura da UART1 (FPGA DE0-CV via pino GPIO 18)
  while (Serial1.available() > 0)
  {
    ProcessMidiByte(static_cast<uint8_t>(Serial1.read()));
  }
}

// Task Dedicada de Renderizacao de Audio (Core 1)

static void AudioSynthTask(void *pv_parameters)
{
  (void)pv_parameters;
  MidiEvent ev;

  for (;;)
  {
    if (xSemaphoreTake(tsf_mutex, portMAX_DELAY) == pdTRUE)
    {
      // 1. Processa todos os pacotes MIDI recebidos desde o ultimo bloco.
      while (xQueueReceive(midi_queue, &ev, 0) == pdTRUE)
      {
        ApplyMidiEvent(&ev);
      }

      // 2. Renderiza bloco curto de audio mono (256 frames) e aplica reverb leve.
      tsf_render_float(tsf_inst, mono_buf, kAudioBlockFrames, 0);
      ApplyRoomReverb(mono_buf, kAudioBlockFrames);

      for (int i = 0; i < kAudioBlockFrames; ++i)
      {
        float scaled = mono_buf[i] * 32767.0f;
        if (scaled > 32767.0f)
        {
          scaled = 32767.0f;
        }
        else if (scaled < -32768.0f)
        {
          scaled = -32768.0f;
        }
        const int16_t sample = static_cast<int16_t>(scaled);
        audio_buf[2 * i] = sample;
        audio_buf[2 * i + 1] = sample;
      }

      xSemaphoreGive(tsf_mutex);
    }

    // 3. Transmite o bloco renderizado ao DAC PCM5102A via DMA I2S.
    size_t bytes_written = 0;
    i2s_write(kI2sPortNum, audio_buf, sizeof(audio_buf), &bytes_written,
              portMAX_DELAY);
  }
}

// Setup e Loop Principal (Core 0 / Loop de Leitura UART)

void setup()
{
  // Inicializa porta Serial USB para monitoramento e debug
  Serial.begin(115200);
  delay(100);
  Serial.println("\n[SISTEMA] Inicializando ESP32-S3 MIDI Synth...");

  // Inicializa UART1 em 115200 bps (8N1) para pacotes de 24 bits da FPGA DE0-CV (pino GPIO 18).
  Serial1.setRxBufferSize(kUartRxBufSize);
  Serial1.begin(kUartBaudRate, SERIAL_8N1, kUartRxPin, kUartTxPin);

  // Carrega o SoundFont embutido (piano_sf2.h) direto da Flash (0 bytes de RAM para amostras)
  Serial.println("[INFO] Carregando SoundFont de alta fidelidade...");
  tsf_inst = tsf_load_memory(g_piano_sf2, g_piano_sf2_len);
  if (tsf_inst == nullptr)
  {
    Serial.println("[ERRO] Falha ao carregar SoundFont embutido!");
    while (true)
    {
      delay(1000);
    }
  }
  Serial.println("[SUCESSO] SoundFont carregado direto da Flash!");

  // Primitivas de sincronizacao entre leitura UART e sintese de audio.
  tsf_mutex = xSemaphoreCreateMutex();
  midi_queue = xQueueCreate(kMidiQueueLength, sizeof(MidiEvent));

  // Configura saida mono 48000 Hz e limite de polifonia (7 vozes mono).
  tsf_set_output(tsf_inst, TSF_MONO, kSampleRateHz, kGlobalGainDb);
  tsf_set_max_voices(tsf_inst, kMaxPolyphonyVoices);

  // Inicializa periferico I2S para o DAC PCM5102A.
  if (!InitI2sPcm5102a())
  {
    Serial.println("[ERRO] Falha ao inicializar periferico I2S!");
    while (true)
    {
      delay(1000);
    }
  }

  // Inicia task de sintese em alta prioridade no Core 1 do ESP32-S3.
  xTaskCreatePinnedToCore(AudioSynthTask, "AudioSynthTask", 8192, nullptr,
                          configMAX_PRIORITIES - 2, nullptr, 1);

  Serial.println(
      "[OK] ESP32-S3 MIDI Synth (UART 115200 8N1 | I2S 48kHz 16-bit Mono->L/R)");

  // Teste de boot: toca uma nota (Dó central - C4) e encerra para confirmar que o DAC e caixa estao ativos
  delay(100);
  EnqueueMidiEvent(0x90, 60, 48); // Note On: Do4 (nota 60), vel 48
  delay(350);
  EnqueueMidiEvent(0x80, 60, 0); // Note Off: Do4 (encerra nota de teste sem deixar vozes zumbis)
}

void loop()
{
  // Le continuamente os bytes da Serial1 com latencia minima.
  PollUartMidi();
  vTaskDelay(1);
}