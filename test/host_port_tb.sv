// Self-check for the host port's row loading (0x7L), and that setting registers and pushing
// bytes still work beside it. Every write and push the port gives is recorded and compared.
`default_nettype none
`timescale 1ns / 1ps

module host_port_tb;
  reg clk = 0, rst_n = 0;
  reg cs_n = 1, sck = 0, mosi = 0;
  wire miso, cfg_we;
  wire [10:0] cfg_addr;
  wire [7:0] data;
  wire [4:0] go, tx_push, tx_clear, rx_pop, rx_clear;

  always #8.333 clk = ~clk;

  host_port dut (
      .*,
      .tx_empty(5'h1F), .tx_full(5'h00), .rx_data(40'h0), .rx_empty(5'h1F), .rx_full(5'h00)
  );

  // What the port did: register writes as {address, value}, pushes as {lanes, byte}.
  // A row is two register writes: FSM f's row r is at 0x400 + 0x80 f + 2 r, high byte first.
  reg [18:0] sets[200];
  reg [12:0] pushes[20];
  integer n_sets = 0, n_pushes = 0, i;
  always @(posedge clk) begin
    if (cfg_we) begin sets[n_sets] = {cfg_addr, data}; n_sets = n_sets + 1; end
    if (|tx_push) begin pushes[n_pushes] = {tx_push, data}; n_pushes = n_pushes + 1; end
  end
  function [18:0] at(input integer f, input integer n, input [7:0] b);  // byte n of FSM f's table
    at = {11'(1024 + 128 * f + n), b};
  endfunction

  // SPI mode 0, bit 7 first, 12 clocks per bit: slow enough for the port's sampling.
  task send(input [7:0] b);
    integer k;
    begin
      for (k = 7; k >= 0; k = k - 1) begin
        mosi = b[k];
        repeat (6) @(negedge clk);
        sck = 1;
        repeat (6) @(negedge clk);
        sck = 0;
      end
    end
  endtask
  task open;
    begin cs_n = 0; repeat (6) @(negedge clk); end
  endtask
  task close;
    begin repeat (6) @(negedge clk); cs_n = 1; repeat (6) @(negedge clk); end
  endtask
  task clear;
    begin n_sets = 0; n_pushes = 0; end
  endtask
  task want(input integer s, input integer p, input [255:0] what);
    begin
      if (n_sets != s || n_pushes != p)
        $fatal(1, "%0s: %0d register writes, %0d pushes; want %0d, %0d", what, n_sets, n_pushes, s, p);
    end
  endtask

  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    repeat (4) @(negedge clk);

    // Three rows for FSM 2, from its row 0 on.
    open; send(8'h72);
    send(8'hA1); send(8'hB2); send(8'hC3); send(8'hD4); send(8'h00); send(8'hFF);
    close;
    want(6, 0, "three rows");
    if (sets[0] !== at(2, 0, 8'hA1) || sets[1] !== at(2, 1, 8'hB2) || sets[2] !== at(2, 2, 8'hC3) ||
        sets[3] !== at(2, 3, 8'hD4) || sets[4] !== at(2, 4, 8'h00) || sets[5] !== at(2, 5, 8'hFF))
      $fatal(1, "three rows: got %h %h %h %h %h %h", sets[0], sets[1], sets[2], sets[3], sets[4], sets[5]);

    // After a message with an odd number of bytes, the next one starts at row 0 again.
    clear; open; send(8'h71); send(8'h11); send(8'h22); send(8'h33); close;
    want(3, 0, "odd byte");
    clear; open; send(8'h71); send(8'h44); send(8'h55); close;
    want(2, 0, "after an odd byte");
    if (sets[0] !== at(1, 0, 8'h44) || sets[1] !== at(1, 1, 8'h55))
      $fatal(1, "after an odd byte: got %h %h", sets[0], sets[1]);

    // Every FSM number has its own addresses (5 to 7 exist in no fabric).
    for (i = 0; i < 8; i = i + 1) begin
      clear; open; send(8'h70 | 8'(i)); send(8'(i)); send(8'h5A); close;
      want(2, 0, "which FSM");
      if (sets[0] !== at(i, 0, 8'(i)) || sets[1] !== at(i, 1, 8'h5A)) $fatal(1, "FSM %0d: got %h %h", i, sets[0], sets[1]);
    end

    // A full table, and one row more: 64 rows in order, then on into the next FSM's addresses.
    clear; open; send(8'h73);
    for (i = 0; i < 65; i = i + 1) begin send(8'(i)); send(~8'(i)); end
    close;
    want(130, 0, "full table");
    for (i = 0; i < 65; i = i + 1)
      if (sets[2*i] !== at(3, 2 * i, 8'(i)) || sets[2*i+1] !== at(3, 2 * i + 1, ~8'(i)))
        $fatal(1, "full table, row %0d: got %h %h", i, sets[2*i], sets[2*i+1]);

    // Setting registers after loading rows starts from the address given, below 0x400.
    clear; open; send(8'h01); send(8'h23); send(8'hAA); send(8'hBB); close;
    want(2, 0, "set registers");
    if (sets[0] !== {11'h123, 8'hAA} || sets[1] !== {11'h124, 8'hBB})
      $fatal(1, "set registers: got %h %h", sets[0], sets[1]);

    // And rows after registers start at row 0, not where the registers ended.
    clear; open; send(8'h73); send(8'hDE); send(8'hAD); close;
    want(2, 0, "rows after registers");
    if (sets[0] !== at(3, 0, 8'hDE) || sets[1] !== at(3, 1, 8'hAD)) $fatal(1, "rows after registers: got %h %h", sets[0], sets[1]);

    // Pushing bytes is untouched.
    clear; open; send(8'h13); send(8'h77); send(8'h88); close;
    want(0, 2, "push");
    if (pushes[0] !== {5'b01000, 8'h77} || pushes[1] !== {5'b01000, 8'h88})
      $fatal(1, "push: got %h %h", pushes[0], pushes[1]);

    $display("host_port: PASS (row loading, with register writes and pushes beside it)");
    $finish;
  end
endmodule
