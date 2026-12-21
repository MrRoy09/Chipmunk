// Every select value of every unit input, checked against host/chipmunk.py.
// All unit outputs are forced, so exactly one signal (or all but one) is high.
`default_nettype none
`timescale 1ns / 1ps

module crossbar_tb;
  reg clk = 0, rst_n = 0, cfg_we = 0;
  reg [8:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  reg [73:0] v = 0;
  always #5 clk = ~clk;

  fabric dut (.clk, .rst_n, .cfg_we, .cfg_addr, .cfg_data, .go(v[71:68]), .tx_data(8'h00), .tx_push(4'h0),
              .tx_clear(4'h0), .tx_empty(), .tx_full(), .rx_data(), .rx_pop(4'h0), .rx_clear(4'h0),
              .rx_empty(), .rx_full(), .pad_in(8'h00), .pad_out(), .pad_oe());

  wire [131:0] got;
  for (genvar i = 0; i < 8; i++) begin : g8
    assign got[i]    = dut.g_cnt[i].u.start;
    assign got[8+i]  = dut.g_cnt[i].u.en;
    assign got[32+i] = dut.g_pin[i].u.out;
    assign got[40+i] = dut.g_pin[i].u.oe;
  end
  for (genvar i = 0; i < 4; i++) begin : g4
    assign got[16+i] = dut.g_shr[i].u.load;
    assign got[20+i] = dut.g_shr[i].u.shift;
    assign got[24+i] = dut.g_shr[i].u.din;
    assign got[28+i] = dut.g_shr[i].rx.push;
  end
  assign got[55:48] = dut.g_fsm[0].u.in;
  assign got[63:56] = dut.g_fsm[1].u.in;
  for (genvar i = 0; i < 16; i++) begin : g16
    assign got[64+4*i+:4] = dut.g_glue[i].u.in;
  end

  assign got[131:128] = {dut.u_crc.din, dut.u_crc.send, dut.u_crc.en, dut.u_crc.clear};

  task drive(input [73:0] value);
    begin
      v = value;
      force dut.tick = v[7:0];
      force dut.dout = v[11:8];
      force dut.y = v[27:12];
      force dut.fsm_out = v[35:28];
      force dut.level = v[43:36];
      force dut.rise = v[51:44];
      force dut.fall = v[59:52];
      force dut.tx_empty = v[63:60];
      force dut.rx_full = v[67:64];
      force dut.crc_out = v[72];
      force dut.crc_zero = v[73];
      #1;
    end
  endtask

  reg [1023:0] path;
  reg [7:0] n, sel, want;
  reg [8:0] addr;
  integer fd, cases = 0, wired = 0;
  initial begin
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    repeat (2) @(negedge clk);
    rst_n = 1;
    while ($fscanf(fd, "%h %h %h %h\n", n, addr, sel, want) == 4) begin
      cfg_addr = addr; cfg_data = sel; cfg_we = 1;
      @(negedge clk) cfg_we = 0;
      if (want < 74) begin
        wired = wired + 1;
        drive(74'd1 << want);
        if (got[n] !== 1'b1) $fatal(1, "input %0d select %0d: signal %0d does not arrive", n, sel, want);
        drive(~(74'd1 << want));
        if (got[n] !== 1'b0) $fatal(1, "input %0d select %0d: something other than signal %0d arrives", n, sel, want);
      end else begin
        drive({74{want == 8'hFF}});
        if (got[n] !== (want == 8'hFE)) $fatal(1, "input %0d select %0d: got %b, want constant %b", n, sel, got[n], want == 8'hFE);
      end
      cases = cases + 1;
    end
    if (cases != 132 * 64) $fatal(1, "only %0d cases", cases);
    $display("crossbar: PASS (all %0d select values, %0d real connections)", cases, wired);
    $finish;
  end
endmodule
