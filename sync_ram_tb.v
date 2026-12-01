// Descricao: Testbench self-checking para o modulo sync_ram.
// Funcionamento: Verifica escrita, leitura sincrona e comportamento de sobrescrita.

`timescale 1ns / 1ps
`default_nettype none

module sync_ram_tb;
  localparam ClkPeriodNs = 20;
  localparam WatchdogNs  = 100_000;
  localparam DataWidth   = 8;
  localparam AddrWidth   = 4;

  reg                  clk;
  reg                  we;
  reg  [AddrWidth-1:0] address;
  reg  [DataWidth-1:0] data_in;
  wire [DataWidth-1:0] data_out;

  integer errors    = 0;
  integer tests_run = 0;

  initial clk = 1'b0;
  always #(ClkPeriodNs / 2) clk = ~clk;

  sync_ram #(
    .DataWidth(DataWidth),
    .AddrWidth(AddrWidth)
  ) dut (
    .clk     (clk),
    .we      (we),
    .address (address),
    .data_in (data_in),
    .data_out(data_out)
  );

  initial begin
    #WatchdogNs;
    $display("[FATAL] %0t ns: Watchdog timeout - simulation deadlocked.", $time);
    $finish;
  end

  task setup;
    begin
      we      <= 1'b0;
      address <= {AddrWidth{1'b0}};
      data_in <= {DataWidth{1'b0}};
      @(posedge clk);
    end
  endtask

  task expect_data(input [DataWidth-1:0] exp, input [127:0] tag);
    if (data_out !== exp) begin
      $display("[FAIL] %0t ns | %0s: exp 0x%0h, got 0x%0h", $time, tag, exp, data_out);
      errors = errors + 1;
    end
  endtask

  task write_word(input [AddrWidth-1:0] addr, input [DataWidth-1:0] val);
    begin
      @(negedge clk);
      we      <= 1'b1;
      address <= addr;
      data_in <= val;
      @(posedge clk);
      @(negedge clk);
      we      <= 1'b0;
    end
  endtask

  task read_word(input [AddrWidth-1:0] addr);
    begin
      @(negedge clk);
      we      <= 1'b0;
      address <= addr;
      @(posedge clk);
      #1;
    end
  endtask

  task test_write_and_read_back;
    begin
      tests_run = tests_run + 1;
      setup();
      write_word(4'h0, 8'hA5);
      write_word(4'h5, 8'h3C);
      write_word(4'hF, 8'h7E);

      read_word(4'h0);
      expect_data(8'hA5, "READ_ADDR_0");

      read_word(4'h5);
      expect_data(8'h3C, "READ_ADDR_5");

      read_word(4'hF);
      expect_data(8'h7E, "READ_ADDR_F");
    end
  endtask

  task test_overwrite_and_old_data_on_write;
    begin
      tests_run = tests_run + 1;
      setup();
      write_word(4'h2, 8'h11);
      read_word(4'h2);
      expect_data(8'h11, "INIT_ADDR_2");

      // Overwrite addr 2: data_out captures old value on write edge
      @(negedge clk);
      we      <= 1'b1;
      address <= 4'h2;
      data_in <= 8'h99;
      @(posedge clk);
      #1;
      expect_data(8'h11, "OLD_DATA_ON_WRITE");

      read_word(4'h2);
      expect_data(8'h99, "NEW_DATA_AFTER_WRITE");
    end
  endtask

  initial begin
    test_write_and_read_back();
    test_overwrite_and_old_data_on_write();
    if (errors == 0) begin
      $display("RESULT: ALL TESTS PASSED! (Tests: %0d)", tests_run);
    end else begin
      $display("RESULT: TESTBENCH FAILED! Errors: %0d", errors);
    end
    $finish;
  end
endmodule

`default_nettype wire
