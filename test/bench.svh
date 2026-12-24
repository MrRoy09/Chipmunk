// What the fabric testbenches share: clock, the fabric, and a host that fills and empties it.
// The including module has a wire [7:0] pads, what the PINs hear, and may define INS, the
// same for the INs.
`ifndef INS
  `define INS 5'h1F
`endif
  localparam realtime CLK = 16.667;
  reg clk = 0, rst_n = 0;
  always #(CLK / 2) clk = ~clk;

  reg cfg_we = 0;
  reg [10:0] cfg_addr = 0;
  reg [7:0] cfg_data = 0, tx_data = 0;
  reg [5:0] go = 0, tx_push = 0, tx_clear = 0, rx_pop = 0, rx_clear = 0;
  wire [5:0] tx_empty, tx_full, rx_empty, rx_full;
  wire [47:0] rx_data;
  wire [7:0] pad_out, pad_oe;
  fabric dut (.*, .rx_overflow(), .only_in(`INS), .only_out(), .pad_in(pads));

  task set(input [10:0] a, input [7:0] b);
    begin @(negedge clk) cfg_addr = a; cfg_data = b; cfg_we = 1; @(negedge clk) cfg_we = 0; end
  endtask
  task setup;
    reg [18:0] word;
    reg [1023:0] path;
    integer fd;
    begin
      repeat (4) @(negedge clk);
      rst_n = 1;
      if (!$value$plusargs("cfg=%s", path)) $fatal(1, "need +cfg=file");
      fd = $fopen(path, "r");
      if (fd == 0) $fatal(1, "cannot open config");
      while ($fscanf(fd, "%h\n", word) == 1) begin
        set(word[18:8], word[7:0]);
        repeat (32) @(negedge clk);  // a byte takes the host at least this long
      end
    end
  endtask
  task send(input integer lane, input [7:0] v);
    begin
      while (tx_full[lane]) @(negedge clk);
      tx_data = v; tx_push = 6'd1 << lane;
      @(negedge clk) tx_push = 0;
    end
  endtask
  task pulse_go(input integer lane);
    begin go = 6'd1 << lane; @(negedge clk) go = 0; end
  endtask
  task take(input integer lane, output [7:0] v);
    begin
      if (rx_empty[lane]) $fatal(1, "a byte did not come");
      v = rx_data[8*lane+:8];
      rx_pop = 6'd1 << lane; @(negedge clk) rx_pop = 0;
    end
  endtask
