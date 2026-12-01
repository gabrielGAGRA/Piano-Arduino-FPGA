# Synthesizable Verilog-2001 Standards for Intel Cyclone V

Formatting, whitespace, Verilog-2001 syntax, and basic procedural checks are enforced automatically by `verilog-2001-lint` (`v2001-lint` / `python -m verilog2001_lint.cli`, with `iverilog` and `verilator`). Below are the non-obvious conventions, RTL patterns, and Cyclone V hardware invariants.

## 1. File Structure & Directives
- One module per `.v` file, matching the file basename. Name the top wrapper `<design>_top.v`.
- Start every `.v` file with a brief header comment, declare `` `default_nettype none `` before `module`, and restore `` `default_nettype wire `` after `endmodule`.
- Justify intentional linter bypasses with `// lint_waive: RULE_NAME - Reason`.

## 2. Naming & Interfaces
- Identifiers for modules, nets, variables, ports, and functions: `lower_snake_case`.
- `parameter` and `localparam`: `UpperCamelCase`.
- FSM states (`localparam`): `kUpperCamelCase` (e.g., `kIdle`).
- Global macros: `ALL_CAPS` with group prefix (`GROUP__MACRO`). File-local macros: start with `_` (`_LOCAL`) and `` `undef `` at file end.
- Clocks/resets: `clk` (or `<domain>_clk`), `rst` (sync active-high) or `arst` (async active-high). Active-low external inputs end in `_n` and are inverted at top-level (`wire rst = ~rst_n;`).
- Do not end names with `_<digit>` (use `_d1` or arrays).
- Signal qualifier order: semantic (`_bytes`, `_valid`) -> fixed-point (`_s8p8`) -> polarity (`_n`) -> stage/temporal (`_next`, `_d1`, `_le`).
- Port order: `clk`, `rst`/`arst`, flow control, data, status. Tie off unused inputs to sized constants; bind unused outputs as `.unused_out()`.
- Label all `generate` `begin` blocks with `gen_` (`begin : gen_slices`).

## 3. RTL Patterns & Datatypes
- FSMs must use the two-process pattern: combinational block decodes `state_next` and outputs with `default: state_next = 'bx;`; sequential block handles only reset and `state <= state_next`.
- Use `casez` (never `casex`) with `?` as the wildcard literal (never `z`/`Z`).
- Size numeric literals explicitly (e.g., `8'd0`, `4'b0001`), writing out all bits in binary literals.
- Do not test multi-bit vectors directly in boolean contexts; use explicit comparisons (`if (cnt != 4'd0)`).
- Cast unsigned operands with `$signed()` in mixed signed/unsigned operations. Use `>>>` for signed arithmetic shifts.
- Do not assign `'bx` in operational RTL (allowed only in `default:` case branches).
- Do not use `task` in synthesizable RTL; use `function automatic` with an explicit return width.

## 4. Cyclone V Architectural Invariants
- Never create logic-gated or logic-divided clocks (`clk & en`); use flip-flop clock enables (`if (clk_en)`).
- M10K block RAM requires synchronous reads (`always @(posedge clk) q <= mem[addr]`); do not use async reads on M10K arrays.
- Never use internal tri-state buses (`1'bz`); tri-state logic is allowed only for external `inout` pins in `*_top.v`.
- Align DSP multiplier operands to 9, 18, or 27 bits when possible.
- Prefer registering module outputs.
- Isolate clock domain crossings (CDC) in dedicated synchronizer modules.
- `*_top.v` must contain only wiring, polarity inversions, and submodule instantiations — no application logic or sequential registers.
