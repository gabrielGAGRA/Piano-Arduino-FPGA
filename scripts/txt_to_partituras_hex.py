import argparse
from pathlib import Path


def read_rom_lines(txt_path: Path) -> list[str]:
    words: list[str] = []

    for line_number, raw_line in enumerate(txt_path.read_text(encoding="ascii").splitlines(), 1):
        word = raw_line.strip()
        if not word:
            continue

        if len(word) != 30 or any(bit not in "01" for bit in word):
            raise ValueError(
                f"{txt_path.name}:{line_number}: palavra invalida "
                f"(esperados 30 bits binarios, recebido {word!r})"
            )

        words.append(f"{int(word, 2):08x}")

    return words


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Concatena arquivos TXT binarios de uma pasta em partituras.hex."
    )
    parser.add_argument(
        "input_dir",
        nargs="?",
        default="music",
        help="Pasta com os arquivos .txt (padrao: music)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Arquivo hexadecimal de saida (padrao: <input-dir>/partituras.hex)",
    )
    parser.add_argument(
        "--offsets",
        default=None,
        help="Arquivo decimal dos offsets (padrao: <input-dir>/offsets_partituras.txt)",
    )
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    if not input_dir.is_dir():
        parser.error(f"Pasta nao encontrada: {input_dir}")

    offsets_output_path = Path(args.offsets) if args.offsets else input_dir / "offsets_partituras.txt"
    offsets_output_resolved = offsets_output_path.resolve()
    txt_files = sorted(
        (
            path
            for path in input_dir.glob("*.txt")
            if path.is_file() and path.resolve() != offsets_output_resolved
        ),
        key=lambda path: path.name.casefold(),
    )
    if not txt_files:
        parser.error(f"Nenhum arquivo .txt encontrado em: {input_dir}")

    output_path = Path(args.output) if args.output else input_dir / "partituras.hex"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    words: list[str] = []
    offsets: list[int] = []

    for txt_path in txt_files:
        offsets.append(len(words))
        words.extend(read_rom_lines(txt_path))

    output_path.write_text("\n".join(words) + "\n", encoding="ascii", newline="\n")
    offsets_output_path.write_text(
        "\n".join(str(offset) for offset in offsets) + "\n",
        encoding="ascii",
        newline="\n",
    )
    print(
        f"[OK] Gerado {output_path} com {len(words)} palavras "
        f"de {len(txt_files)} arquivos TXT"
    )
    print(f"[OK] Gerado {offsets_output_path} com {len(offsets)} offsets")


if __name__ == "__main__":
    main()
