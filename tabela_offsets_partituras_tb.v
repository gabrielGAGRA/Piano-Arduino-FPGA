// Descricao: Testbench auto-verificavel para tabela_offsets_partituras.
// Funcionamento: Valida a resolucao correta dos enderecos base para cada indice de musica.

`timescale 1ns / 1ps
`default_nettype none

module tabela_offsets_partituras_tb;

  localparam AddrWidth     = 15;
  localparam WatchdogMaxNs = 10000;

  reg  [5:0]           musica_id;
  wire [AddrWidth-1:0] base_addr;

  integer errors    = 0;
  integer tests_run = 0;

  tabela_offsets_partituras #(
    .AddrWidth(AddrWidth)
  ) tabela_offsets_partituras_inst (
    .musica_id(musica_id),
    .base_addr(base_addr)
  );

  initial begin
    #WatchdogMaxNs;
    $display(
      "\n[FATAL] %0t ns: Watchdog da simulacao estourou em tabela_offsets_partituras_tb!",
      $time
    );
    $finish;
  end

  task check_offset(
    input [5:0]           id,
    input [AddrWidth-1:0] exp_addr,
    input [255:0]         test_name
  );
    begin
      tests_run = tests_run + 1;
      musica_id = id;
      #10;
      if (base_addr !== exp_addr) begin
        $display("[FALHA] %0t ns | %0s: id=%0d, esperado=0x%0h, obtido=0x%0h",
          $time, test_name, id, exp_addr, base_addr);
        errors = errors + 1;
      end else begin
        $display("[SUCESSO] %0s: id=%0d -> base_addr=0x%0h (%0d)",
          test_name, id, base_addr, base_addr);
      end
    end
  endtask

  initial begin
    $display("INICIANDO SIMULACAO: tabela_offsets_partituras_tb");

    // Testes de musicas com partituras populadas
    check_offset(6'd0,  15'd0,     "AFRICA_OFFSET");
    check_offset(6'd7,  15'd2564,  "CLAIR_DE_LUNE_OFFSET");
    check_offset(6'd12, 15'd5470,  "DO_RE_MI_FA_OFFSET");
    check_offset(6'd25, 15'd8820,  "JUMP_UP_SUPER_STAR_OFFSET");
    check_offset(6'd35, 15'd11030, "NEW_DONK_CITY_OFFSET");
    check_offset(6'd47, 15'd13482, "TRAITORS_REQUIEM_OFFSET");
    check_offset(6'd51, 15'd14835, "WII_SPORTS_OFFSET");

    // Testes de slot 54 (RAM do usuario) e indices fora da faixa
    check_offset(6'd54, 15'd0,     "RAM_SLOT_54_OFFSET_ZERO");
    check_offset(6'd63, 15'd0,     "FORA_DE_LIMITES_OFFSET_ZERO");

    #10;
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
