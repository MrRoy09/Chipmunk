// The chip as AC'97 controller. The codec here gives the clock, keeps register 02 and answers a
// read in the next frame, as a real one does.
`default_nettype none
`timescale 1ns / 1ps
`define WATCH {3'b111, ins[1], ins[0], pads[2:0]}

module ac97_tb;
  `include "wires.svh"
  localparam realtime BIT = 81.380;  // 12.288 MHz
  wire sync = pads[0], sdo = pads[1];
  always #(BIT / 2) ins[0] = ~ins[0];

  // ---- the codec ----
  reg [255:0] heard, last, reply = 256'b1 << 255;  // codec ready
  reg [15:0] register02 = 16'h1234;
  reg [2:0] syncs = 0;
  integer place = -1, frames = 0, valid = 0;
  initial begin ext[2] = 0; ext_oe[2] = 1; end  // the resistor on RESET#
  always @(negedge ins[0]) if (!pads[2]) begin
    syncs = 0; place = -1;
  end else begin
    syncs = {syncs[1:0], sync};
    if (syncs[2:1] == 2'b01) begin  // this bit is the first of a frame
      if (place >= 0 && place != 256) $fatal(1, "a frame of %0d bits", place);
      place = 0;
    end
    if (place >= 0 && place < 256) begin
      heard[255 - place] = sdo;
      place = place + 1;
      if (place == 256) begin  // the answer goes into the next frame
        frames = frames + 1;
        reply = 256'b1 << 255;
        if (heard[255]) begin
          valid = valid + 1; last = heard;
          if (heard[254] && heard[239]) reply = reply | 256'd3 << 253 | 256'(heard[238:232]) << 232 | 256'(register02) << 204;
          if (heard[254] && heard[253] && !heard[239]) register02 = heard[219:204];
          $display("frame %0d from the chip: %h", frames, heard[255:128]);
        end
      end
    end
  end
  always @(posedge ins[0]) #5 ins[1] = syncs[1:0] == 2'b01 ? reply[255] : place >= 1 && place < 256 ? reply[255 - place] : 1'b0;

  // ---- the host ----
  integer fd, n, i, r;
  reg [1023:0] path;
  reg [7:0] b, got[8];
  task one_frame(input integer lane);
    begin
      r = $fscanf(fd, "%h\n", n);
      for (i = 0; i < n; i = i + 1) begin r = $fscanf(fd, "%h\n", b); send(lane, b); end
      pulse_go(1);
    end
  endtask
  initial begin
    setup;
    pulse_go(0);
    if (!$value$plusargs("frames=%s", path)) $fatal(1, "need +frames=file");
    fd = $fopen(path, "r");
    pause(3 * 256 * BIT);
    if (valid != 0) $fatal(1, "a frame nobody asked for");
    one_frame(2);  // write register 02
    pause(2.5 * 256 * BIT);
    if (register02 !== 16'h0808) $fatal(1, "the codec's register is %h", register02);
    for (i = 0; i < 8; i = i + 1) take(1, got[i]);  // the frame after it: the codec has nothing to say
    if ({got[1], got[2], got[3], got[4], got[5], got[6], got[7]} !== 56'h8000_00000_00000)
      $fatal(1, "kept %h %h %h %h %h %h %h", got[1], got[2], got[3], got[4], got[5], got[6], got[7]);
    one_frame(2);  // read it back
    pause(2.5 * 256 * BIT);
    for (i = 0; i < 8; i = i + 1) take(1, got[i]);  // the answer
    if ({got[1], got[2], got[3], got[4], got[5], got[6], got[7]} !== 56'hE000_02000_08080)
      $fatal(1, "answer %h %h %h %h %h %h %h", got[1], got[2], got[3], got[4], got[5], got[6], got[7]);
    if (!rx_empty[1]) $fatal(1, "more was kept than the frame after");
    one_frame(2);  // two samples: 12 bytes, through the second FIFO
    pause(2.5 * 256 * BIT);
    if (valid != 3 || last !== {128'h9800_00000_00000_12345_ABCDE_00000000, 128'b0}) $fatal(1, "sound: %h", last);
    $display("PASS: 3 frames of %0d, a register written and read back", frames);
    $finish;
  end
endmodule
