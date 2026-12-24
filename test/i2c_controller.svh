// A 400 kHz I2C controller for benches with scl, sda and bus, and the target's SDA on PIN 2:
// it may only pull low, and only move SDA soon after SCL fell.
  assign bus = sda && !(pad_oe[2] && !pad_out[2]);
  always @(posedge clk) if (pad_oe[2] && pad_out[2]) $fatal(1, "drove a 1");
  realtime fell = 0;
  always @(negedge scl) fell = $realtime;
  always @(pad_oe[2]) if (rst_n && $time > 20000 && scl) $fatal(1, "changed SDA while SCL was high");
  always @(pad_oe[2]) if (rst_n && $time > 20000 && $realtime - fell > 900) $fatal(1, "%0.0f ns after SCL fell", $realtime - fell);

  task start; begin sda = 1; #700 scl = 1; #700 sda = 0; #700 scl = 0; #100; end endtask
  task stop; begin sda = 0; #1200 scl = 1; #700 sda = 1; #1300; end endtask
  task clock(input d, output q);
    begin sda = d; #1200 scl = 1; #600 q = bus; #100 scl = 0; #600; end
  endtask
  reg x;
  task put(input [7:0] v, output acked);
    integer i;
    begin for (i = 7; i >= 0; i = i - 1) clock(v[i], x); clock(1, x); acked = !x; end
  endtask
  task get(input more, output [7:0] v);
    integer i;
    begin for (i = 7; i >= 0; i = i - 1) begin clock(1, x); v[i] = x; end clock(!more, x); end
  endtask
