// Descricao: Testbench self-checking para o modulo fluxo_dados.
// Funcionamento: Verifica estado pos-reset, debounce de notas, contadores de endereco e pontuacao.

`timescale 1ns / 1ps
`default_nettype none

module fluxo_dados_tb;
  localparam ClkPeriodNs = 20;
  localparam WatchdogNs  = 500_000;

  reg         clk;
  reg         arst;
  reg  [6:0]  botoes;
  reg         btn_modo;
  reg         btn_musica;
  reg         btn_intensidade;
  reg         btn_oitava_up;
  reg         btn_oitava_down;
  reg         btn_sustenido;
  reg         hcsr04_echo;
  reg  [1:0]  modo_ativo;
  reg         escreve_ram;
  reg         conta_endereco;
  reg         zera_endereco;
  reg         inc_acerto;
  reg         inc_erro;

  wire        saida_serial;
  wire [6:0]  leds;
  wire        mudou_modo;
  wire        mudou_musica;
  wire        tem_nota_ativa;
  wire        troca_nota_grav;
  wire        acerto_nota;
  wire        fim_musica;
  wire        pulso_bpm;
  wire [7:0]  acertos;
  wire [7:0]  erros;
  wire [9:0]  pontos_apre;
  wire [9:0]  s_endereco_ram;
  wire [2:0]  s_id_para_led;
  wire [5:0]  out_sel_musica;
  wire [6:0]  db_botoes;
  wire        pwm_out;
  wire [2:0]  oitava_atual;
  wire        sustenido_atual;
  wire        hcsr04_trigger;
  wire [2:0]  out_volume;
  wire        mostra_vol;
  wire [31:0] t_passo_metronomo;

  integer errors    = 0;
  integer tests_run = 0;

  initial clk = 1'b0;
  always #(ClkPeriodNs / 2) clk = ~clk;

  fluxo_dados #(
    .DebounceTecla   (2),
    .DebounceControle(2),
    .ClockDivUart    (4),
    .CiclosTick8ms   (10)
  ) dut (
    .clk              (clk),
    .arst             (arst),
    .botoes           (botoes),
    .btn_modo         (btn_modo),
    .btn_musica       (btn_musica),
    .btn_intensidade  (btn_intensidade),
    .btn_oitava_up    (btn_oitava_up),
    .btn_oitava_down  (btn_oitava_down),
    .btn_sustenido    (btn_sustenido),
    .hcsr04_echo      (hcsr04_echo),
    .modo_ativo       (modo_ativo),
    .escreve_ram      (escreve_ram),
    .conta_endereco   (conta_endereco),
    .zera_endereco    (zera_endereco),
    .inc_acerto       (inc_acerto),
    .inc_erro         (inc_erro),
    .saida_serial     (saida_serial),
    .leds             (leds),
    .mudou_modo       (mudou_modo),
    .mudou_musica     (mudou_musica),
    .tem_nota_ativa   (tem_nota_ativa),
    .troca_nota_grav  (troca_nota_grav),
    .acerto_nota      (acerto_nota),
    .fim_musica       (fim_musica),
    .pulso_bpm        (pulso_bpm),
    .acertos          (acertos),
    .erros            (erros),
    .pontos_apre      (pontos_apre),
    .s_endereco_ram   (s_endereco_ram),
    .s_id_para_led    (s_id_para_led),
    .out_sel_musica   (out_sel_musica),
    .db_botoes        (db_botoes),
    .pwm_out          (pwm_out),
    .oitava_atual     (oitava_atual),
    .sustenido_atual  (sustenido_atual),
    .hcsr04_trigger   (hcsr04_trigger),
    .out_volume       (out_volume),
    .mostra_vol       (mostra_vol),
    .t_passo_metronomo(t_passo_metronomo)
  );

  initial begin
    #WatchdogNs;
    $display("[FATAL] %0t ns: Watchdog timeout - simulation deadlocked.", $time);
    $finish;
  end

  task setup;
    begin
      arst            <= 1'b1;
      botoes          <= 7'd0;
      btn_modo        <= 1'b0;
      btn_musica      <= 1'b0;
      btn_intensidade <= 1'b0;
      btn_oitava_up   <= 1'b0;
      btn_oitava_down <= 1'b0;
      btn_sustenido   <= 1'b0;
      hcsr04_echo     <= 1'b0;
      modo_ativo      <= 2'd0;
      escreve_ram     <= 1'b0;
      conta_endereco  <= 1'b0;
      zera_endereco   <= 1'b1;
      inc_acerto      <= 1'b0;
      inc_erro        <= 1'b0;
      repeat (3) @(posedge clk);
      @(negedge clk) begin
        arst          <= 1'b0;
        zera_endereco <= 1'b0;
      end
      @(posedge clk);
      if (saida_serial === 1'bx || tem_nota_ativa === 1'bx) begin
        $display("[FATAL] %0t ns: Output X post-reset.", $time);
        $finish;
      end
    end
  endtask

  task expect_eq(input integer actual, input integer exp, input [127:0] tag);
    if (actual !== exp) begin
      $display("[FAIL] %0t ns | %0s: exp %0d, got %0d", $time, tag, exp, actual);
      errors = errors + 1;
    end
  endtask

  task test_reset_state;
    begin
      tests_run = tests_run + 1;
      setup();
      #1;
      expect_eq(saida_serial, 1, "UART_IDLE_HIGH");
      expect_eq(tem_nota_ativa, 0, "NO_ACTIVE_NOTE");
      expect_eq(s_endereco_ram, 0, "ADDR_ZERO");
      expect_eq(acertos, 0, "ACERTOS_ZERO");
      expect_eq(erros, 0, "ERROS_ZERO");
    end
  endtask

  task test_note_press_and_debounce;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) botoes <= 7'b000_0001;
      repeat (8) @(posedge clk);
      #1;
      expect_eq(db_botoes, 7'b000_0001, "DB_BOTOES_NOTE_C");
      expect_eq(tem_nota_ativa, 1, "NOTE_ACTIVE");

      @(negedge clk) botoes <= 7'b000_0000;
      repeat (8) @(posedge clk);
      #1;
      expect_eq(tem_nota_ativa, 0, "NOTE_RELEASED");
    end
  endtask

  task test_address_and_score_counters;
    begin
      tests_run = tests_run + 1;
      setup();
      @(negedge clk) begin
        modo_ativo     <= 2'd1;
        conta_endereco <= 1'b1;
        inc_acerto     <= 1'b1;
      end
      repeat (2) @(posedge clk);
      @(negedge clk) begin
        conta_endereco <= 1'b0;
        inc_acerto     <= 1'b0;
        inc_erro       <= 1'b1;
      end
      @(posedge clk);
      @(negedge clk) inc_erro <= 1'b0;
      #1;
      expect_eq(s_endereco_ram, 2, "ADDR_COUNT_2");
      expect_eq(acertos, 2, "ACERTOS_2");
      expect_eq(erros, 1, "ERROS_1");

      @(negedge clk) zera_endereco <= 1'b1;
      @(posedge clk);
      @(negedge clk) zera_endereco <= 1'b0;
      #1;
      expect_eq(s_endereco_ram, 0, "ADDR_CLEARED");
    end
  endtask

  initial begin
    test_reset_state();
    test_note_press_and_debounce();
    test_address_and_score_counters();
    if (errors == 0) begin
      $display("RESULT: ALL TESTS PASSED! (Tests: %0d)", tests_run);
    end else begin
      $display("RESULT: TESTBENCH FAILED! Errors: %0d", errors);
    end
    $finish;
  end
endmodule

`default_nettype wire
