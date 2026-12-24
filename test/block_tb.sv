// The block: every select value of every unit input, then run, start-up, FIFOs and an FSM.
`default_nettype none
`timescale 1ns / 1ps

module block_tb;
  localparam int N = 6 + 6 + 8 + 48 + 16 + 6 + 3 + 3 + 4;  // inputs that choose a signal
  reg clk = 0, rst_n = 0, run = 0, cfg_we = 0;
  reg [7:0] cfg_addr = 0, cfg_data = 0;
  reg [1:0] row_we = 0, go = 0, tx_push = 0, tx_clear = 0, rx_pop = 0, rx_clear = 0;
  reg [5:0] row_addr = 0, cross_in = 0;
  reg [15:0] row = 0, tx_data = 0;
  reg crc_out = 0, crc_zero = 0;
  reg [2:0] pin_in = 3'b111;
  reg [1:0] in_pad = 2'b11;
  wire [1:0] link, tx_empty, tx_full, rx_empty, rx_full, rx_overflow;
  wire [5:0] link_from;
  wire [15:0] rx_data;
  wire [2:0] cross_out, pin_out, pin_oe, out_pad;
  reg [23:0] crc_sel = 0;
  wire [3:0] crc_in;
  always #5 clk = ~clk;

  block dut (.*);

  wire [N-1:0] got;
  for (genvar i = 0; i < 6; i++) begin : gc
    assign got[i] = dut.g_cnt[i].u.start;
    assign got[6+i] = dut.g_cnt[i].u.en;
  end
  for (genvar i = 0; i < 2; i++) begin : gs
    assign got[12+i] = dut.g_shr[i].u.load;
    assign got[14+i] = dut.g_shr[i].u.shift;
    assign got[16+i] = dut.g_shr[i].u.din;
    assign got[18+i] = dut.g_shr[i].rx.push;
    assign got[68+8*i+:8] = dut.g_fsm[i].g_have.u.in;
  end
  for (genvar i = 0; i < 12; i++) begin : gg
    assign got[20+4*i+:4] = dut.g_glue[i].u.in;
  end
  for (genvar i = 0; i < 3; i++) begin : gp
    assign got[84+i] = dut.g_pin[i].g_have.u.out;
    assign got[87+i] = dut.g_pin[i].g_have.u.oe;
    assign got[90+i] = dut.g_out[i].out;
    assign got[93+i] = dut.g_cross[i].in;
  end

  assign got[99:96] = crc_in;

  // Put v on the signals, by select number. 0 and 1 are constants.
  task drive(input [63:0] v);
    begin
      force dut.y = v[13:2];
      force dut.tick_even = {v[18], v[16], v[14]};
      force dut.tick_odd = {v[19], v[17], v[15]};
      go = v[21:20];
      force dut.rise = v[27:22];
      force dut.fall = v[33:28];
      force dut.level = v[39:34];
      force dut.fsm_out = v[47:40];
      force dut.dout = v[49:48];
      force dut.tx_empty = v[51:50];
      force dut.rx_full = v[53:52];
      crc_out = v[54]; crc_zero = v[55];
      force dut.match = v[57:56];
      cross_in = v[63:58];
      #1;
    end
  endtask
  task let_go;
    begin
      release dut.y; release dut.tick_even; release dut.tick_odd; release dut.rise; release dut.fall;
      release dut.level; release dut.fsm_out; release dut.dout; release dut.tx_empty; release dut.rx_full;
      release dut.match;
      go = 0; crc_out = 0; crc_zero = 0; cross_in = 0;
    end
  endtask

  task set(input [7:0] a, input [7:0] v);
    begin cfg_addr = a; cfg_data = v; cfg_we = 1; @(negedge clk) cfg_we = 0; end
  endtask
  task reset;
    begin rst_n = 0; run = 0; repeat (4) @(negedge clk); rst_n = 1; @(negedge clk); end
  endtask
  task push(input [7:0] v);
    begin tx_data = {2{v}}; tx_push = 2'b01; @(negedge clk) tx_push = 0; end
  endtask
  task pulse_go;
    begin go = 2'b01; @(negedge clk) go = 0; end
  endtask
  task ok(input good, input [8*40-1:0] what);
    if (good !== 1'b1) $fatal(1, "%0s", what);
  endtask

  reg [1023:0] path;
  reg [7:0] n, addr, sel, want;
  integer fd, i, cases = 0, wired = 0;
  initial begin
    // ---- the wiring ----
    if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
    fd = $fopen(path, "r");
    reset;
    run = 1;
    while ($fscanf(fd, "%h %h %h %h\n", n, addr, sel, want) == 4) begin
      // The CRC's selects are not registers of the block: ff here.
      if (addr == 8'hFF) crc_sel = 24'(sel[5:0]) << (6 * (n - 96)); else set(addr, sel);
      if (want == 8'hFF || want < 2) begin
        drive({64{1'b1}});
        ok(got[n] === (want == 1), "a constant is wrong");
        drive(64'h0);
        ok(got[n] === (want == 1), "a constant is wrong");
      end else begin
        drive(64'h1 << want);
        if (got[n] !== 1'b1) $fatal(1, "input %0d select %0d: signal %0d does not arrive", n, sel, want);
        drive(~(64'h1 << want));
        if (got[n] !== 1'b0) $fatal(1, "input %0d select %0d: another signal than %0d arrives", n, sel, want);
        wired = wired + 1;
      end
      cases = cases + 1;
    end
    ok(cases == N * 64, "not every case was tried");
    let_go;

    // ---- stopped: settings and FIFOs work, nothing else moves ----
    reset;
    pin_in = 3'b110;                       // pin 0 is low before the start
    set(8'h31, 20);                        // SHR 0 loads on go 0
    set(8'h40, 8'hFF); set(8'h41, 8'hFF);  // GLUE 0 is always 1
    set(8'hB1, 1); set(8'hB2, 1);          // PIN 0 drives a 1
    set(8'hC0, 1);                         // OUT 0 is 1
    set(8'hC8, 2);                         // CROSS 0 carries GLUE 0
    // GLUE 1 remembers any falling edge of pin 0 (signal 28, first on input 0) and itself
    // (signal 3, on inputs 3 and 0): y = a | d
    set(8'h48, 8'hAA); set(8'h49, 8'hFF);
    set(8'h4A, 14); set(8'h4D, 1);
    set(8'h05, 1); set(8'h34, 14);         // CNT 0 ticks on every clock, even in reset; it pushes RX FIFO 0
    push(8'h5A);
    pulse_go;
    repeat (4) @(negedge clk);
    ok(!tx_empty[0], "go took a byte while stopped");
    ok(dut.tick[0] && rx_empty[0], "a byte was stored while stopped");
    set(8'h34, 0); set(8'h05, 0);
    ok(dut.y === 0, "a GLUE moved while stopped");
    ok(pin_oe === 0 && out_pad === 0 && cross_out === 0, "a pin or CROSS was driven while stopped");
    ok(dut.level[0] === 1'b0, "the synchroniser stood still");

    // ---- the start ----
    run = 1;
    repeat (4) @(negedge clk);
    ok(dut.y[0] && pin_oe[0] && pin_out[0] && out_pad[0] && cross_out[0], "did not start");
    ok(!dut.y[1], "a low wire looked like a falling edge");
    pin_in[0] = 1; repeat (4) @(negedge clk);
    pin_in[0] = 0; repeat (5) @(negedge clk);
    ok(dut.y[1], "a falling edge was missed");
    pulse_go;
    ok(dut.g_shr[0].u.bits === 8'h5A && tx_empty[0], "the byte was not loaded");
    pulse_go;
    ok(dut.g_shr[0].u.bits === 8'hFF, "an empty FIFO did not give 1s");

    // ---- RX overflow ----
    set(8'h34, 2);                         // push on every clock
    set(8'h34, 0);
    ok(!rx_empty[0] && !rx_overflow[0], "overflow too early");
    set(8'h34, 2);
    repeat (8) @(negedge clk);
    ok(rx_full[0] && rx_overflow === 2'b01, "no overflow flag");
    set(8'h34, 0);
    rx_pop = 1; @(negedge clk) rx_pop = 0;
    ok(!rx_full[0] && rx_overflow[0], "the flag did not stay");
    rx_clear = 1; @(negedge clk) rx_clear = 0;
    ok(rx_empty[0] && !rx_overflow[0], "clear left the flag");

    // ---- stop: units reset, settings and FIFOs stay ----
    push(8'h33);
    run = 0;
    @(negedge clk);                        // all of it on the first clock
    ok(dut.y === 0 && pin_oe === 0 && out_pad === 0 && cross_out === 0, "did not stop");
    ok(!tx_empty[0], "stopping dropped a byte");
    run = 1;
    repeat (3) @(negedge clk);
    ok(dut.y[0] && pin_oe[0], "did not start again");

    // ---- an FSM: wait for go 1, then to row 5; the registers of FSM 1 ----
    run = 0;
    set(8'hA8 + 5, 21);                    // go 1 is signal 21, on inputs 5, 6 and 0
    row_addr = 0; row = {3'd5, 3'd5, 6'd5, 4'b0011}; row_we = 2'b10; @(negedge clk);
    row_addr = 5; row = {3'd0, 3'd0, 6'd0, 4'b1100}; @(negedge clk) row_we = 0;
    run = 1;
    repeat (3) @(negedge clk);
    ok(dut.s[47:44] === 4'b0011, "FSM row 0");
    go = 2'b10; @(negedge clk) go = 0;
    ok(dut.s[47:44] === 4'b1100, "FSM row 5");

    $display("block: PASS (%0d select values, %0d real connections; run, start, FIFOs, FSM)", cases, wired);
    $finish;
  end
endmodule
