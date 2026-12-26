// A target on the LPC bus: port 64 reads 1C, memory at FFFFFFF0 reads EA. LFRAME pad 0, LAD pads 3, 4, 6, 7, LCLK
// wire 8. It takes the wires as LCLK rises and changes its own just after LCLK falls: sigrok's decoder counts a
// nibble twice if a wire changes while the clock is high.
`default_nettype none
`timescale 1ns / 1ps
`define WIRES 16
`define WATCH {7'h7F, dut.only_out[0], pads}

module lpc_tb;
  `include "wires.svh"
  wire lclk = dut.only_out[0], lframe = pads[0];
  wire [3:0] lad = {pads[7], pads[6], pads[4], pads[3]};
  integer at = -1, digits, reads = 0;
  reg [3:0] kind, out;
  reg [31:0] address;
  reg [7:0] value;
  realtime moved = 0;
  always @(lad or lframe) moved = $realtime;
  always @(posedge lclk) if (rst_n) begin
    if ($realtime - moved < 7) $fatal(1, "a wire moved %0.1f ns before LCLK", $realtime - moved);
    if (!lframe) begin if (lad !== 0) $fatal(1, "start %h", lad); at = 0; address = 0; end
    else if (at >= 0) begin
      at = at + 1;
      if (at == 1) begin kind = lad; if (lad !== 0 && lad !== 4) $fatal(1, "cycle type %h", lad); digits = lad == 0 ? 4 : 8; end
      else if (at < 2 + digits) address = {address[27:0], lad};
      else if (at < 4 + digits) begin if (lad !== 4'hF) $fatal(1, "turnaround"); end
      if (at == 1 + digits) begin
        if (address !== (kind == 0 ? 32'h64 : 32'hFFFFFFF0)) $fatal(1, "address %h", address);
        value = kind == 0 ? 8'h1C : 8'hEA;
      end
    end
  end
  always @(negedge lclk) if (rst_n && at >= 0) begin
    out = at == 3 + digits ? 0 : at == 4 + digits ? value[3:0] : at == 5 + digits ? value[7:4] : 4'hF;
    #2 {ext[7], ext[6], ext[4], ext[3]} = out;
    {ext_oe[7], ext_oe[6], ext_oe[4], ext_oe[3]} = {4{at >= 3 + digits && at <= 6 + digits}};
    if (at == 7 + digits) begin at = -1; reads = reads + 1; end
  end
  always @(posedge clk) if (rst_n && |(pad_oe & ext_oe)) $fatal(1, "both drive a wire");
  task done; if (reads != 2) $fatal(1, "%0d reads", reads); endtask
  `include "lanes_host.svh"
endmodule
