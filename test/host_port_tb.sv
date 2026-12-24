// Self-check for the host port: every command, against a record of what it did. Whole-chip
// behaviour is in chip_tb.sv.
`default_nettype none
`timescale 1ns / 1ps

module host_port_tb;
  reg clk = 0, rst_n = 0;
  reg cs_n = 1, sck = 0, mosi = 0;
  wire miso, cfg_we;
  wire [10:0] cfg_addr;
  wire [7:0] data;
  wire [5:0] go, tx_push, tx_clear, rx_pop, rx_clear;
  reg [5:0] rx_empty = 6'h3F, rx_overflow = 0;
  wire [47:0] rx_data = 48'hA5A4A3A2A1A0;  // lane n holds A0 + n

  always #8.333 clk = ~clk;

  host_port dut (.*, .tx_empty(6'h2A), .tx_full(6'h15), .rx_full(6'h0C));

  // One entry for each strobe: {which, address or lanes, byte}
  localparam SET = 0, PUSH = 1, READ = 2, GO = 3, CLEAR_TX = 4, CLEAR_RX = 5, STATUS = 6;
  reg [21:0] did[$];
  always @(posedge clk) begin
    if (cfg_we) did.push_back({3'(SET), cfg_addr, data});
    if (|tx_push) did.push_back({3'(PUSH), 5'b0, tx_push, data});
    if (|rx_pop) did.push_back({3'(READ), 5'b0, rx_pop, 8'b0});
    if (|go) did.push_back({3'(GO), 5'b0, go, 8'b0});
    if (|tx_clear) did.push_back({3'(CLEAR_TX), 5'b0, tx_clear, 8'b0});
    if (|rx_clear) did.push_back({3'(CLEAR_RX), 5'b0, rx_clear, 8'b0});
  end
  task want(input integer op, input [10:0] where, input [7:0] b);
    begin
      if (did.size() == 0) $fatal(1, "command %0d did nothing, want %h %h", op, where, b);
      if (did[0] !== {3'(op), where, b}) $fatal(1, "command %0d: %b, want %h %h", op, did[0], where, b);
      void'(did.pop_front());
    end
  endtask
  task done;
    if (did.size() != 0) $fatal(1, "did %b as well", did[0]);
  endtask

  // SPI mode 0, bit 7 first, 12 clocks per bit: slow enough for the port's sampling.
  reg [7:0] back;
  task bits(input [7:0] b, input integer n);
    integer k;
    for (k = 7; k >= 8 - n; k = k - 1) begin
      mosi = b[k];
      repeat (6) @(negedge clk);
      sck = 1; back[k] = miso;
      repeat (6) @(negedge clk);
      sck = 0;
    end
  endtask
  task send(input [7:0] b, input [7:0] reply);
    begin
      bits(b, 8);
      if (back !== reply) $fatal(1, "byte %h was answered %h, want %h", b, back, reply);
    end
  endtask
  task open(input integer op, input [4:0] arg);
    begin
      cs_n = 0; repeat (6) @(negedge clk);
      send({3'(op), arg}, {|rx_overflow, 1'b0, ~rx_empty});
    end
  endtask
  task close;
    begin repeat (6) @(negedge clk); cs_n = 1; repeat (6) @(negedge clk); end
  endtask

  integer i, n;
  reg [10:0] a;
  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    repeat (4) @(negedge clk);

    // Registers: from any address on, across a page, and all 128 bytes of an FSM's table.
    for (i = 0; i < 24; i = i + 1) begin
      a = i == 0 ? 11'h1FE : i == 1 ? 11'h480 : 11'($urandom_range(2000));
      n = i == 1 ? 128 : 1 + $urandom_range(6);
      open(SET, {2'b0, a[10:8]}); send(a[7:0], 0);
      for (int j = 0; j < n; j++) send(8'(j * 29 + i), 0);
      close;
      for (int j = 0; j < n; j++) want(SET, a + 11'(j), 8'(j * 29 + i));
      done;
    end
    // Two lanes of bytes, and none on the lanes that do not exist.
    for (i = 0; i < 8; i = i + 1) begin
      open(PUSH, 5'(i)); send(8'h77, 0); send(8'h88, 0); close;
      if (i < 6) begin want(PUSH, 11'd1 << i, 8'h77); want(PUSH, 11'd1 << i, 8'h88); end
      done;
    end
    // Reading: the byte is popped once it is out. 0 and no pop from an empty FIFO.
    rx_empty = 6'b010110;
    for (i = 0; i < 8; i = i + 1) begin
      open(READ, 5'(i));
      send(0, i < 6 && !rx_empty[i] ? 8'hA0 + 8'(i) : 8'h00);
      close;
      if (i < 6 && !rx_empty[i]) want(READ, 11'd1 << i, 0);
      done;
    end
    // Lane masks, one after the other in a message.
    for (i = GO; i <= CLEAR_RX; i = i + 1) begin
      open(i, 0); send(8'b00100101, 0); send(8'b11011010, 0); close;
      want(i, 6'b100101, 0); want(i, 6'b011010, 0); done;
    end
    // Status, over and over, with the overflow flag in the reply to every command byte.
    rx_overflow = 6'b100001;
    open(STATUS, 0);
    repeat (2) begin send(0, 8'h2A); send(0, 8'h15); send(0, 8'h0C); send(0, 8'h21); end
    close; done;
    open(7, 0); send(8'hFF, 0); send(8'hFF, 0); close; done;
    // A message broken off in the middle of a byte does nothing, and the next one is whole.
    open(PUSH, 2); bits(8'hFF, 5); close; done;
    open(SET, 3); bits(8'hFF, 7); close; done;
    open(GO, 0); send(8'h04, 0); close; want(GO, 6'b000100, 0); done;

    $display("host_port: PASS (every command, all lanes, 24 runs of registers, broken-off messages)");
    $finish;
  end
endmodule
