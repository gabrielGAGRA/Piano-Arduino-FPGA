// Descricao: Testbench self-checking para o modulo controle_servo_8.
// Funcionamento: Verifica largura padrao pos-reset, atualizacao sem glitch no rollover e extremos.

`timescale 1ns / 1ps
`default_nettype none

module controle_servo_8_tb;
  localparam ClkPeriodNs = 20;
  localparam WatchdogNs  = 500_000;
  localparam PeriodoSim  = 100;

  reg        clk;
  reg        arst;
  reg  [2:0] posicao;
  wire       controle;

  integer errors    = 0;
  integer tests_run = 0;

  initial clk = 1'b0;
  always #(ClkPeriodNs / 2) clk = ~clk;

  controle_servo_8 #(
    .ConfPeriodo(PeriodoSim),
    .Largura000 (10),
    .Largura001 (15),
    .Largura010 (20),
    .Largura011 (25),
    .Largura100 (30),
    .Largura101 (35),
    .Largura110 (40),
    .Largura111 (45)
  ) dut (
    .clk     (clk),
    .arst    (arst),
    .posicao (posicao),
    .controle(controle)
  );

  initial begin
    #WatchdogNs;
    $display("[FATAL] %0t ns: Watchdog timeout - simulation deadlocked.", $time);
    $finish;
  end

  task setup;
    begin
      arst    <= 1'b1;
      posicao <= 3'b011;
      repeat (2) @(posedge clk);
      @(negedge clk) arst <= 1'b0;
      @(posedge clk);
      if (controle === 1'bx) begin
        $display("[FATAL] %0t ns: Output X post-reset.", $time);
        $finish;
      end
    end
  endtask

  task expect_int(input integer actual, input integer exp, input [127:0] tag);
    if (actual !== exp) begin
      $display("[FAIL] %0t ns | %0s: exp %0d, got %0d", $time, tag, exp, actual);
      errors = errors + 1;
    end
  endtask

  task measure_period(output integer high_cnt);
    integer k;
    begin
      high_cnt = 0;
      for (k = 0; k < PeriodoSim; k = k + 1) begin
        @(negedge clk);
        if (controle === 1'b1) begin
          high_cnt = high_cnt + 1;
        end
      end
    end
  endtask

  task test_reset_default_width;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      measure_period(high_cnt);
      expect_int(high_cnt, 25, "RESET_POS_011");
    end
  endtask

  task test_position_000;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) posicao <= 3'b000;
      // Wait one period so rollover latches new position
      measure_period(high_cnt);
      expect_int(high_cnt, 25, "PRE_ROLLOVER_NO_GLITCH");
      measure_period(high_cnt);
      expect_int(high_cnt, 10, "POS_000_WIDTH");
    end
  endtask

  task test_position_111;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) posicao <= 3'b111;
      measure_period(high_cnt);
      measure_period(high_cnt);
      expect_int(high_cnt, 45, "POS_111_WIDTH");
    end
  endtask

  initial begin
    test_reset_default_width();
    test_position_000();
    test_position_111();
    if (errors == 0) begin
      $display("RESULT: ALL TESTS PASSED! (Tests: %0d)", tests_run);
    end else begin
      $display("RESULT: TESTBENCH FAILED! Errors: %0d", errors);
    end
    $finish;
  end
endmodule

`default_nettype wire
