// An STM8's debug port for the chip as SWIM programmer, on pad 0. After the entry sequence it holds the wire low for
// 128 clocks of 8 MHz; then it takes frames, answers each with a 1, and sends the byte of a read.
`default_nettype none
`timescale 1ns / 1ps

module swim_tb;
  `include "wires.svh"
  localparam real CK = 125;  // 8 MHz
  wire line = pads[0];
  realtime fell = 0, rose = 0;
  integer pulses = 0, phase = 0, at = 0, size, field = 0, wrote = 0, acks = 0;
  reg ready = 0, mine = 0, bit_v, reading = 0;
  reg [9:0] sr;
  reg [23:0] address;
  reg [7:0] value, want;
  task put(input v);  // one bit from the target
    begin mine = 1; ext[0] = 0; ext_oe[0] = 1; #((v ? 2 : 20) * CK) ext_oe[0] = 0; #((v ? 20 : 2) * CK) mine = 0; end
  endtask
  task sync;
    begin #20000 mine = 1; ext[0] = 0; ext_oe[0] = 1; #(128 * CK) ext_oe[0] = 0; #100 mine = 0; ready = 1; end
  endtask
  always @(negedge line) if (rst_n && !mine) begin
    if (!ready && pulses > 0 && $realtime - rose > 200000) ;
    fell = $realtime;
  end
  integer i;
  always @(posedge line) if (rst_n && !mine) begin
    rose = $realtime;
    if (!ready) begin
      if (rose - fell > 400000 && rose - fell < 600000) begin if (pulses >= 4) $fatal(1, "a slow pulse late"); pulses = pulses + 1; end
      else if (rose - fell > 200000 && rose - fell < 300000) begin
        if (pulses < 4) $fatal(1, "a fast pulse early");
        pulses = pulses + 1;
        if (pulses == 8) sync;
      end
    end else begin
      bit_v = rose - fell < 11 * CK;
      if (reading) begin  // the programmer says that it got the byte
        if (!bit_v) $fatal(1, "no acknowledge"); reading = 0; field = 0; acks = acks + 1;
      end else begin
        sr = {sr[8:0], bit_v}; at = at + 1;
        size = field == 0 ? 5 : 10;
        if (at == 1 && bit_v) $fatal(1, "start bit");
        if (at == size) begin
          at = 0;
          if (field == 0 ? ^sr[3:0] : ^sr[8:0]) $fatal(1, "parity");
          value = field == 0 ? sr[3:1] : sr[8:1];
          #((bit_v ? 20 : 2) * CK) put(1);
          case (field)
            0: begin if (value != 1 && value != 2) $fatal(1, "command %h", value); want = value; field = 1; end
            1: begin if (value != 1) $fatal(1, "%0d bytes", value); field = 2; end
            2, 3: begin address = {address[15:0], value}; field = field + 1; end
            4: begin
              address = {address[15:0], value};
              if (want == 2) begin if (address !== 24'h007F80) $fatal(1, "address %h", address); field = 5; end
              else begin
                if (address !== 24'h005230) $fatal(1, "address %h", address);
                put(1); for (i = 7; i >= 0; i = i - 1) put(8'hC5 >> i & 1); put(^8'hC5);
                reading = 1;
              end
            end
            default: begin if (value !== 8'hA0) $fatal(1, "wrote %h", value); wrote = wrote + 1; field = 0; end
          endcase
        end
      end
    end
  end
  task done;
    if (wrote != 1 || acks != 1) $fatal(1, "%0d writes, %0d reads", wrote, acks);
  endtask
  `include "lanes_host.svh"
endmodule
