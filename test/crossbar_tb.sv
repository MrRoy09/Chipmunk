// Every select value of every unit input, checked against host/chipmunk.py.
// All unit outputs are forced, so exactly one signal (or all but one) is high.
`default_nettype none
`timescale 1ns / 1ps

module crossbar_tb;
  localparam int N = 263, V = 152;  // inputs, signals
  reg clk = 0, rst_n = 0, cfg_we = 0;
  reg [9:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  reg [V-1:0] v = 0;
  always #5 clk = ~clk;

  fabric dut (.clk, .rst_n, .cfg_we, .cfg_addr, .cfg_data, .go(v[120:116]), .tx_data(8'h00), .tx_push(5'h0),
              .tx_clear(5'h0), .tx_empty(), .tx_full(), .rx_data(), .rx_pop(5'h0), .rx_clear(5'h0),
              .rx_empty(), .rx_full(), .pad_in(8'h00), .pad_out(), .pad_oe(), .only_out(), .only_in(4'h0));

  wire [N-1:0] got;
  for (genvar i = 0; i < 16; i++) begin : gc
    assign got[0+i] = dut.g_cnt[i].u.start;
    assign got[16+i] = dut.g_cnt[i].u.en;
  end
  for (genvar i = 0; i < 5; i++) begin : gs
    assign got[32+i] = dut.g_shr[i].u.load;
    assign got[37+i] = dut.g_shr[i].u.shift;
    assign got[42+i] = dut.g_shr[i].u.din;
    assign got[47+i] = dut.g_shr[i].rx.push;
  end
  for (genvar i = 0; i < 10; i++) begin : gp
    assign got[52+i] = dut.g_pin[i].u.out;
    assign got[62+i] = dut.g_pin[i].u.oe;
  end
  for (genvar i = 0; i < 7; i++) begin : go
    assign got[72+i] = dut.g_out[i].out;
  end
  assign got[86:79] = dut.g_fsm[0].u.in;
  assign got[94:87] = dut.g_fsm[1].u.in;
  assign got[102:95] = dut.g_small[0].u.in;
  assign got[110:103] = dut.g_small[1].u.in;
  assign got[118:111] = dut.g_small[2].u.in;
  for (genvar i = 0; i < 32; i++) begin : gg
    assign got[119+4*i+:4] = dut.g_glue[i].u.in;
  end
  assign got[250:247] = {dut.u_crc.din, dut.u_crc.send, dut.u_crc.en, dut.u_crc.clear};
  for (genvar i = 0; i < 12; i++) begin : gx
    assign got[251+i] = dut.g_cross[i].in;
  end

  task drive(input [V-1:0] value);
    begin
      v = value;
      force dut.tick = {2'b0, v[15:0]};
      force dut.dout = {1'b0, v[20:16]};
      force dut.y = {4'b0, v[52:21]};
      force dut.fsm_out = {4'b0, v[60:53]};
      force dut.level = {1'b0, v[75], 2'b0, v[74:61]};
      force dut.rise = {1'b0, v[90], 2'b0, v[89:76]};
      force dut.fall = {1'b0, v[105], 2'b0, v[104:91]};
      force dut.tx_empty = v[110:106];
      force dut.rx_full = v[115:111];
      force dut.crc_out = v[121];
      force dut.crc_zero = v[122];
      force dut.small_out = v[134:123];
      force dut.crossed = v[146:135];
      force dut.match = {1'b0, v[151:147]};
      #1;
    end
  endtask

  reg [1023:0] path;
  reg [8:0] n;
  reg [7:0] sel, want;
  reg [9:0] addr;
  integer fd, cases = 0, wired = 0;
  initial begin
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    repeat (2) @(negedge clk);
    rst_n = 1;
    while ($fscanf(fd, "%h %h %h %h\n", n, addr, sel, want) == 4) begin
      cfg_addr = addr; cfg_data = sel; cfg_we = 1;
      @(negedge clk) cfg_we = 0;
      if (want < V) begin
        wired = wired + 1;
        drive(V'(1) << want);
        if (got[n] !== 1'b1) $fatal(1, "input %0d select %0d: signal %0d does not arrive", n, sel, want);
        drive(~(V'(1) << want));
        if (got[n] !== 1'b0) $fatal(1, "input %0d select %0d: something other than signal %0d arrives", n, sel, want);
      end else begin
        drive({V{want == 8'hFF}});
        if (got[n] !== (want == 8'hFE)) $fatal(1, "input %0d select %0d: got %b, want constant %b", n, sel, got[n], want == 8'hFE);
      end
      cases = cases + 1;
    end
    if (cases != N * 64) $fatal(1, "only %0d cases", cases);
    $display("crossbar: PASS (all %0d select values, %0d real connections)", cases, wired);
    $finish;
  end
endmodule
