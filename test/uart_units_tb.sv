// The units wired by hand into a UART, sending and receiving at once.
// Every constant and connection below is what the host will load one day.
//
// Send is compared with uart_tx.sv on every clock. Receive is fed by a separate
// sender whose clock is 3% fast, exact or 3% slow.
`default_nettype none
`timescale 1ns / 1ps

module uart_units_tb;
  localparam integer BIT = 520;  // 60 MHz / 115200

  reg clk = 0, rst_n = 0;
  always #5 clk = ~clk;

  // ---- send ----
  reg load = 0;
  reg [7:0] tx_byte = 0;
  wire t_tick, t_done, t_bit, tx_wire, tx_oe;
  cnt t_a (.clk, .rst_n, .period(16'd519), .start_value(16'd0), .start(load), .en(1'b1), .tick(t_tick));
  cnt t_b (.clk, .rst_n, .period(16'd9), .start_value(16'd0), .start(load), .en(t_tick), .tick(t_done));
  shr t_s (.clk, .rst_n, .empty(1'b0), .lsb_first(1'b1), .start_bit(1'b1), .load, .shift(t_tick), .din(1'b1),
           .data_in(tx_byte), .dout(t_bit), .data_out());
  pin t_p (.clk, .rst_n, .open_drain(1'b0), .out(t_bit), .oe(1'b1), .level(), .rise(), .fall(),
           .pad_in(1'b1), .pad_out(tx_wire), .pad_oe(tx_oe));

  // ---- receive ----
  reg rx_wire = 1;
  wire level, fall, busy, start, r_tick, r_done, save;
  wire [7:0] rx_byte;
  pin  r_p (.clk, .rst_n, .open_drain(1'b0), .out(1'b1), .oe(1'b0), .level, .rise(), .fall,
            .pad_in(rx_wire), .pad_out(), .pad_oe());
  glue g_busy  (.clk, .rst_n, .lut(16'h000E), .in({1'b0, r_done, fall, busy}), .y(busy));  // (busy|fall)&!done
  glue g_start (.clk, .rst_n, .lut(16'h0002), .in({2'b0, busy, fall}), .y(start));         // fall&!busy
  glue g_save  (.clk, .rst_n, .lut(16'h0002), .in({3'b0, r_done}), .y(save));              // done, 1 clock later
  cnt  r_a (.clk, .rst_n, .period(16'd519), .start_value(16'd260), .start, .en(busy), .tick(r_tick));
  cnt  r_b (.clk, .rst_n, .period(16'd8), .start_value(16'd0), .start, .en(r_tick), .tick(r_done));
  shr  r_s (.clk, .rst_n, .empty(1'b0), .lsb_first(1'b1), .start_bit(1'b0), .load(1'b0), .shift(r_tick), .din(level),
            .data_in(8'h00), .dout(), .data_out(rx_byte));

  // The same busy from the FSM unit with two rows, checked against the GLUE.
  //   0 Idle: wait for in[0] = fall, go to 1, output 0
  //   1 Busy: wait for in[1] = done, go to 0, output 1
  wire [3:0] f_out;
  // The table is loaded during the four clocks of reset: one row per clock, then run.
  reg [1:0] f_n = 0;
  always @(posedge clk) if (!f_n[1]) f_n <= f_n + 1'b1;
  fsm_ram f (.clk, .rst_n, .run(f_n[1]), .load(!f_n[1]), .load_addr({5'b0, f_n[0]}),
             .load_row(f_n[0] ? {3'd1, 3'd1, 6'd0, 4'd1} : {3'd0, 3'd0, 6'd1, 4'd0}),
             .in({6'b0, r_done, fall}), .out(f_out));
  always @(negedge clk)
    if (rst_n && f_out[0] !== busy) $fatal(1, "fsm busy=%b, glue busy=%b", f_out[0], busy);

  // ---- checks: send ----
  wire ref_tx, ref_busy;
  reg ref_tx_q = 1;  // our pin adds one register
  uart_tx #(.CYCLES_PER_BIT(BIT)) ref_i (.clk, .clear(!rst_n), .data(tx_byte), .data_valid(load),
                                         .tx(ref_tx), .busy(ref_busy));
  always @(posedge clk) ref_tx_q <= ref_tx;
  always @(negedge clk)
    if (rst_n && tx_wire !== ref_tx_q) $fatal(1, "send: byte %h wire=%b want %b", tx_byte, tx_wire, ref_tx_q);

  integer sent = 0, t;
  reg send_ok = 0;
  initial begin
    wait (rst_n);
    for (t = 0; t < 256; t = t + 1) begin
      repeat (1 + $urandom_range(0, 700)) @(negedge clk);  // any phase of the timer
      tx_byte = t[7:0]; load = 1;
      @(negedge clk) load = 0;
      while (!t_done) @(negedge clk);
      @(negedge clk);
      if (ref_busy) $fatal(1, "send: done too early");
      sent = sent + 1;
    end
    send_ok = 1;
  end

  // ---- checks: receive ----
  integer got = 0, r, b, len;
  always @(negedge clk)
    if (save) begin
      if (rx_byte !== got[7:0]) $fatal(1, "receive: got %h want %h", rx_byte, got[7:0]);
      got = got + 1;
    end

  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    repeat (3000) @(negedge clk);  // a long idle must not upset the counters
    for (r = 0; r < 256; r = r + 1) begin
      len = r % 3 == 0 ? 504 : r % 3 == 1 ? 520 : 536;
      rx_wire = 0;
      repeat (len) @(negedge clk);
      for (b = 0; b < 8; b = b + 1) begin
        rx_wire = r[b];
        repeat (len) @(negedge clk);
      end
      rx_wire = 1;
      repeat (len) @(negedge clk);
      if (got != r + 1) $fatal(1, "receive: %0d bytes after %0d frames", got, r + 1);
      if (r[0]) repeat ($urandom_range(0, 900)) @(negedge clk);  // others back to back
    end
    wait (send_ok);
    if (got != 256 || sent != 256) $fatal(1, "got=%0d sent=%0d", got, sent);
    $display("uart from units: PASS (%0d sent, %0d received)", sent, got);
    $finish;
  end
endmodule
