// Descricao: Testbench self-checking para o modulo gerador_audio.
// Funcionamento: Verifica silencio em idle, pulsos com envelope ADSR e mudo em volume zero.

`timescale 1ns / 1ps
`default_nettype none

module gerador_audio_tb;
  localparam ClkPeriodNs = 20;
  localparam WatchdogNs  = 2_000_000;

  reg         clk;
  reg         arst;
  reg  [17:0] fim_contagem;
  reg         habilitar;
  reg  [3:0]  nivel_volume;
  wire        buzzer;

  integer errors    = 0;
  integer tests_run = 0;

  initial clk = 1'b0;
  always #(ClkPeriodNs / 2) clk = ~clk;

  gerador_audio dut (
    .clk         (clk),
    .arst        (arst),
    .fim_contagem(fim_contagem),
    .habilitar   (habilitar),
    .nivel_volume(nivel_volume),
    .buzzer      (buzzer)
  );

  initial begin
    #WatchdogNs;
    $display("[FATAL] %0t ns: Watchdog timeout - simulation deadlocked.", $time);
    $finish;
  end

  task setup;
    begin
      arst         <= 1'b1;
      fim_contagem <= 18'd32;
      habilitar    <= 1'b0;
      nivel_volume <= 4'd15;
      repeat (2) @(posedge clk);
      @(negedge clk) arst <= 1'b0;
      @(posedge clk);
      if (buzzer === 1'bx) begin
        $display("[FATAL] %0t ns: Output X post-reset.", $time);
        $finish;
      end
    end
  endtask

  task test_idle_silent;
    integer k;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      high_cnt = 0;
      for (k = 0; k < 200; k = k + 1) begin
        @(negedge clk);
        if (buzzer === 1'b1) begin
          high_cnt = high_cnt + 1;
        end
      end
      if (high_cnt !== 0) begin
        $display("[FAIL] %0t ns | IDLE_SILENT: exp 0, got %0d", $time, high_cnt);
        errors = errors + 1;
      end
    end
  endtask

  task test_active_note_generates_pulses;
    integer k;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) begin
        fim_contagem <= 18'd32;
        nivel_volume <= 4'd15;
        habilitar    <= 1'b1;
      end
      high_cnt = 0;
      // Run enough cycles for ADSR attack to ramp envelope_val_reg > 0
      for (k = 0; k < 6000; k = k + 1) begin
        @(negedge clk);
        if (buzzer === 1'b1) begin
          high_cnt = high_cnt + 1;
        end
      end
      if (high_cnt === 0) begin
        $display("[FAIL] %0t ns | ACTIVE_PULSES: exp >0, got 0", $time);
        errors = errors + 1;
      end
    end
  endtask

  task test_volume_zero_mutes;
    integer k;
    integer high_cnt;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) begin
        fim_contagem <= 18'd32;
        nivel_volume <= 4'd0;
        habilitar    <= 1'b1;
      end
      high_cnt = 0;
      for (k = 0; k < 2000; k = k + 1) begin
        @(negedge clk);
        if (buzzer === 1'b1) begin
          high_cnt = high_cnt + 1;
        end
      end
      if (high_cnt !== 0) begin
        $display("[FAIL] %0t ns | VOLUME_ZERO_MUTE: exp 0, got %0d", $time, high_cnt);
        errors = errors + 1;
      end
    end
  endtask

  initial begin
    test_idle_silent();
    test_active_note_generates_pulses();
    test_volume_zero_mutes();
    if (errors == 0) begin
      $display("RESULT: ALL TESTS PASSED! (Tests: %0d)", tests_run);
    end else begin
      $display("RESULT: TESTBENCH FAILED! Errors: %0d", errors);
    end
    $finish;
  end
endmodule

`default_nettype wire
