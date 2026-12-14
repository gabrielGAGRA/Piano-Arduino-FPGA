#!/usr/bin/env python3
"""Compila e executa todos os testbenches (*_tb.v) no ModelSim."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_TBS = {"sim_audio_player_tb"}
TB_TIMEOUT_SEC = 60


def find_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    fallback = Path(r"C:\intelFPGA_lite\20.1\modelsim_ase\win32aloem") / f"{name}.exe"
    if fallback.exists():
        return str(fallback)
    sys.exit(f"[ERRO] Ferramenta '{name}' nao encontrada no PATH.")


def main() -> int:
    vlib = find_tool("vlib")
    vlog = find_tool("vlog")
    vsim = find_tool("vsim")

    all_v = sorted(ROOT.glob("*.v"))
    rtl_files = [str(f) for f in all_v if not f.name.endswith("_tb.v")]
    tb_files = [f for f in all_v if f.name.endswith("_tb.v") and f.stem not in SKIP_TBS]

    if len(sys.argv) > 1:
        wanted = {arg.removesuffix(".v") for arg in sys.argv[1:]}
        tb_files = [f for f in tb_files if f.stem in wanted]
        if not tb_files:
            print("Nenhum testbench correspondente encontrado.")
            return 1

    with tempfile.TemporaryDirectory(prefix="msim_work_") as work_dir:
        subprocess.run([vlib, work_dir], check=True, stdout=subprocess.DEVNULL)

        compile_cmd = [vlog, "-work", work_dir, "-quiet"] + rtl_files + [str(f) for f in tb_files]
        comp = subprocess.run(compile_cmd, cwd=ROOT, capture_output=True, text=True)
        if comp.returncode != 0:
            print(comp.stdout)
            print(comp.stderr)
            return 1

        failed = []
        for tb in tb_files:
            try:
                proc = subprocess.run(
                    [vsim, "-c", "-quiet", "-lib", work_dir, tb.stem, "-do", "run -all; quit -f"],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=TB_TIMEOUT_SEC,
                )
            except subprocess.TimeoutExpired:
                print(f"[FAIL] {tb.stem} (timeout > {TB_TIMEOUT_SEC}s)")
                failed.append(tb.stem)
                continue
            out = proc.stdout + proc.stderr
            has_fail = any(
                tok in out
                for tok in ("[FAIL]", "[FALHA]", "[FATAL]", "TESTBENCH FAILED", "TESTBENCH FALHOU")
            )
            if proc.returncode != 0 or has_fail:
                print(f"[FAIL] {tb.stem}")
                for line in out.splitlines():
                    if any(
                        tok in line
                        for tok in ("FAIL", "FALHA", "FALHOU", "FATAL", "Error", "RESULT:", "RESULTADO:")
                    ):
                        print(f"       {line}")
                failed.append(tb.stem)
            else:
                print(f"[PASS] {tb.stem}")

    total = len(tb_files)
    print(f"\nResumo: {total - len(failed)}/{total} testbenches passaram.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
