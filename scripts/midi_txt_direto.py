"""
Base de conversão direta entre Standard MIDI File (.mid) e ROM de 30 bits (.txt)
do Piano FPGA, sem algoritmo de seleção monofônica.

Suporta:
- MIDI (.mid) -> ROM (.txt) direto
- ROM (.txt) -> MIDI (.mid)
"""

import argparse
import os
import struct
from typing import Dict, List, Optional, Tuple

TICK_SECONDS = 0.008
ROM_DEPTH = 1024
MAX_NOTES = ROM_DEPTH - 1  # Reserva pelo menos o último endereço com 30'd0 (fim_musica)
TARGET_RMS_VELOCITY = 64.0


def _read_varlen(data: bytes, idx: int) -> Tuple[int, int]:
    """Lê um inteiro Variable-Length Quantity (VLQ) do padrão Standard MIDI File."""
    val = 0
    while True:
        b = data[idx]
        idx += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            break
    return val, idx


def parse_smf_events(
    midi_path: str,
    allowed_channels: Optional[List[int]] = None,
    exclude_channels: Optional[List[int]] = None,
    ignore_drums: bool = True,
) -> List[Dict]:
    """
    Faz o parse binário nativo de um arquivo Standard MIDI File (.mid) e retorna
    uma lista ordenada cronologicamente de eventos com tempo absoluto em segundos (`time_s`).
    Ignora canais de percussão (ch=9) por padrão e filtra canais se especificado.
    """
    with open(midi_path, "rb") as f:
        data = f.read()

    if data[:4] != b"MThd":
        raise ValueError(f"Arquivo MIDI inválido (cabeçalho MThd ausente): {midi_path}")

    hdr_len = struct.unpack(">I", data[4:8])[0]
    _fmt, ntrks, division = struct.unpack(">HHH", data[8:14])
    if division & 0x8000:
        raise ValueError("Divisão SMPTE não suportada; esperado ticks_per_beat.")
    ticks_per_beat = division

    pos = 8 + hdr_len
    raw_events: List[Tuple[int, int, Dict]] = []
    seq_counter = 0

    for _trk in range(ntrks):
        if pos >= len(data):
            break
        chunk_id = data[pos : pos + 4]
        chunk_len = struct.unpack(">I", data[pos + 4 : pos + 8])[0]
        trk_data = data[pos + 8 : pos + 8 + chunk_len]
        pos += 8 + chunk_len

        if chunk_id != b"MTrk":
            continue

        idx = 0
        abs_tick = 0
        running_status = 0

        while idx < len(trk_data):
            delta, idx = _read_varlen(trk_data, idx)
            abs_tick += delta

            status = trk_data[idx]
            if status >= 0x80:
                idx += 1
                if status < 0xF0:
                    running_status = status
            else:
                status = running_status

            if status == 0xFF:
                meta_type = trk_data[idx]
                idx += 1
                mlen, idx = _read_varlen(trk_data, idx)
                mdata = trk_data[idx : idx + mlen]
                idx += mlen
                if meta_type == 0x51 and len(mdata) == 3:
                    tempo_us = (mdata[0] << 16) | (mdata[1] << 8) | mdata[2]
                    raw_events.append((abs_tick, seq_counter, {"type": "tempo", "tempo_us": tempo_us}))
                    seq_counter += 1
            elif status in (0xF0, 0xF7):
                slen, idx = _read_varlen(trk_data, idx)
                idx += slen
            else:
                high = status & 0xF0
                ch = status & 0x0F

                if ignore_drums and ch == 9:
                    idx += 1 if high in (0xC0, 0xD0) else 2
                    continue
                if exclude_channels is not None and ch in exclude_channels:
                    idx += 1 if high in (0xC0, 0xD0) else 2
                    continue
                if allowed_channels is not None and ch not in allowed_channels:
                    idx += 1 if high in (0xC0, 0xD0) else 2
                    continue

                if high in (0xC0, 0xD0):
                    idx += 1
                else:
                    p1 = trk_data[idx]
                    p2 = trk_data[idx + 1]
                    idx += 2
                    if high == 0x90:
                        if p2 == 0:
                            raw_events.append(
                                (abs_tick, seq_counter, {"type": "note_off", "ch": ch, "note": p1, "vel": 0})
                            )
                        else:
                            raw_events.append(
                                (abs_tick, seq_counter, {"type": "note_on", "ch": ch, "note": p1, "vel": p2})
                            )
                        seq_counter += 1
                    elif high == 0x80:
                        raw_events.append(
                            (abs_tick, seq_counter, {"type": "note_off", "ch": ch, "note": p1, "vel": p2})
                        )
                        seq_counter += 1
                    elif high == 0xB0 and p1 == 64:
                        raw_events.append(
                            (abs_tick, seq_counter, {"type": "cc64", "ch": ch, "value": p2})
                        )
                        seq_counter += 1

    raw_events.sort(key=lambda item: (item[0], item[1]))

    tempo_us = 500_000
    last_tick = 0
    current_time_s = 0.0
    timed_events: List[Dict] = []

    for tick, _seq, ev in raw_events:
        delta_ticks = tick - last_tick
        if delta_ticks > 0:
            current_time_s += (delta_ticks * (tempo_us / 1_000_000.0)) / ticks_per_beat
            last_tick = tick
        if ev["type"] == "tempo":
            tempo_us = ev["tempo_us"]
        else:
            ev_copy = dict(ev)
            ev_copy["time_s"] = current_time_s
            timed_events.append(ev_copy)

    return timed_events


def clamp_midi_note(note: int) -> int:
    """Transpõe a nota por oitavas caso esteja fora da faixa suportada (24..107)."""
    while note < 24:
        note += 12
    while note > 107:
        note -= 12
    return note


def extract_sustained_notes(timed_events: List[Dict]) -> List[Dict]:
    """
    Associa cada Note On ao seu Note Off e aplica a lógica física do pedal de sustain
    (Control Change 64 >= 64).
    """
    pedal_down = False
    active_keys: Dict[Tuple[int, int], List[Dict]] = {}
    sustained_notes: List[Dict] = []
    completed_notes: List[Dict] = []

    for ev in timed_events:
        t = ev["time_s"]
        etype = ev["type"]

        if etype == "cc64":
            new_pedal = ev["value"] >= 64
            if pedal_down and not new_pedal:
                for nobj in sustained_notes:
                    nobj["t_end_effective"] = max(nobj["t_key_off"], t)
                    completed_notes.append(nobj)
                sustained_notes.clear()
            pedal_down = new_pedal

        elif etype == "note_on":
            key = (ev["ch"], ev["note"])
            still_sustained = []
            for nobj in sustained_notes:
                if (nobj["ch"], nobj["note"]) == key:
                    nobj["t_end_effective"] = max(nobj["t_key_off"], t)
                    completed_notes.append(nobj)
                else:
                    still_sustained.append(nobj)
            sustained_notes = still_sustained

            active_keys.setdefault(key, []).append(
                {
                    "ch": ev["ch"],
                    "note": ev["note"],
                    "vel": ev["vel"],
                    "t_start": t,
                    "t_key_off": t,
                    "t_end_effective": t,
                }
            )

        elif etype == "note_off":
            key = (ev["ch"], ev["note"])
            stack = active_keys.get(key)
            if stack:
                nobj = stack.pop(0)
                nobj["t_key_off"] = t
                if pedal_down:
                    sustained_notes.append(nobj)
                else:
                    nobj["t_end_effective"] = t
                    completed_notes.append(nobj)

    last_t = timed_events[-1]["time_s"] if timed_events else 0.0
    for stack in active_keys.values():
        for nobj in stack:
            nobj["t_key_off"] = max(nobj["t_start"] + TICK_SECONDS, last_t)
            nobj["t_end_effective"] = nobj["t_key_off"]
            completed_notes.append(nobj)
    for nobj in sustained_notes:
        nobj["t_end_effective"] = max(nobj["t_key_off"], last_t)
        completed_notes.append(nobj)

    completed_notes.sort(key=lambda n: (n["t_start"], n["note"]))
    return completed_notes


def optimize_transposition_for_7_keys(melody: List[Dict]) -> List[Dict]:
    """Transposição clássica direta mantendo contorno sem alterações."""
    if not melody:
        return melody

    pitches = [n["note"] for n in melody]
    best_shift = 0
    best_nat_count = -1
    for shift in range(-6, 7):
        nats = sum(1 for p in pitches if ((p + shift) % 12) in (0, 2, 4, 5, 7, 9, 11))
        if nats > best_nat_count:
            best_nat_count = nats
            best_shift = shift

    shifted = [p + best_shift for p in pitches]
    mean_pitch = sum(shifted) / len(shifted)
    octave_shift = 0
    while (mean_pitch + octave_shift) < 60:
        octave_shift += 12
    while (mean_pitch + octave_shift) > 71:
        octave_shift -= 12

    total_shift = best_shift + octave_shift
    optimized_melody = []
    for n in melody:
        n_copy = dict(n)
        n_copy["note"] = clamp_midi_note(n["note"] + total_shift)
        optimized_melody.append(n_copy)

    return optimized_melody


def normalize_velocities(
    melody: List[Dict],
    target_rms: float = TARGET_RMS_VELOCITY,
) -> List[Dict]:
    """
    Normaliza as velocities da melodia pela média quadrática (RMS, compatível com a
    curva quadrática do ESP32) para `target_rms`, limitando o fator de escala para
    que o pico máximo não ultrapasse 127 (preserva 100% da dinâmica relativa).
    """
    if not melody:
        return melody

    vels = [max(1, min(127, int(n["vel"]))) for n in melody]
    rms = (sum(v * v for v in vels) / len(vels)) ** 0.5
    max_v = max(vels)
    if rms <= 0.0 or max_v <= 0:
        return melody

    scale = min(target_rms / rms, 127.0 / max_v)
    normalized: List[Dict] = []
    for n, v in zip(melody, vels):
        n_copy = dict(n)
        n_copy["vel"] = max(1, min(127, int(round(v * scale))))
        normalized.append(n_copy)
    return normalized


def encode_rom_word(pausa_ticks: int, dur_ticks: int, velocity: int, note_midi: int) -> str:
    """Formata uma palavra de 30 bits `{pausa[7:0], duracao[7:0], velocity[6:0], nota[6:0]}` em binário."""
    pausa_clamped = max(0, min(255, int(pausa_ticks)))
    dur_clamped = max(1, min(255, int(dur_ticks)))
    vel_clamped = max(1, min(127, int(velocity)))
    note_clamped = max(0, min(127, int(note_midi)))
    return f"{pausa_clamped:08b}{dur_clamped:08b}{vel_clamped:07b}{note_clamped:07b}"


def encode_rom_word_hex(pausa_ticks: int, dur_ticks: int, velocity: int, note_midi: int) -> str:
    """Formata uma palavra de 30 bits `{pausa[7:0], duracao[7:0], velocity[6:0], nota[6:0]}` em hexadecimal (8 dígitos)."""
    pausa_clamped = max(0, min(255, int(pausa_ticks)))
    dur_clamped = max(1, min(255, int(dur_ticks)))
    vel_clamped = max(1, min(127, int(velocity)))
    note_clamped = max(0, min(127, int(note_midi)))
    val = (pausa_clamped << 22) | (dur_clamped << 14) | (vel_clamped << 7) | note_clamped
    return f"{val:08x}"


def notes_to_rom_lines(melody: List[Dict], as_hex: bool = False) -> List[str]:
    """Codifica uma lista de notas em palavras de 30 bits + sentinela de fim."""
    lines: List[str] = []
    for i, n in enumerate(melody):
        t_start = n["t_start"]
        raw_sustain_dur = max(TICK_SECONDS, n["t_end_effective"] - t_start)

        if i + 1 < len(melody):
            delta_t = max(TICK_SECONDS, melody[i + 1]["t_start"] - t_start)
            dur_s = min(raw_sustain_dur, delta_t)
            pausa_s = max(0.0, delta_t - dur_s)
        else:
            dur_s = raw_sustain_dur
            pausa_s = 0.0

        dur_ticks = max(1, min(255, int(round(dur_s / TICK_SECONDS))))
        pausa_ticks = max(0, min(255, int(round(pausa_s / TICK_SECONDS))))
        vel = max(1, min(127, n["vel"]))
        note_midi = clamp_midi_note(n["note"])

        if as_hex:
            lines.append(encode_rom_word_hex(pausa_ticks, dur_ticks, vel, note_midi))
        else:
            lines.append(encode_rom_word(pausa_ticks, dur_ticks, vel, note_midi))

    sentinel = "00000000" if as_hex else ("0" * 30)
    lines.append(sentinel)
    return lines


def write_rom_file(path: str, lines: List[str]) -> None:
    """Grava as linhas da ROM em disco."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        for line in lines:
            f.write(line + "\n")


def read_rom_file(path: str) -> List[str]:
    """Lê palavras de 30 bits (binário ou hex) de um arquivo .txt de ROM."""
    words: List[str] = []
    with open(path, "r", encoding="ascii") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("//"):
                continue
            words.append(line)
    return words


def words_to_midi(words: List[str], out_mid_path: str) -> int:
    """
    Exporta uma lista de palavras de 30 bits de volta para um arquivo Standard MIDI File (.mid)
    tocável. Retorna a quantidade de notas gravadas.
    """
    events = bytearray()
    events += b"\x00\xFF\x51\x03\x0F\x42\x40"

    def write_vlq(delta: int) -> None:
        buf = bytearray()
        buf.append(delta & 0x7F)
        delta >>= 7
        while delta > 0:
            buf.append((delta & 0x7F) | 0x80)
            delta >>= 7
        events.extend(reversed(buf))

    pending_delta = 0
    note_count = 0
    for w in words:
        val = int(w, 16) if len(w) == 8 else int(w, 2)
        note = val & 0x7F
        if note == 0:
            break
        vel = (val >> 7) & 0x7F
        dur = (val >> 14) & 0xFF
        pausa = (val >> 22) & 0xFF

        write_vlq(pending_delta)
        events.extend(bytes([0x90, note, vel]))

        write_vlq(dur)
        events.extend(bytes([0x80, note, 0]))

        pending_delta = pausa
        note_count += 1

    write_vlq(pending_delta)
    events += b"\xFF\x2F\x00"

    header = struct.pack(">4sIHHH", b"MThd", 6, 0, 1, 125)
    track = struct.pack(">4sI", b"MTrk", len(events)) + events

    os.makedirs(os.path.dirname(os.path.abspath(out_mid_path)), exist_ok=True)
    with open(out_mid_path, "wb") as f:
        f.write(header + track)
    return note_count


def convert_midi_direct(
    midi_path: str,
    transpose: bool = True,
    as_hex: bool = False,
) -> List[str]:
    """Converte um `.mid` diretamente para linhas de 30 bits sem algoritmo de seleção."""
    timed_events = parse_smf_events(midi_path, ignore_drums=True)
    melody = extract_sustained_notes(timed_events)[:MAX_NOTES]

    if transpose and melody:
        melody = optimize_transposition_for_7_keys(melody)

    if melody:
        melody = normalize_velocities(melody)

    return notes_to_rom_lines(melody, as_hex=as_hex)


def convert_txt_to_midi(txt_path: str, out_mid_path: str) -> int:
    """Converte um arquivo `.txt` de ROM diretamente para `.mid`."""
    words = read_rom_file(txt_path)
    return words_to_midi(words, out_mid_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Conversor direto MIDI <-> ROM (.txt) sem algoritmo de seleção."
    )
    parser.add_argument("input", help="Arquivo de entrada (.mid/.midi para .txt, ou .txt para .mid)")
    parser.add_argument(
        "--out",
        default=None,
        help="Caminho exato do arquivo de saída (opcional)",
    )
    parser.add_argument(
        "--out-dir",
        default="music",
        help="Diretório de saída padrão quando --out não é informado (padrão: music)",
    )
    parser.add_argument(
        "--name",
        default=None,
        help="Nome base do arquivo gerado (padrão: nome do arquivo de entrada)",
    )
    parser.add_argument(
        "--no-transpose",
        action="store_true",
        help="Não transpõe a melodia para otimizar teclas naturais/Oitava 4 (apenas MIDI -> .txt)",
    )
    parser.add_argument(
        "--hex",
        action="store_true",
        help="Gera palavras em hexadecimal (8 dígitos) em vez de binário (30 bits)",
    )
    args = parser.parse_args()

    ext = os.path.splitext(args.input)[1].lower()
    out_base: str = args.name or os.path.splitext(os.path.basename(args.input))[0]

    if ext == ".txt":
        out_mid = args.out or os.path.join(args.out_dir, ".mid", f"{out_base}.mid")
        note_count = convert_txt_to_midi(args.input, out_mid)
        print(f"[OK] Convertido {args.input} -> {out_mid} ({note_count} notas)")
    else:
        lines = convert_midi_direct(
            args.input,
            transpose=not args.no_transpose,
            as_hex=args.hex,
        )
        out_txt = args.out or os.path.join(args.out_dir, f"{out_base}.txt")
        write_rom_file(out_txt, lines)
        active_notes = len(lines) - 1
        print(f"[OK] Convertido {args.input} -> {out_txt} ({active_notes} notas)")


if __name__ == "__main__":
    main()
