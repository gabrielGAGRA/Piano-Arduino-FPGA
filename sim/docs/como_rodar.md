# Como Rodar a Simulação

Todos os comandos abaixo devem ser executados a partir da **raiz do repositório**.

## Pré-requisitos

- **Python 3** com as dependências do projeto instaladas:
  ```powershell
  pip install -r requirements.txt
  ```
- **Compilador C++17** (para compilar `sim/cosim_engine.exe` e `sim/cosim_engine.dll` automaticamente na primeira execução ou quando houver alterações):
  - Visual Studio 2022/2019 (Build Tools ou Community, com `vcvars64.bat`), ou `g++` no `PATH`.
- **Opcional (para a suíte completa de testes):**
  - ModelSim (`vlog`/`vsim`) para verificação *lockstep* RTL vs C++ e execução de `piano_top_tb.v`.

## 1. Bancada Virtual Interativa (GUI + Áudio em Tempo Real)

Inicia a interface gráfica com os displays `HEX5..HEX0`, LEDs PWM, teclas do piano e monitor MIDI/TSF do ESP32-S3:

```powershell
python sim/virtual_bench.py
```

Opções úteis:
- `python sim/virtual_bench.py --full-50mhz` — roda na escala temporal 1:1 de 50 MHz (mais pesado, idêntico ao clock físico da DE0-CV).
- `python sim/virtual_bench.py --self-test` — executa autoteste *headless* da DLL, áudio e displays sem abrir janela.

### Atalhos de Teclado na Bancada

| Tecla | Função |
|---|---|
| `A`, `S`, `D`, `F`, `G`, `H`, `J` | Teclas musicais (`Dó` a `Si`) |
| `W` | Sustenido (`#`) momentâneo |
| `Q` / `E` | Oitava abaixo / Oitava acima |
| `M` | Alterna Modo (`0: Livre`, `1: Aprendizado`, `2: Gravação`, `3: Demo`) |
| `N` | Próxima música da ROM |
| `I` | Alterna brilho PWM dos LEDs |
| `V` | Volume (combo `Modo + Intensidade`) |
| `R` | Reset da FPGA |
| `F11` / `Esc` | Tela cheia / sair de tela cheia |

## 2. Suíte Automatizada de Co-Simulação e Testes

Executa compilação do motor C++, *lockstep* ModelSim, 12 cenários ponta a ponta, testbench `piano_top_tb.v` e linter Verilog-2001:

```powershell
python sim/tests/run_cosim_tests.py
```

Opções úteis:
- `--rebuild` — força recompilação de `cosim_engine.exe` e `cosim_engine.dll`.
- `--full-50mhz` — executa os 12 cenários na escala exata de 50 MHz.

## 3. Executando o Motor C++ Diretamente

Após compilado, `sim/cosim_engine.exe` pode ser chamado diretamente:

```powershell
# Roda os 12 cenários automatizados e gera sim/cosim_output.wav
.\sim\cosim_engine.exe --suite --wav sim/cosim_output.wav --rom music/partituras.hex

# Mesmo teste em escala 1:1 de 50 MHz físicos
.\sim\cosim_engine.exe --suite --full-50mhz
```

Modos adicionais do executável:
- `--interactive` — modo pipe via `stdin`/`stdout` (comandos `SET` e `STEP`).
- `--lockstep-dump <arquivo>` — gera o trace ciclo a ciclo usado na comparação com o ModelSim.
