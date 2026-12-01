// Descricao: Testbench self-checking para o modulo gerador_pwm.
// Funcionamento: Verifica duty cycles 0%, 25%, 50% e 100% ao longo do periodo PWM.

`timescale 1ns / 1ps
`default_nettype none

module gerador_pwm_tb;
  localparam ClkPeriodNs = 20;
  localparam WatchdogNs  = 10_000_000;
  localparam PeriodoPwm  = 65536;

  reg        clk;
  reg        arst;
  reg  [3:0] duty_cycle;
  wire       pwm_out;

  integer errors    = 0;
  integer tests_run = 0;

  initial clk = 1'b0;
  always #(ClkPeriodNs / 2) clk = ~clk;

  gerador_pwm dut (
    .clk       (clk),
    .arst      (arst),
    .duty_cycle(duty_cycle),
    .pwm_out   (pwm_out)
  );

  initial begin
    #WatchdogNs;
    $display("[FATAL] %0t ns: Watchdog timeout - simulation deadlocked.", $time);
    $finish;
  end

  task setup;
    begin
      arst       <= 1'b1;
      duty_cycle <= 4'h0;
      repeat (2) @(posedge clk);
      @(negedge clk) arst <= 1'b0;
      @(posedge clk);
      if (pwm_out === 1'bx) begin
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

  task count_high_cycles(input integer num_cycles, output integer high_cnt);
    integer k;
    begin
      high_cnt = 0;
      for (k = 0; k < num_cycles; k = k + 1) begin
        @(negedge clk);
        if (pwm_out === 1'b1) begin
          high_cnt = high_cnt + 1;
        end
      end
    end
  endtask

  task test_duty_zero;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) duty_cycle <= 4'h0;
      count_high_cycles(256, high_cnt);
      expect_int(high_cnt, 0, "DUTY_ZERO");
    end
  endtask

  task test_duty_full;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) duty_cycle <= 4'hF;
      count_high_cycles(256, high_cnt);
      expect_int(high_cnt, 256, "DUTY_FULL");
    end
  endtask

  task test_duty_half;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) duty_cycle <= 4'h8;
      count_high_cycles(PeriodoPwm, high_cnt);
      expect_int(high_cnt, 32768, "DUTY_50PCT");
    end
  endtask

  task test_duty_quarter;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) duty_cycle <= 4'h4;
      count_high_cycles(PeriodoPwm, high_cnt);
      expect_int(high_cnt, 16384, "DUTY_25PCT");
    end
  endtask

  initial begin
    test_duty_zero();
    test_duty_full();
    test_duty_half();
    test_duty_quarter();
    if (errors == 0) begin
      $display("RESULT: ALL TESTS PASSED! (Tests: %0d)", tests_run);
    end else begin
      $display("RESULT: TESTBENCH FAILED! Errors: %0d", errors);
    end
    $finish;
  end
endmodule

`default_nettype wire
