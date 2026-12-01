// Descricao: Testbench self-checking para o modulo debounce.
// Funcionamento: Verifica rejeicao de glitches curtos e estabilizacao de entradas multicanal.

`timescale 1ns / 1ps
`default_nettype none

module debounce_tb;
  localparam ClkPeriodNs = 20;
  localparam WatchdogNs  = 100_000;
  localparam WidthSim    = 4;
  localparam FiltroSim   = 5;

  reg                 clk;
  reg                 arst;
  reg  [WidthSim-1:0] in_sig;
  wire [WidthSim-1:0] out_sig;

  integer errors    = 0;
  integer tests_run = 0;

  initial clk = 1'b0;
  always #(ClkPeriodNs / 2) clk = ~clk;

  debounce #(
    .Width      (WidthSim),
    .TempoFiltro(FiltroSim)
  ) dut (
    .clk (clk),
    .arst(arst),
    .in  (in_sig),
    .out (out_sig)
  );

  initial begin
    #WatchdogNs;
    $display("[FATAL] %0t ns: Watchdog timeout - simulation deadlocked.", $time);
    $finish;
  end

  task setup;
    begin
      arst   <= 1'b1;
      in_sig <= {WidthSim{1'b0}};
      repeat (2) @(posedge clk);
      @(negedge clk) arst <= 1'b0;
      @(posedge clk);
      if (^out_sig === 1'bx) begin
        $display("[FATAL] %0t ns: Output X post-reset.", $time);
        $finish;
      end
    end
  endtask

  task expect_vec(input [WidthSim-1:0] exp, input [127:0] tag);
    if (out_sig !== exp) begin
      $display("[FAIL] %0t ns | %0s: exp 0b%0b, got 0b%0b", $time, tag, exp, out_sig);
      errors = errors + 1;
    end
  endtask

  task test_glitch_rejection;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) in_sig <= 4'b0001;
      repeat (3) @(posedge clk);
      @(negedge clk) in_sig <= 4'b0000;
      repeat (6) @(posedge clk);
      #1;
      expect_vec(4'b0000, "GLITCH_REJECTED");
    end
  endtask

  task test_stable_press_and_release;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) in_sig <= 4'b0101;
      repeat (FiltroSim + 4) @(posedge clk);
      #1;
      expect_vec(4'b0101, "STABLE_HIGH");

      @(negedge clk) in_sig <= 4'b0001;
      repeat (FiltroSim + 4) @(posedge clk);
      #1;
      expect_vec(4'b0001, "PARTIAL_RELEASE");

      @(negedge clk) in_sig <= 4'b0000;
      repeat (FiltroSim + 4) @(posedge clk);
      #1;
      expect_vec(4'b0000, "FULL_RELEASE");
    end
  endtask

  initial begin
    test_glitch_rejection();
    test_stable_press_and_release();
    if (errors == 0) begin
      $display("RESULT: ALL TESTS PASSED! (Tests: %0d)", tests_run);
    end else begin
      $display("RESULT: TESTBENCH FAILED! Errors: %0d", errors);
    end
    $finish;
  end
endmodule

`default_nettype wire
