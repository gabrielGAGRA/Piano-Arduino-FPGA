// Descricao: Testbench auto-verificavel para a memoria ROM sincrona (sync_rom).
// Funcionamento: Valida leitura sincrona em posicoes-chave da Mega-ROM em hexadecimal.

`timescale 1ns / 1ps
`default_nettype none

module sync_rom_tb;

  localparam ClkPeriodNs   = 20;
  localparam DataWidth     = 30;
  localparam AddrWidth     = 14;
  localparam WatchdogMaxNs = 10000;

  reg                  clk;
  reg  [AddrWidth-1:0] address;
  wire [DataWidth-1:0] data_out;

  integer errors    = 0;
  integer tests_run = 0;

  initial clk = 1'b0;
  always #(ClkPeriodNs / 2) clk = ~clk;

  sync_rom #(
    .DataWidth(DataWidth),
    .AddrWidth(AddrWidth),
    .InitFile ("music/partituras.hex"),
    .HexMode  (1)
  ) sync_rom_inst (
    .clk     (clk),
    .address (address),
    .data_out(data_out)
  );

  initial begin
    #WatchdogMaxNs;
    $display("\n[FATAL] %0t ns: Watchdog da simulacao estourou em sync_rom_tb!", $time);
    $finish;
  end

  task read_and_verify(
    input [AddrWidth-1:0] addr,
    input [DataWidth-1:0] exp_data,
    input                 check_exact,
    input [255:0]         test_name
  );
    begin
      tests_run = tests_run + 1;
      @(negedge clk);
      address = addr;
      @(posedge clk);
      #1; // Espera saida do registrador
      if (check_exact) begin
        if (data_out !== exp_data) begin
          $display("[FALHA] %0t ns | %0s: addr=%0d, esperado=0x%0h, obtido=0x%0h",
            $time, test_name, addr, exp_data, data_out);
          errors = errors + 1;
        end else begin
          $display("[SUCESSO] %0s: addr=%0d -> data=0x%0h", test_name, addr, data_out);
        end
      end else begin
        // Apenas verifica se a nota nao eh zero
        if (data_out[6:0] == 7'd0) begin
          $display("[FALHA] %0t ns | %0s: addr=%0d nota esperada nao nula, obtido 0",
            $time, test_name, addr);
          errors = errors + 1;
        end else begin
          $display("[SUCESSO] %0s: addr=%0d -> nota=%0d, data=0x%0h",
            test_name, addr, data_out[6:0], data_out);
        end
      end
    end
  endtask

  initial begin
    $display("INICIANDO SIMULACAO: sync_rom_tb");

    address = {AddrWidth{1'b0}};
    repeat (2) @(posedge clk);

    // Teste 1: Endereco 0 (Primeira nota de Africa) deve ser nota valida (0x09c516c5)
    read_and_verify(14'd0, 30'h09c516c5, 1'b1, "ADDR_0_AFRICA_PRIMEIRA_NOTA");

    // Teste 2: Endereco 2564 (Primeira nota de Clair de Lune) deve ser nota valida
    read_and_verify(14'd2564, 30'h0, 1'b0, "CLAIR_DE_LUNE_PRIMEIRA_NOTA");

    // Teste 3: Endereco 3587 (Sentinela ao final de Clair de Lune)
    read_and_verify(14'd3587, 30'h0, 1'b1, "CLAIR_DE_LUNE_SENTINELA_ZERO");

    // Teste 4: Endereco 5470 (Primeira nota de Do Re Mi Fa) - Nota MIDI 60 (Do)
    read_and_verify(14'd5470, 30'h0, 1'b0, "DO_RE_MI_FA_PRIMEIRA_NOTA");

    // Teste 5: Endereco 5476 (Ultima nota da escala Do Re Mi Fa) - Nota MIDI 71
    read_and_verify(14'd5476, 30'h0, 1'b0, "DO_RE_MI_FA_ULTIMA_NOTA");

    // Teste 6: Endereco 5477 (Sentinela ao final de Do Re Mi Fa)
    read_and_verify(14'd5477, 30'h0, 1'b1, "DO_RE_MI_FA_SENTINELA_ZERO");

    // Teste 7: Enderecos das novas musicas populadas na Mega-ROM
    read_and_verify(14'd8820,  30'h0, 1'b0, "JUMP_UP_SUPER_STAR_PRIMEIRA_NOTA");
    read_and_verify(14'd11030, 30'h0, 1'b0, "NEW_DONK_CITY_PRIMEIRA_NOTA");
    read_and_verify(14'd14835, 30'h0, 1'b0, "WII_SPORTS_PRIMEIRA_NOTA");

    // Teste 8: Ultimo endereco populado da Mega-ROM (sentinela final de Zelda_Lost_Woods)
    read_and_verify(14'd15551, 30'h0, 1'b1, "ULTIMO_ENDERECO_SENTINELA_ZERO");

    #20;
    $display("--------------------------------------------------");
    $display("RESUMO DOS TESTES");
    $display("Testes executados: %0d", tests_run);
    $display("Erros encontrados: %0d", errors);
    if (errors == 0) begin
      $display("RESULTADO: TODOS OS TESTES PASSARAM!");
    end else begin
      $display("RESULTADO: TESTBENCH FALHOU com %0d erro(s)!", errors);
    end
    $display("--------------------------------------------------");
    $finish;
  end

endmodule

`default_nettype wire
