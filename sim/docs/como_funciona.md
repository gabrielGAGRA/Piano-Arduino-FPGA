# Como Funciona o Sistema de Co-Simulação

O diretório `sim/` implementa um ambiente de co-simulação ciclo-exata ponta a ponta que une o hardware digital da **FPGA Cyclone V (DE0-CV)** ao firmware real do **ESP32-S3**, gerando áudio PCM em tempo real ou exportado em `.wav`.

## Arquitetura e Relação entre os Arquivos Principais

O sistema é dividido em três camadas principais que se comunicam em sequência:

1. **Modelo da FPGA (`sim/fpga_model.h`)**: Implementa em C++ a classe `Vpiano_top`, um modelo ciclo-exato do top-level `piano_top.v` e de seus submódulos Verilog. Ele recebe as entradas físicas da placa (teclas, sustenido, botões e reset), atualiza displays `HEX5..HEX0`, LEDs PWM e metrônomo, e gera o sinal serial `saida_serial` (UART 8N1 a 115200 bps). Sua equivalência ao RTL real é verificada ciclo a ciclo contra o ModelSim.
2. **Motor de Co-Simulação (`sim/cosim_engine.cpp`)**: É o núcleo que une a FPGA ao ESP32-S3. Ele instancia `fpga_model.h`, amostra o pino `saida_serial` bit a bit via `UartRxMonitor`, entrega os bytes recebidos para a `Serial1` simulada e executa o firmware real `esp32_midi_synth/esp32_midi_synth.ino` (que sintetiza o áudio via TinySoundFont usando `tsf.h` + `piano_sf2.h`). O mesmo `cosim_engine.cpp` é compilado em dois binários:
   - `sim/cosim_engine.exe`: executável CLI usado pela suíte automatizada de testes (gera `sim/cosim_output.wav` e o dump de *lockstep*).
   - `sim/cosim_engine.dll`: biblioteca dinâmica carregada pelo Python para rodar a simulação em tempo real.
3. **Camada HAL do ESP32 (`sim/esp32_sim_hal.h` + `sim/arduino_mock/`)**: Implementa no PC, de forma determinística, apenas as APIs do Arduino-ESP32, FreeRTOS (`SimQueue`, `SimMutex`, `xTaskCreatePinnedToCore`), `HardwareSerial` (`Serial1`) e I2S (`i2s_write` com *yield* cooperativo via `setjmp`/`longjmp`) usadas pelo firmware real `esp32_midi_synth.ino`.
4. **Bancada Virtual (`sim/virtual_bench.py`)**: Interface gráfica em Tkinter que carrega `sim/cosim_engine.dll` via `ctypes`. Ela envia os comandos de teclado/mouse para a FPGA simulada, lê de volta os estados (`HEX5..HEX0`, LEDs PWM, vozes TSF e último pacote MIDI) e reproduz os blocos de áudio PCM 48 kHz 16-bit em tempo real via WinMM.

```mermaid
flowchart TD
    UI["sim/virtual_bench.py\n(GUI Tkinter + Áudio WinMM)"] -->|"ctypes -> cosim_engine.dll\n(Teclas, Botões, Reset)"| ENG["sim/cosim_engine.cpp\n(cosim_engine.exe / .dll)"]
    ENG -->|"Instancia e avança clock"| FPGA["sim/fpga_model.h\n(Modelo Ciclo-Exato da FPGA)"]
    FPGA -->|"saida_serial (UART 8N1)"| UART["UartRxMonitor\n(Demodulador Bit-a-Bit)"]
    UART -->|"Bytes MIDI -> Serial1"| HAL["arduino_mock/ + esp32_sim_hal.h\n(HardwareSerial, FreeRTOS, I2S)"]
    HAL --> ESP["esp32_midi_synth.ino\n(Firmware Real ESP32-S3)"]
    ESP -->|"TinySoundFont\n(tsf.h + piano_sf2.h)"| PCM["Áudio PCM 48 kHz 16-bit\n(WinMM ao vivo ou .wav)"]
    FPGA -->|"HEX5..HEX0, LEDs PWM, Metrônomo"| UI
```

## Por que existe a pasta `sim/arduino_mock/`?

Embora o hardware simulado seja a **FPGA + ESP32-S3**, o firmware do ESP32 (`esp32_midi_synth/esp32_midi_synth.ino`) é escrito sobre o **framework Arduino-ESP32**. Por isso, o código-fonte do ESP32 inclui cabeçalhos próprios desse ecossistema:

- `<Arduino.h>` (classes como `HardwareSerial`, constantes como `SERIAL_8N1`)
- `<freertos/FreeRTOS.h>`, `<freertos/queue.h>`, `<freertos/semphr.h>`, `<freertos/task.h>`
- `<driver/i2s.h>` (driver I2S do ESP-IDF)

Para compilar o `.ino` real nativamente no PC (Windows/MSVC ou `g++`) sem alterar o firmware nem duplicar código, o build passa `-Isim/arduino_mock` ao compilador. Os arquivos dentro de `sim/arduino_mock/` são apenas *shims* mínimos que redirecionam esses `#include` para `sim/esp32_sim_hal.h`, onde vivem as implementações determinísticas em host de `HardwareSerial`, filas/mutexes FreeRTOS e I2S.

## Mapa de Arquivos em `sim/`

| Caminho | Papel |
|---|---|
| `sim/fpga_model.h` | Modelo C++ ciclo-exato do `piano_top.v` (FPGA DE0-CV). |
| `sim/cosim_engine.cpp` | Motor unificado de co-simulação (compilado para `cosim_engine.exe` e `cosim_engine.dll`). Inclui `fpga_model.h` e `esp32_midi_synth.ino`. |
| `sim/virtual_bench.py` | Bancada virtual interativa em Tkinter com áudio em tempo real (WinMM) ligada à `cosim_engine.dll`. |
| `sim/esp32_sim_hal.h` | Camada HAL determinística em host (FreeRTOS, `HardwareSerial`, driver I2S). |
| `sim/arduino_mock/` | Cabeçalhos *shim* (`Arduino.h`, `freertos/`, `driver/`) que redirecionam os includes do firmware Arduino-ESP32 para `esp32_sim_hal.h`. |
| `sim/tests/run_cosim_tests.py` | Orquestrador da suíte completa (build C++, lockstep ModelSim, 12 cenários co-simulados, testbench RTL e linter Verilog-2001). |
| `sim/cosim_output.wav` | Áudio gerado pela última execução da suíte automatizada. |
