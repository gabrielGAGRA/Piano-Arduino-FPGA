# Testbench & Simulation Contract

Structural and directive rules (`<module>_tb.v`, portless module, `` `timescale ``, `` `default_nettype none/wire ``, named ports, `$finish`, no `$stop`, no `$test$plusargs`) are enforced by `v2001-lint` (with `--fix` for directives/formatting). Deadlock timeout (`60s`) is enforced by `scripts/run_all_tbs.py`.

## Runner Output Contract

- `scripts/run_all_tbs.py` fails a testbench if the exit code is non-zero or stdout/stderr contains `[FAIL]`, `[FATAL]`, or `TESTBENCH FAILED`.
- Track `integer errors = 0;` and `integer tests_run = 0;`.
- Print `RESULT: ALL TESTS PASSED` when `errors == 0`, or `RESULT: TESTBENCH FAILED` with the error count when `errors > 0`, then exit with `$finish;`.
- Non-fatal checks (`expect_*`) log `[FAIL]`, increment `errors`, and continue. Structural failures (reset deadlock, `X` post-reset) log `[FATAL]` and abort immediately with `$finish;`.

## Verification Structure

- Override physical timing parameters (prescalers, debounce counts) to small values so simulations finish in milliseconds.
- Provide a `setup` or `reset_dut` task called before each scenario to initialize inputs, apply synchronous reset, and check outputs are not `X`/`Z`.
- Isolate scenarios in dedicated `test_<scenario>` tasks to avoid failure cascades.
- Use `$value$plusargs` instead of `$test$plusargs` for runtime arguments.
