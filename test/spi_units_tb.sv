// The units wired by hand into an SPI controller (mode 0, b7 first).
//
// The sensor is a separate model that only sees the four wires. It looks at
// MOSI when SCK rises and changes MISO 20 ns after SCK falls; until then MISO
// is x, so reading it at a wrong moment fails the comparison.
//
// CS is computed alongside busy, not from it. One GLUE later and the sensor gets
// a clock less for its first bit, which is too little at 15 MHz.
`default_nettype none
`timescale 1ns / 1ps

module spi_units_tb;
  localparam realtime CLK = 16.667;  // 60 MHz

  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  // ---- what the host would load ----
  reg [15:0] half = 29;  // clocks between SCK edges, minus 1
  reg drive = 0;         // turned on last, once the GLUEs have settled

  // ---- the controller ----
  reg start = 0;
  reg [7:0] tx_byte = 0;
  wire tick, done, sck_i, shift, busy, cs_i, mosi_i, miso_i;
  wire [7:0] rx_byte;
  wire cs_o, sck_o, mosi_o, cs_e, sck_e, mosi_e;

  cnt  a (.clk, .rst_n, .period(half), .start_value(16'd0), .start, .en(busy), .tick);
  cnt  b (.clk, .rst_n, .period(16'd7), .start_value(16'd0), .start, .en(shift), .tick(done));
  glue g_sck   (.clk, .rst_n, .lut(16'h0006), .in({2'b0, tick, sck_i}), .y(sck_i));        // flip on tick
  glue g_shift (.clk, .rst_n, .lut(16'h0008), .in({2'b0, sck_i, tick}), .y(shift));        // tick & SCK
  glue g_busy  (.clk, .rst_n, .lut(16'h000E), .in({1'b0, done, start, busy}), .y(busy));   // (busy|start)&!done
  glue g_cs    (.clk, .rst_n, .lut(16'hFFF1), .in({1'b0, done, start, busy}), .y(cs_i));   // !((busy|start)&!done)
  shr  s (.clk, .rst_n, .empty(1'b0), .lsb_first(1'b0), .start_bit(1'b0), .load(start), .shift, .din(miso_i),
          .data_in(tx_byte), .dout(mosi_i), .data_out(rx_byte));

  tri1 cs;    // pull-up keeps the sensor unselected until we drive
  tri0 sck;
  tri0 mosi;
  wire miso;
  assign cs   = cs_e ? cs_o : 1'bz;
  assign sck  = sck_e ? sck_o : 1'bz;
  assign mosi = mosi_e ? mosi_o : 1'bz;
  pin p_cs   (.clk, .rst_n, .open_drain(1'b0), .out(cs_i), .oe(drive), .level(), .rise(), .fall(),
              .pad_in(cs), .pad_out(cs_o), .pad_oe(cs_e));
  pin p_sck  (.clk, .rst_n, .open_drain(1'b0), .out(sck_i), .oe(drive), .level(), .rise(), .fall(),
              .pad_in(sck), .pad_out(sck_o), .pad_oe(sck_e));
  pin p_mosi (.clk, .rst_n, .open_drain(1'b0), .out(mosi_i), .oe(drive), .level(), .rise(), .fall(),
              .pad_in(mosi), .pad_out(mosi_o), .pad_oe(mosi_e));
  pin p_miso (.clk, .rst_n, .open_drain(1'b0), .out(1'b0), .oe(1'b0), .level(miso_i), .rise(), .fall(),
              .pad_in(miso), .pad_out(), .pad_oe());

  // ---- the sensor ----
  reg [7:0] reply = 0, heard = 0, out = 0;
  reg miso_r = 1'bz;
  integer rises = 0, frames = 0;
  realtime last_edge = 0;
  assign miso = miso_r;

  always @(negedge cs) begin
    if (sck !== 1'b0) $fatal(1, "SCK not low when CS falls");
    rises = 0; out = reply; heard = 8'hxx;
    miso_r = 1'bx;
    #20 miso_r = out[7];
  end
  always @(posedge sck) if (cs === 1'b0) begin
    heard = {heard[6:0], mosi};
    rises = rises + 1;
    if (rises > 1) gap("low");
    last_edge = $realtime;
  end
  always @(negedge sck) if (cs === 1'b0) begin
    gap("high");
    last_edge = $realtime;
    out = {out[6:0], 1'bx};
    miso_r = 1'bx;
    #20 miso_r = out[7];
  end
  always @(posedge cs) if (rst_n) begin
    if (sck !== 1'b0) $fatal(1, "SCK not low when CS rises");
    if (rises != 8) $fatal(1, "sensor saw %0d clocks, want 8", rises);
    frames = frames + 1;
    miso_r = 1'bz;
  end

  task gap(input [8*4-1:0] which);
    if ($realtime - last_edge < (half + 1) * CLK - 0.1 || $realtime - last_edge > (half + 1) * CLK + 0.1)
      $fatal(1, "SCK %0s for %0t, want %0d clocks", which, $realtime - last_edge, half + 1);
  endtask

  integer v, k, want = 0;
  initial begin
    repeat (4) @(negedge clk);
    rst_n = 1;
    repeat (4) @(negedge clk);
    drive = 1;
    repeat (200) @(negedge clk);
    if (frames != 0 || sck !== 1'b0 || cs !== 1'b1) $fatal(1, "not quiet when idle");

    // 1 MHz, 6 MHz, 10 MHz, 15 MHz
    for (k = 0; k < 4; k = k + 1) begin
      half = k == 0 ? 29 : k == 1 ? 4 : k == 2 ? 2 : 1;
      for (v = 0; v < 256; v = v + 1) begin
        tx_byte = v[7:0]; reply = v[7:0] ^ 8'hA6; start = 1;
        @(negedge clk) start = 0;
        want = want + 1;
        repeat (16 * (half + 1) + 12) @(negedge clk);
        if (frames != want) $fatal(1, "half=%0d: %0d transfers, want %0d", half, frames, want);
        if (heard !== tx_byte) $fatal(1, "half=%0d: sensor heard %h, want %h", half, heard, tx_byte);
        if (rx_byte !== reply) $fatal(1, "half=%0d: we read %h, want %h", half, rx_byte, reply);
      end
    end
    $display("spi from units: PASS (256 bytes both ways at 1, 6, 10 and 15 MHz)");
    $finish;
  end
endmodule
