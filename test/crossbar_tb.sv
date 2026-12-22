// Every select value of every unit input, checked against host/chipmunk.py.
// All unit outputs are forced, so exactly one signal (or all but one) is high.
`default_nettype none
`timescale 1ns / 1ps

module crossbar_tb;
  localparam int N = 194, V = 106;  // inputs, signals
  reg clk = 0, rst_n = 0, cfg_we = 0;
  reg [9:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0;
  reg [V-1:0] v = 0;
  always #5 clk = ~clk;

  fabric dut (.clk, .rst_n, .cfg_we, .cfg_addr, .cfg_data, .go(v[95:92]), .tx_data(8'h00), .tx_push(4'h0),
              .tx_clear(4'h0), .tx_empty(), .tx_full(), .rx_data(), .rx_pop(4'h0), .rx_clear(4'h0),
              .rx_empty(), .rx_full(), .pad_in(8'h00), .pad_out(), .pad_oe(), .only_out(), .only_in(4'h0));

  wire [N-1:0] got;
  for (genvar i = 0; i < 12; i++) begin : g12
    assign got[i]    = dut.g_cnt[i].u.start;
    assign got[12+i] = dut.g_cnt[i].u.en;
  end
  for (genvar i = 0; i < 4; i++) begin : g4
    assign got[24+i] = dut.g_shr[i].u.load;
    assign got[28+i] = dut.g_shr[i].u.shift;
    assign got[32+i] = dut.g_shr[i].u.din;
    assign got[36+i] = dut.g_shr[i].rx.push;
  end
  for (genvar i = 0; i < 8; i++) begin : g8
    assign got[40+i] = dut.g_pin[i].u.out;
    assign got[48+i] = dut.g_pin[i].u.oe;
  end
  for (genvar i = 0; i < 6; i++) begin : g6
    assign got[56+i] = dut.g_out[i].out;
  end
  assign got[69:62] = dut.g_fsm[0].u.in;
  assign got[77:70] = dut.g_fsm[1].u.in;
  assign got[85:78] = dut.g_small[0].u.in;
  assign got[93:86] = dut.g_small[1].u.in;
  for (genvar i = 0; i < 24; i++) begin : g24
    assign got[94+4*i+:4] = dut.g_glue[i].u.in;
  end
  assign got[193:190] = {dut.u_crc.din, dut.u_crc.send, dut.u_crc.en, dut.u_crc.clear};

  task drive(input [V-1:0] value);
    begin
      v = value;
      force dut.tick = v[11:0];
      force dut.dout = v[15:12];
      force dut.y = v[39:16];
      force dut.fsm_out = v[47:40];
      force dut.level = v[59:48];
      force dut.rise = v[71:60];
      force dut.fall = v[83:72];
      force dut.tx_empty = v[87:84];
      force dut.rx_full = v[91:88];
      force dut.crc_out = v[96];
      force dut.crc_zero = v[97];
      force dut.small_out = v[105:98];
      #1;
    end
  endtask

  reg [1023:0] path;
  reg [7:0] n, sel, want;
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
