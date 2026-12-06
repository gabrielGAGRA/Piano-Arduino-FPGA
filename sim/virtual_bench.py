#!/usr/bin/env python3
"""
Bancada Virtual Interativa: FPGA Cyclone V (DE0-CV) + ESP32-S3 MIDI Synth.

Interface grafica leve em Tkinter com audio PCM 48 kHz 16-bit estereo em
tempo real via WinMM (waveOutOpen/waveOutWrite) conectado diretamente ao motor
ciclo-exato C++ (sim/cosim_engine.dll):
  - Displays de 7 segmentos HEX5..HEX0 renderizados a partir dos pinos da FPGA
  - 7 LEDs vermelhos com brilho modulado pelo PWM real da FPGA + LEDs de status
  - 7 teclas do piano (Do..Si / atalhos A..J) + modo Travar Teclas (Acordes)
  - Chave Sustenido (W), Modo (M), Musica (N), Oitava +/- (E/Q), Intensidade (I),
    Combo de Volume (Modo + Intensidade) e Reset (R)
  - Monitor em tempo real do ESP32-S3 (Vozes TSF, VU Meter L/R, pacotes UART MIDI)
"""

import argparse
import ctypes
import importlib.util
from pathlib import Path
import sys
import time
from typing import List, Optional

if importlib.util.find_spec("verilog2001_lint") is None:
  sys.exit(
      "ERRO: pacote 'verilog-2001-lint' nao encontrado. "
      "Instale com: pip install -r requirements.txt"
  )

_TESTS_DIR = str(Path(__file__).resolve().parent / "tests")
if _TESTS_DIR not in sys.path:
  sys.path.insert(0, _TESTS_DIR)

from run_cosim_tests import build_cosim_binaries


_BASE_SONG_NAMES = sorted(
    [
        "Africa",
        "Another_Medium",
        "Axel_F",
        "Bad_Guy",
        "Bad_Romance",
        "Beat_It",
        "Careless_Whisper",
        "Clair_de_Lune",
        "Clocks",
        "Crab_Rave",
        "Dancing_Queen",
        "Dj_Got_Us_Falling_In_Love",
        "Do_Re_Mi_Fa",
        "Dynamite",
        "Flight_Of_Bumblebee",
        "Fukashigi_No_Carte",
        "Golden",
        "Golden_Wind",
        "Harry_Potter",
        "Head_Over_Heels",
        "Hey_Jude",
        "Homem_Aranha_1900",
        "Hysteria",
        "Imperial_March",
        "Interestelar",
        "Jump_Up_Super_Star",
        "Korobeiniki",
        "L_Theme",
        "Magnetic",
        "Mario",
        "Minecraft_Sweden",
        "Moonlight_Sonata_3mvt",
        "Morning_Flower",
        "My_Castle_Town",
        "Never_Gonna_Give_You_Up",
        "New_Donk_City",
        "Numb",
        "Pink_Panther",
        "Pirates",
        "Radio_Ga_Ga",
        "Sadness_And_Sorrow",
        "Shop_Undertale",
        "Sonic",
        "Sweet_Child_O_Mine",
        "Take_On_Me",
        "Thomas",
        "Thunderstruck",
        "Traitors_Requiem",
        "Undertale_Megalovania",
        "We_Are_Number_One",
        "When_Love_Takes_Over",
        "Wii_Sports",
        "YMCA",
        "Zelda_Lost_Woods",
    ],
    key=str.casefold,
)

SONG_NAMES = [f"{idx:02d}: {name}" for idx, name in enumerate(_BASE_SONG_NAMES)] + [
    f"{len(_BASE_SONG_NAMES):02d}: [RAM] Gravacao do Usuario"
]

RAM_SONG_INDEX = len(_BASE_SONG_NAMES)  # 53

MODE_NAMES = {
    0: "Modo 0: Livre",
    1: "Modo 1: Aprendizado (ROM)",
    2: "Modo 2: Gravacao (RAM)",
    3: "Modo 3: Demonstracao",
}

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

PERCENT_LEVEL_LABELS = {0: "100%", 1: "75%", 2: "50%", 3: "25%", 4: "0%"}

KEYBOARD_NOTE_MAP = {"a": 0, "s": 1, "d": 2, "f": 3, "g": 4, "h": 5, "j": 6}

KEYBOARD_PULSE_MAP = {
    "m": ("modo", 2),
    "n": ("musica", 2),
    "q": ("oit_down", 2),
    "e": ("oit_up", 2),
    "i": ("intensidade", 2),
    "v": ("combo_vol", 5),
    "r": ("reset", 2),
}

HEX_DISPLAY_LABELS = [
    "HEX5 (Modo/Vol)",
    "HEX4 (Oitava)",
    "HEX3 (Dezena)",
    "HEX2 (Unidade)",
    "HEX1 (Nota)",
    "HEX0 (Sust #)",
]

HEX_SEGMENT_COORDS = [
    (12, 8, 44, 14),   # a (topo)
    (42, 12, 48, 40),  # b (dir sup)
    (42, 44, 48, 72),  # c (dir inf)
    (12, 70, 44, 76),  # d (base)
    (8, 44, 14, 72),   # e (esq inf)
    (8, 12, 14, 40),   # f (esq sup)
    (12, 39, 44, 45),  # g (meio)
]

PIANO_KEY_DEFS = [
    (0, "DO (C)", "A"),
    (1, "RE (D)", "S"),
    (2, "MI (E)", "D"),
    (3, "FA (F)", "F"),
    (4, "SOL (G)", "G"),
    (5, "LA (A)", "H"),
    (6, "SI (B)", "J"),
]


class CoSimBenchStatus(ctypes.Structure):
  _fields_ = [
      ("hex5_modo", ctypes.c_uint8),
      ("hex4_oitava", ctypes.c_uint8),
      ("hex3_musica_dezena", ctypes.c_uint8),
      ("hex2_musica_unidade", ctypes.c_uint8),
      ("hex1_nota", ctypes.c_uint8),
      ("hex0_sustenido", ctypes.c_uint8),
      ("led_vermelho_pwm", ctypes.c_uint8 * 7),
      ("led_sustenido", ctypes.c_uint8),
      ("servo_controle", ctypes.c_uint8),
      ("modo_ativo", ctypes.c_uint8),
      ("oitava_atual", ctypes.c_uint8),
      ("sustenido_atual", ctypes.c_uint8),
      ("sel_musica", ctypes.c_uint8),
      ("volume_state", ctypes.c_uint8),
      ("mostra_vol", ctypes.c_uint8),
      ("endereco_partitura", ctypes.c_uint16),
      ("tsf_active_voices", ctypes.c_int32),
      ("tsf_sustained_voices", ctypes.c_int32),
      ("last_midi_status", ctypes.c_uint8),
      ("last_midi_data1", ctypes.c_uint8),
      ("last_midi_data2", ctypes.c_uint8),
      ("midi_note_on_count", ctypes.c_uint32),
      ("midi_note_off_count", ctypes.c_uint32),
      ("uart_bytes_count", ctypes.c_uint32),
      ("overlap_violations", ctypes.c_uint32),
      ("stuck_note_alert", ctypes.c_uint8),
      ("metro_posicao", ctypes.c_uint8),
      ("metro_beat_pulse", ctypes.c_uint8),
      ("led_brightness_state", ctypes.c_uint8),
  ]


# Estruturas WinMM WaveOut (48 kHz 16-bit Estereo)
class WAVEFORMATEX(ctypes.Structure):
  _fields_ = [
      ("wFormatTag", ctypes.c_uint16),
      ("nChannels", ctypes.c_uint16),
      ("nSamplesPerSec", ctypes.c_uint32),
      ("nAvgBytesPerSec", ctypes.c_uint32),
      ("nBlockAlign", ctypes.c_uint16),
      ("wBitsPerSample", ctypes.c_uint16),
      ("cbSize", ctypes.c_uint16),
  ]


class WAVEHDR(ctypes.Structure):
  _fields_ = [
      ("lpData", ctypes.c_char_p),
      ("dwBufferLength", ctypes.c_uint32),
      ("dwBytesRecorded", ctypes.c_uint32),
      ("dwUser", ctypes.c_size_t),
      ("dwFlags", ctypes.c_uint32),
      ("dwLoops", ctypes.c_uint32),
      ("lpNext", ctypes.c_void_p),
      ("reserved", ctypes.c_size_t),
  ]


WAVE_FORMAT_PCM = 1
WAVE_MAPPER = 0xFFFFFFFF
CALLBACK_EVENT = 0x00050000
WHDR_DONE = 0x00000001
WHDR_PREPARED = 0x00000002
WAIT_OBJECT_0 = 0x00000000


class WinMMAudioStream:
  """Streaming PCM 48 kHz 16-bit Mono de baixa latencia via winmm.dll."""

  def __init__(self, sample_rate: int = 48000, num_buffers: int = 8):
    self.available = False
    self.hwaveout = ctypes.c_void_p(0)
    self.event_handle = None
    self.num_buffers = num_buffers
    self.headers: List[WAVEHDR] = []
    self.buffers: List[ctypes.Array] = []
    self.buf_idx = 0
    self.slot_bytes = 4096

    if sys.platform != "win32":
      return

    try:
      self.winmm = ctypes.windll.winmm
      self.kernel32 = ctypes.windll.kernel32
      self.event_handle = self.kernel32.CreateEventW(None, False, False, None)

      wfx = WAVEFORMATEX()
      wfx.wFormatTag = WAVE_FORMAT_PCM
      wfx.nChannels = 1
      wfx.nSamplesPerSec = sample_rate
      wfx.wBitsPerSample = 16
      wfx.nBlockAlign = 2
      wfx.nAvgBytesPerSec = sample_rate * 2
      wfx.cbSize = 0

      res = self.winmm.waveOutOpen(
          ctypes.byref(self.hwaveout),
          WAVE_MAPPER,
          ctypes.byref(wfx),
          self.event_handle or 0,
          0,
          CALLBACK_EVENT if self.event_handle else 0,
      )
      if res == 0 and self.hwaveout.value:
        self.available = True
        for _ in range(self.num_buffers):
          buf = (ctypes.c_char * self.slot_bytes)()
          hdr = WAVEHDR()
          hdr.lpData = ctypes.cast(buf, ctypes.c_char_p)
          hdr.dwBufferLength = self.slot_bytes
          hdr.dwFlags = 0
          self.winmm.waveOutPrepareHeader(
              self.hwaveout, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR)
          )
          hdr.dwFlags |= WHDR_DONE
          self.buffers.append(buf)
          self.headers.append(hdr)
    except Exception:
      self.available = False

  def write_pcm_blocking(
      self, pcm_array: ctypes.Array, num_bytes: int, stop_flag=None
  ) -> bool:
    if not self.available or num_bytes <= 0 or num_bytes > self.slot_bytes:
      return False
    hdr = self.headers[self.buf_idx]
    while not (hdr.dwFlags & WHDR_DONE):
      if stop_flag is not None and stop_flag.is_set():
        return False
      if self.event_handle:
        self.kernel32.WaitForSingleObject(self.event_handle, 20)
      else:
        time.sleep(0.002)
    buf = self.buffers[self.buf_idx]
    ctypes.memmove(buf, pcm_array, num_bytes)
    hdr.dwBufferLength = num_bytes
    self.winmm.waveOutWrite(
        self.hwaveout, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR)
    )
    self.buf_idx = (self.buf_idx + 1) % self.num_buffers
    return True

  def write_pcm(self, pcm_array: ctypes.Array, num_bytes: int) -> bool:
    return self.write_pcm_blocking(pcm_array, num_bytes)

  def close(self) -> None:
    if not self.available:
      return
    try:
      self.winmm.waveOutReset(self.hwaveout)
      for hdr in self.headers:
        if hdr.dwFlags & WHDR_PREPARED:
          self.winmm.waveOutUnprepareHeader(
              self.hwaveout, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR)
          )
      self.winmm.waveOutClose(self.hwaveout)
      if self.event_handle:
        self.kernel32.CloseHandle(self.event_handle)
    except Exception:
      pass
    self.available = False


def midi_note_label(note: int) -> str:
  if note <= 0 or note > 127:
    return "---"
  name = NOTE_NAMES[note % 12]
  octave = (note // 12) - 1
  return f"{name}{octave} (#{note})"


def pwm_to_led_color(pwm_val: int) -> str:
  """Converte valor PWM (0..255) em cor RGB com curva perceptual gamma 2.2."""
  if pwm_val <= 0:
    return "#331111"
  perc = (pwm_val / 255.0) ** (1.0 / 2.2)
  r_ch = max(0x33, min(255, int(0x33 + perc * (255 - 0x33))))
  g_ch = int(0x11 + perc * (0x38 - 0x11))
  return f"#{r_ch:02x}{g_ch:02x}11"


class BoardInputState:
  """Estado thread-safe das teclas, sustenido e pulsos momentaneos da placa."""

  def __init__(self, lock):
    self._lock = lock
    self.held_keys_mouse = [False] * 7
    self.held_keys_kb = [False] * 7
    self.sust_held_mouse = False
    self.sust_held_kb = False
    self.pulse_counters = {
        "modo": 0,
        "musica": 0,
        "intensidade": 0,
        "oit_up": 0,
        "oit_down": 0,
        "reset": 0,
        "combo_vol": 0,
    }

  def set_mouse_key(self, idx: int, pressed: bool) -> None:
    with self._lock:
      self.held_keys_mouse[idx] = pressed

  def set_kb_key(self, idx: int, pressed: bool) -> None:
    with self._lock:
      self.held_keys_kb[idx] = pressed

  def set_mouse_sust(self, pressed: bool) -> None:
    with self._lock:
      self.sust_held_mouse = pressed

  def set_kb_sust(self, pressed: bool) -> None:
    with self._lock:
      self.sust_held_kb = pressed

  def trigger_pulse(self, name: str, duration_steps: int = 2) -> None:
    with self._lock:
      self.pulse_counters[name] = duration_steps

  def snapshot_ui_active(self):
    with self._lock:
      keys = [self.held_keys_mouse[i] or self.held_keys_kb[i] for i in range(7)]
      sust = self.sust_held_mouse or self.sust_held_kb
      return keys, sust

  def consume_fpga_inputs(self):
    """Retorna a tupla de 8 pinos de entrada para cosim_set_inputs()."""
    with self._lock:
      keys_mask = 0
      for i in range(7):
        if self.held_keys_mouse[i] or self.held_keys_kb[i]:
          keys_mask |= 1 << i
      sust_active = 1 if (self.sust_held_mouse or self.sust_held_kb) else 0

      btn = {k: 1 for k in ("modo", "musica", "intensidade", "oit_up", "oit_down", "reset")}
      if self.pulse_counters["combo_vol"] > 0:
        c = self.pulse_counters["combo_vol"]
        if c >= 2:
          btn["modo"] = 0
        if c in (4, 3):
          btn["intensidade"] = 0
        self.pulse_counters["combo_vol"] -= 1
      else:
        for name in btn:
          if self.pulse_counters[name] > 0:
            btn[name] = 0
            self.pulse_counters[name] -= 1

      return (
          keys_mask,
          sust_active,
          btn["modo"],
          btn["musica"],
          btn["intensidade"],
          btn["oit_up"],
          btn["oit_down"],
          btn["reset"],
      )


def load_cosim_dll(repo_root: Path) -> ctypes.CDLL:
  if not build_cosim_binaries(repo_root):
    raise RuntimeError("Falha ao compilar sim/cosim_engine.dll")
  dll_path = repo_root / "sim" / "cosim_engine.dll"
  dll = ctypes.CDLL(str(dll_path))

  dll.cosim_init.argtypes = [ctypes.c_int, ctypes.c_char_p]
  dll.cosim_init.restype = ctypes.c_int

  dll.cosim_set_inputs.argtypes = [
      ctypes.c_uint8,
      ctypes.c_uint8,
      ctypes.c_uint8,
      ctypes.c_uint8,
      ctypes.c_uint8,
      ctypes.c_uint8,
      ctypes.c_uint8,
      ctypes.c_uint8,
  ]
  dll.cosim_set_inputs.restype = None

  dll.cosim_step_audio_blocks.argtypes = [
      ctypes.c_int,
      ctypes.POINTER(ctypes.c_int16),
      ctypes.POINTER(CoSimBenchStatus),
  ]
  dll.cosim_step_audio_blocks.restype = ctypes.c_int
  return dll


def run_self_test(repo_root: Path) -> int:
  print("[SELF-TEST] Validando Bancada Virtual (DLL + Audio WinMM + Displays HEX)...")
  dll = load_cosim_dll(repo_root)
  rom_path = str(repo_root / "music" / "partituras.hex").encode("utf-8")
  dll.cosim_init(0, rom_path)

  audio = WinMMAudioStream()
  blocks_per_step = 3
  max_blocks_step = 4
  pcm_buf = (ctypes.c_int16 * (256 * max_blocks_step))()
  status = CoSimBenchStatus()

  # Passo 1: Estado inicial no Modo 0 (Livre), Oitava 4
  dll.cosim_set_inputs(0, 0, 1, 1, 1, 1, 1, 1)
  dll.cosim_step_audio_blocks(blocks_per_step, pcm_buf, ctypes.byref(status))
  assert status.modo_ativo == 0, f"Modo inicial inesperado: {status.modo_ativo}"
  assert status.oitava_atual == 4, f"Oitava inicial inesperada: {status.oitava_atual}"
  assert status.hex5_modo == 0x40, f"HEX5 esperado 0x40 ('0'), obtido {status.hex5_modo:#x}"
  assert status.hex4_oitava == 0x19, f"HEX4 esperado 0x19 ('4'), obtido {status.hex4_oitava:#x}"

  # Passo 2: Toca tecla Do4 (gpio_keys = 0x01)
  dll.cosim_set_inputs(0x01, 0, 1, 1, 1, 1, 1, 1)
  dll.cosim_step_audio_blocks(blocks_per_step, pcm_buf, ctypes.byref(status))
  audio.write_pcm(pcm_buf, blocks_per_step * 256 * 2)
  assert status.tsf_sustained_voices > 0, "Voz de Do4 nao ativou na bancada virtual"
  assert max(abs(s) for s in pcm_buf[:blocks_per_step * 256]) > 100, "Pico de audio zerado ao tocar Do4"
  assert status.hex1_nota == 0x46, f"HEX1 esperado 0x46 ('C'), obtido {status.hex1_nota:#x}"

  # Passo 3: Solta tecla Do4 e verifica desligamento e ausencia de nota presa
  dll.cosim_set_inputs(0x00, 0, 1, 1, 1, 1, 1, 1)
  dll.cosim_step_audio_blocks(blocks_per_step, pcm_buf, ctypes.byref(status))
  assert status.tsf_sustained_voices == 0, "Voz continuou sustentada apos soltar tecla"
  assert status.stuck_note_alert == 0, "Alerta de nota presa disparou indevidamente"
  assert status.overlap_violations == 0, "Violacao de sobreposicao MIDI detectada"

  # Passo 4: Testa Combo de Volume para todos os 5 niveis (100 -> 75 -> 50 -> 25 -> 0 -> 100%)
  def pulse_vol_combo():
    dll.cosim_set_inputs(0x00, 0, 0, 1, 1, 1, 1, 1)
    dll.cosim_step_audio_blocks(2, pcm_buf, ctypes.byref(status))
    dll.cosim_set_inputs(0x00, 0, 0, 1, 0, 1, 1, 1)
    dll.cosim_step_audio_blocks(2, pcm_buf, ctypes.byref(status))
    dll.cosim_set_inputs(0x00, 0, 0, 1, 1, 1, 1, 1)
    dll.cosim_step_audio_blocks(2, pcm_buf, ctypes.byref(status))
    dll.cosim_set_inputs(0x00, 0, 1, 1, 1, 1, 1, 1)
    dll.cosim_step_audio_blocks(2, pcm_buf, ctypes.byref(status))

  def pulse_btn(modo_n=1, mus_n=1):
    dll.cosim_set_inputs(0x00, 0, modo_n, mus_n, 1, 1, 1, 1)
    dll.cosim_step_audio_blocks(2, pcm_buf, ctypes.byref(status))
    dll.cosim_set_inputs(0x00, 0, 1, 1, 1, 1, 1, 1)
    dll.cosim_step_audio_blocks(2, pcm_buf, ctypes.byref(status))

  expected_vol_hex = [
      (1, 0x7F, 0x78, 0x12, 0x0C, " 75P"),
      (2, 0x7F, 0x12, 0x40, 0x0C, " 50P"),
      (3, 0x7F, 0x24, 0x12, 0x0C, " 25P"),
      (4, 0x7F, 0x7F, 0x40, 0x0C, "  0P"),
      (0, 0x79, 0x40, 0x40, 0x0C, "100P"),
  ]
  for exp_v, h5, h4, h3, h2, label in expected_vol_hex:
    pulse_vol_combo()
    assert status.modo_ativo == 0, "Combo de volume alterou o modo indevidamente"
    assert status.volume_state == exp_v and status.mostra_vol == 1, (
        f"Combo nao ativou volume state {exp_v} ({label})"
    )
    assert (
        status.hex5_modo == h5
        and status.hex4_oitava == h4
        and status.hex3_musica_dezena == h3
        and status.hex2_musica_unidade == h2
    ), f"HEX nao exibiu '{label}'"
    if exp_v == 4:
      # Em 0% (mudo), pressionar tecla nao deve sustentar voz no TSF
      dll.cosim_set_inputs(0x01, 0, 1, 1, 1, 1, 1, 1)
      dll.cosim_step_audio_blocks(blocks_per_step, pcm_buf, ctypes.byref(status))
      assert status.tsf_sustained_voices == 0, "Tecla gerou voz sustentada em volume 0%!"
      dll.cosim_set_inputs(0x00, 0, 1, 1, 1, 1, 1, 1)
      dll.cosim_step_audio_blocks(blocks_per_step, pcm_buf, ctypes.byref(status))

  # Avanca ~1s (~195 blocos de 5.33ms @ 48 kHz) e verifica que mostra_vol expira e HEX volta ao normal
  for _ in range(65):
    dll.cosim_step_audio_blocks(blocks_per_step, pcm_buf, ctypes.byref(status))
  assert status.mostra_vol == 0 and status.hex4_oitava == 0x19, "HEX4 nao voltou para oitava 4 apos 1s"

  # Passo 5: Gravacao no Modo 2 + Persistencia da RAM ao passar pelo Modo 2 sem teclas + Playback Modo 3
  pulse_btn(modo_n=0)  # 0 -> 1
  pulse_btn(modo_n=0)  # 1 -> 2
  assert status.modo_ativo == 2, f"Esperado Modo 2, obtido {status.modo_ativo}"

  # Grava Do4 e Mi4
  dll.cosim_set_inputs(0x01, 0, 1, 1, 1, 1, 1, 1)
  dll.cosim_step_audio_blocks(4, pcm_buf, ctypes.byref(status))
  dll.cosim_set_inputs(0x00, 0, 1, 1, 1, 1, 1, 1)
  dll.cosim_step_audio_blocks(3, pcm_buf, ctypes.byref(status))
  dll.cosim_set_inputs(0x04, 0, 1, 1, 1, 1, 1, 1)
  dll.cosim_step_audio_blocks(4, pcm_buf, ctypes.byref(status))
  dll.cosim_set_inputs(0x00, 0, 1, 1, 1, 1, 1, 1)
  dll.cosim_step_audio_blocks(3, pcm_buf, ctypes.byref(status))
  assert status.endereco_partitura == 2, f"Esperado endereco 2 apos 2 notas, obtido {status.endereco_partitura}"

  # Cicla 2 -> 3 -> 0 -> 1 -> 2 (sem pressionar teclas) -> 3 para validar persistencia da RAM
  pulse_btn(modo_n=0)  # 2 -> 3
  pulse_btn(modo_n=0)  # 3 -> 0
  pulse_btn(modo_n=0)  # 0 -> 1
  pulse_btn(modo_n=0)  # 1 -> 2 (sem tocar teclas)
  assert status.modo_ativo == 2
  pulse_btn(modo_n=0)  # 2 -> 3
  assert status.modo_ativo == 3

  for _ in range(len(SONG_NAMES)):
    if status.sel_musica == RAM_SONG_INDEX:
      break
    pulse_btn(mus_n=0)
  assert status.sel_musica == RAM_SONG_INDEX, f"Nao selecionou slot {RAM_SONG_INDEX} (RAM) no Modo 3"

  note_on_before = status.midi_note_on_count
  saw_c4 = False
  saw_e4 = False
  dll.cosim_set_inputs(0x01, 0, 1, 1, 1, 1, 1, 1)
  dll.cosim_step_audio_blocks(3, pcm_buf, ctypes.byref(status))
  dll.cosim_set_inputs(0x00, 0, 1, 1, 1, 1, 1, 1)
  for _ in range(20):
    dll.cosim_step_audio_blocks(2, pcm_buf, ctypes.byref(status))
    if status.last_midi_data1 == 60:
      saw_c4 = True
    if status.last_midi_data1 == 64:
      saw_e4 = True
  assert status.midi_note_on_count >= note_on_before + 2 and saw_c4 and saw_e4, (
      "Playback da RAM no Modo 3 falhou apos passar pelo Modo 2 sem pressionar teclas"
  )
  assert status.tsf_sustained_voices == 0 and status.overlap_violations == 0, (
      "Voz presa ou overlap detectado no playback da RAM"
  )

  audio.close()
  print("[SELF-TEST] Validando loop interativo Tkinter (launch_gui auto_test)...")
  launch_gui(repo_root, full_50mhz=False, auto_test_gui=True)
  print("[SELF-TEST] OK: Bancada Virtual validada com sucesso!")
  return 0


def _build_hex_panel(root, tk):
  """Constroi o painel superior com HEX5..HEX0, status de modo/musica e LED do metronomo."""
  top_frame = tk.Frame(root, bg="#21252b", bd=2, relief=tk.RIDGE, padx=12, pady=10)
  top_frame.pack(fill=tk.X, padx=12, pady=(12, 6))

  tk.Label(
      top_frame,
      text="PAINEL FPGA DE0-CV ( SINAIS REAIS DE fpga_model.h )",
      fg="#61afef",
      bg="#21252b",
      font=("Consolas", 11, "bold"),
  ).pack(anchor="w", pady=(0, 6))

  hex_row = tk.Frame(top_frame, bg="#21252b")
  hex_row.pack(fill=tk.X)

  hex_canvases = []
  hex_seg_items = []
  for label_txt in HEX_DISPLAY_LABELS:
    col = tk.Frame(hex_row, bg="#21252b", padx=6)
    col.pack(side=tk.LEFT)
    tk.Label(
        col, text=label_txt, fg="#abb2bf", bg="#21252b", font=("Consolas", 8)
    ).pack()
    cv = tk.Canvas(
        col, width=56, height=84, bg="#111317", highlightthickness=1, highlightbackground="#3e4451"
    )
    cv.pack(pady=3)
    items = [cv.create_rectangle(x1, y1, x2, y2, fill="#282c34", outline="") for x1, y1, x2, y2 in HEX_SEGMENT_COORDS]
    hex_canvases.append(cv)
    hex_seg_items.append(items)

  status_col = tk.Frame(hex_row, bg="#21252b", padx=16)
  status_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

  mode_info_var = tk.StringVar(value="Modo 0: Livre")
  song_info_var = tk.StringVar(value=SONG_NAMES[0])
  detail_info_var = tk.StringVar(value="Oitava: 4 | Sust: OFF | Vol: 100% | LED: 100%")

  for var, fg, font, pady in [
      (mode_info_var, "#98c379", ("Consolas", 11, "bold"), 0),
      (song_info_var, "#e5c07b", ("Consolas", 10, "bold"), 2),
      (detail_info_var, "#abb2bf", ("Consolas", 9), 0),
  ]:
    tk.Label(
        status_col, textvariable=var, fg=fg, bg="#21252b", font=font, anchor="w"
    ).pack(fill=tk.X, pady=pady)

  aux_led_frame = tk.Frame(status_col, bg="#21252b", pady=6)
  aux_led_frame.pack(anchor="w")
  fr = tk.Frame(aux_led_frame, bg="#21252b", padx=6)
  fr.pack(side=tk.LEFT)
  cv_metro = tk.Canvas(fr, width=18, height=18, bg="#21252b", highlightthickness=0)
  cv_metro.pack(side=tk.LEFT)
  oval_metro = cv_metro.create_oval(2, 2, 16, 16, fill="#2c313a", outline="#4b5263")
  tk.Label(
      fr, text="Metronomo (Modo 1)", fg="#abb2bf", bg="#21252b", font=("Consolas", 8)
  ).pack(side=tk.LEFT, padx=3)

  return {
      "hex_canvases": hex_canvases,
      "hex_seg_items": hex_seg_items,
      "mode_info_var": mode_info_var,
      "song_info_var": song_info_var,
      "detail_info_var": detail_info_var,
      "cv_metro": cv_metro,
      "oval_metro": oval_metro,
  }


def _build_control_panel(root, tk, inputs: BoardInputState):
  """Constroi o painel de botoes de controle da DE0-CV."""
  ctrl_frame = tk.Frame(root, bg="#21252b", bd=2, relief=tk.RIDGE, padx=12, pady=8)
  ctrl_frame.pack(fill=tk.X, padx=12, pady=6)

  btn_style = {
      "bg": "#323842",
      "fg": "#ffffff",
      "activebackground": "#4b5263",
      "activeforeground": "#ffffff",
      "font": ("Consolas", 9, "bold"),
      "padx": 10,
      "pady": 4,
      "bd": 1,
  }
  standard_buttons = [
      ("Modo [M]", "modo", 2),
      ("Musica + [N]", "musica", 2),
      ("Oitava - [Q]", "oit_down", 2),
      ("Oitava + [E]", "oit_up", 2),
      ("Brilho LED [I]", "intensidade", 2),
  ]
  for label, name, dur in standard_buttons:
    tk.Button(
        ctrl_frame,
        text=label,
        command=lambda n=name, d=dur: inputs.trigger_pulse(n, d),
        **btn_style,
    ).pack(side=tk.LEFT, padx=4)

  tk.Button(
      ctrl_frame,
      text="Volume [V]",
      bg="#3b4c66",
      fg="#61afef",
      activebackground="#4d6488",
      font=("Consolas", 9, "bold"),
      padx=10,
      pady=4,
      command=lambda: inputs.trigger_pulse("combo_vol", 5),
  ).pack(side=tk.LEFT, padx=6)

  tk.Button(
      ctrl_frame,
      text="Reset [R]",
      bg="#5c2b29",
      fg="#ff7b72",
      font=("Consolas", 9, "bold"),
      padx=8,
      pady=4,
      command=lambda: inputs.trigger_pulse("reset", 2),
  ).pack(side=tk.RIGHT, padx=4)


def _build_piano_panel(root, tk, inputs: BoardInputState):
  """Constroi as 7 teclas musicais, LEDs PWM e tecla Sustenido (#)."""
  piano_frame = tk.Frame(root, bg="#181a1f", padx=12, pady=6)
  piano_frame.pack(fill=tk.X)

  led_canvases = []
  led_ovals = []
  key_buttons = []

  for idx, note_title, shortcut in PIANO_KEY_DEFS:
    col = tk.Frame(piano_frame, bg="#181a1f", padx=6)
    col.pack(side=tk.LEFT, expand=True)

    tk.Label(
        col, text=f"LEDR{idx}", fg="#abb2bf", bg="#181a1f", font=("Consolas", 8)
    ).pack()
    lcv = tk.Canvas(col, width=28, height=28, bg="#181a1f", highlightthickness=0)
    lcv.pack(pady=(2, 6))
    loval = lcv.create_oval(3, 3, 25, 25, fill="#331111", outline="#5c2222", width=2)
    led_canvases.append(lcv)
    led_ovals.append(loval)

    btn = tk.Canvas(
        col,
        width=92,
        height=155,
        bg="#f0f2f5",
        highlightthickness=2,
        highlightbackground="#3e4451",
        cursor="hand2",
    )
    btn.pack()
    btn.create_text(46, 35, text=note_title, fill="#181a1f", font=("Consolas", 12, "bold"))
    btn.create_text(46, 125, text=f"[{shortcut}]", fill="#5c6370", font=("Consolas", 11, "bold"))
    btn.bind("<ButtonPress-1>", lambda _ev, k=idx: inputs.set_mouse_key(k, True))
    btn.bind("<ButtonRelease-1>", lambda _ev, k=idx: inputs.set_mouse_key(k, False))
    key_buttons.append(btn)

  sust_col = tk.Frame(piano_frame, bg="#181a1f", padx=6)
  sust_col.pack(side=tk.LEFT, expand=True)
  tk.Label(
      sust_col, text="LED Sust (#)", fg="#e5c07b", bg="#181a1f", font=("Consolas", 8)
  ).pack()
  cv_led_sust = tk.Canvas(sust_col, width=28, height=28, bg="#181a1f", highlightthickness=0)
  cv_led_sust.pack(pady=(2, 6))
  oval_led_sust = cv_led_sust.create_oval(
      3, 3, 25, 25, fill="#2c313a", outline="#5c4d22", width=2
  )
  btn_sust = tk.Canvas(
      sust_col,
      width=82,
      height=155,
      bg="#282c34",
      highlightthickness=2,
      highlightbackground="#e5c07b",
      cursor="hand2",
  )
  btn_sust.pack()
  btn_sust.create_text(41, 35, text="SUST (#)", fill="#e5c07b", font=("Consolas", 11, "bold"))
  btn_sust.create_text(41, 125, text="[W]", fill="#abb2bf", font=("Consolas", 11, "bold"))
  btn_sust.bind("<ButtonPress-1>", lambda _ev: inputs.set_mouse_sust(True))
  btn_sust.bind("<ButtonRelease-1>", lambda _ev: inputs.set_mouse_sust(False))

  return {
      "led_canvases": led_canvases,
      "led_ovals": led_ovals,
      "key_buttons": key_buttons,
      "cv_led_sust": cv_led_sust,
      "oval_led_sust": oval_led_sust,
      "btn_sust": btn_sust,
  }


def _build_esp_panel(root, tk):
  """Constroi o painel inferior com telemetria do ESP32-S3."""
  esp_frame = tk.Frame(root, bg="#21252b", bd=2, relief=tk.RIDGE, padx=12, pady=8)
  esp_frame.pack(fill=tk.X, padx=12, pady=(6, 12))

  esp_top = tk.Frame(esp_frame, bg="#21252b")
  esp_top.pack(fill=tk.X)
  tk.Label(
      esp_top,
      text="MONITOR ESP32-S3 (UART1 115200 8N1 -> TinySoundFont -> I2S 48 kHz Mono)",
      fg="#c678dd",
      bg="#21252b",
      font=("Consolas", 10, "bold"),
  ).pack(side=tk.LEFT)

  esp_info_var = tk.StringVar(
      value="Vozes TSF: 0/7 (Sustentadas: 0) | Ultimo MIDI: ---"
  )
  tk.Label(
      esp_frame,
      textvariable=esp_info_var,
      fg="#dcdfe4",
      bg="#21252b",
      font=("Consolas", 10),
      anchor="w",
  ).pack(fill=tk.X, pady=4)
  return esp_info_var


def _bind_keyboard_shortcuts(root, inputs: BoardInputState):
  """Configura atalhos de teclado com filtro anti-autorepeat do SO."""
  pressed_kb_raw = set()
  is_fullscreen = [False]

  def toggle_fullscreen(_ev=None):
    is_fullscreen[0] = not is_fullscreen[0]
    root.attributes("-fullscreen", is_fullscreen[0])

  def exit_fullscreen(_ev=None):
    if is_fullscreen[0]:
      is_fullscreen[0] = False
      root.attributes("-fullscreen", False)

  def on_key_down(event):
    ch = event.keysym.lower()
    if ch in pressed_kb_raw:
      return
    pressed_kb_raw.add(ch)
    if ch in KEYBOARD_NOTE_MAP:
      inputs.set_kb_key(KEYBOARD_NOTE_MAP[ch], True)
    elif ch == "w":
      inputs.set_kb_sust(True)
    elif ch in KEYBOARD_PULSE_MAP:
      name, dur = KEYBOARD_PULSE_MAP[ch]
      inputs.trigger_pulse(name, dur)

  def on_key_up(event):
    ch = event.keysym.lower()
    pressed_kb_raw.discard(ch)
    if ch in KEYBOARD_NOTE_MAP:
      inputs.set_kb_key(KEYBOARD_NOTE_MAP[ch], False)
    elif ch == "w":
      inputs.set_kb_sust(False)

  root.bind("<F11>", toggle_fullscreen)
  root.bind("<Escape>", exit_fullscreen)
  root.bind("<KeyPress>", on_key_down)
  root.bind("<KeyRelease>", on_key_up)


def _render_ui_snapshot(widgets, st: CoSimBenchStatus, active_keys, sust_active: bool, flash_on: bool):
  """Atualiza displays HEX, LEDs PWM, teclas e telemetria do ESP32-S3."""
  for i in range(7):
    widgets["key_buttons"][i].configure(bg="#61afef" if active_keys[i] else "#f0f2f5")
  widgets["btn_sust"].configure(bg="#e5c07b" if sust_active else "#282c34")

  hex_masks = (
      st.hex5_modo,
      st.hex4_oitava,
      st.hex3_musica_dezena,
      st.hex2_musica_unidade,
      st.hex1_nota,
      st.hex0_sustenido,
  )
  for idx, mask7 in enumerate(hex_masks):
    items = widgets["hex_seg_items"][idx]
    cv = widgets["hex_canvases"][idx]
    for bit in range(7):
      on = ((mask7 >> bit) & 1) == 0  # DE0-CV: ativo em nivel baixo
      cv.itemconfig(items[bit], fill="#ff3b30" if on else "#23272e")

  for i in range(7):
    color = pwm_to_led_color(int(st.led_vermelho_pwm[i]))
    widgets["led_canvases"][i].itemconfig(widgets["led_ovals"][i], fill=color)

  widgets["cv_led_sust"].itemconfig(
      widgets["oval_led_sust"], fill="#e5c07b" if st.led_sustenido else "#2c313a"
  )
  m_idx = int(st.modo_ativo)
  metro_color = ("#61afef" if flash_on else "#2c313a") if m_idx == 1 else "#1b1e23"
  widgets["cv_metro"].itemconfig(widgets["oval_metro"], fill=metro_color)

  s_idx = int(st.sel_musica)
  widgets["mode_info_var"].set(MODE_NAMES.get(m_idx, f"Modo {m_idx}"))
  widgets["song_info_var"].set(
      SONG_NAMES[s_idx] if 0 <= s_idx < len(SONG_NAMES) else f"Musica {s_idx}"
  )
  widgets["detail_info_var"].set(
      f"Oitava: {st.oitava_atual} | "
      f"Sust: {'ON' if st.sustenido_atual else 'OFF'} | "
      f"Vol: {PERCENT_LEVEL_LABELS.get(int(st.volume_state), '100%')} | "
      f"LED: {PERCENT_LEVEL_LABELS.get(int(st.led_brightness_state), '100%')}"
  )

  st_byte = int(st.last_midi_status)
  d1 = int(st.last_midi_data1)
  d2 = int(st.last_midi_data2)
  midi_cmd_str = "NoteOn" if (st_byte & 0xF0) == 0x90 and d2 > 0 else "NoteOff"
  widgets["esp_info_var"].set(
      f"Vozes TSF: {st.tsf_active_voices}/7 "
      f"(Sustentadas: {st.tsf_sustained_voices}) | "
      f"Ultimo MIDI: {midi_cmd_str} {midi_note_label(d1)} vel={d2} "
      f"[{st_byte:02X} {d1:02X} {d2:02X}]"
  )


def launch_gui(
    repo_root: Path, full_50mhz: bool = False, auto_test_gui: bool = False
) -> int:
  import threading
  import tkinter as tk

  dll = load_cosim_dll(repo_root)
  rom_path = str(repo_root / "music" / "partituras.hex").encode("utf-8")
  dll.cosim_init(1 if full_50mhz else 0, rom_path)

  audio = WinMMAudioStream()

  root = tk.Tk()
  root.title("Bancada Virtual DE0-CV (Cyclone V) + ESP32-S3 MIDI Synth")
  root.configure(bg="#181a1f")
  root.resizable(True, True)

  state_lock = threading.Lock()
  inputs = BoardInputState(state_lock)

  widgets = _build_hex_panel(root, tk)
  _build_control_panel(root, tk, inputs)
  widgets.update(_build_piano_panel(root, tk, inputs))
  widgets["esp_info_var"] = _build_esp_panel(root, tk)
  _bind_keyboard_shortcuts(root, inputs)

  stop_event = threading.Event()
  blocks_per_audio_chunk = 3
  pcm_buf = (ctypes.c_int16 * (256 * blocks_per_audio_chunk))()
  bench_status = CoSimBenchStatus()
  shared_status = CoSimBenchStatus()
  metro_flash_until = [0.0]

  def audio_worker_loop():
    while not stop_event.is_set():
      dll.cosim_set_inputs(*inputs.consume_fpga_inputs())
      dll.cosim_step_audio_blocks(
          blocks_per_audio_chunk, pcm_buf, ctypes.byref(bench_status)
      )

      with state_lock:
        ctypes.memmove(
            ctypes.byref(shared_status),
            ctypes.byref(bench_status),
            ctypes.sizeof(CoSimBenchStatus),
        )
        if bench_status.metro_beat_pulse:
          metro_flash_until[0] = time.perf_counter() + 0.10

      if audio.available:
        audio.write_pcm_blocking(
            pcm_buf, blocks_per_audio_chunk * 256 * 2, stop_event
        )
      else:
        time.sleep(0.015)

  audio_thread = threading.Thread(target=audio_worker_loop, daemon=True)
  audio_thread.start()

  def ui_refresh_tick():
    if stop_event.is_set():
      return
    st = CoSimBenchStatus()
    with state_lock:
      ctypes.memmove(
          ctypes.byref(st),
          ctypes.byref(shared_status),
          ctypes.sizeof(CoSimBenchStatus),
      )
      flash_on = time.perf_counter() < metro_flash_until[0]
    active_keys, sust_active = inputs.snapshot_ui_active()
    _render_ui_snapshot(widgets, st, active_keys, sust_active, flash_on)
    root.after(16, ui_refresh_tick)

  def on_close():
    stop_event.set()
    if audio_thread.is_alive():
      audio_thread.join(timeout=0.5)
    audio.close()
    root.destroy()

  if auto_test_gui:
    def finish_auto_test():
      with state_lock:
        st_snap = CoSimBenchStatus()
        ctypes.memmove(
            ctypes.byref(st_snap),
            ctypes.byref(shared_status),
            ctypes.sizeof(CoSimBenchStatus),
        )
      assert st_snap.midi_note_on_count >= 1, "GUI nao disparou Note On!"
      assert st_snap.midi_note_off_count >= 1, "GUI nao disparou Note Off!"
      assert st_snap.oitava_atual == 5, f"Oitava esperada 5, obtida {st_snap.oitava_atual}!"
      assert st_snap.stuck_note_alert == 0, "Alerta de nota presa no GUI!"
      assert st_snap.overlap_violations == 0, "Overlap MIDI no GUI!"
      on_close()

    root.after(60, lambda: inputs.set_mouse_key(0, True))
    root.after(220, lambda: inputs.set_mouse_key(0, False))
    root.after(300, lambda: inputs.trigger_pulse("oit_up", 2))
    root.after(480, finish_auto_test)

  root.protocol("WM_DELETE_WINDOW", on_close)
  root.after(16, ui_refresh_tick)
  root.mainloop()
  return 0


def main() -> int:
  parser = argparse.ArgumentParser(
      description="Bancada Virtual Interativa FPGA DE0-CV + ESP32-S3 MIDI Synth."
  )
  parser.add_argument(
      "--self-test",
      action="store_true",
      help="Executa autoteste headless da DLL, audio e displays sem abrir janela.",
  )
  parser.add_argument(
      "--full-50mhz",
      action="store_true",
      help="Executa na escala 1:1 de 50 MHz.",
  )
  args = parser.parse_args()
  repo_root = Path(__file__).resolve().parent.parent

  if args.self_test:
    return run_self_test(repo_root)
  return launch_gui(repo_root, full_50mhz=args.full_50mhz)


if __name__ == "__main__":
  sys.exit(main())