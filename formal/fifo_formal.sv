// What src/fifo.sv promises, for every order of push, pop, clear and reset, for any length of time:
//   - empty and full say exactly when it holds 0 and DEPTH bytes;
//   - a push while full and a pop while empty change nothing;
//   - each byte taken comes out unchanged and in its turn.
// The third is shown by following one byte. Which one is left open, so it holds for all of them.

`default_nettype none

module fifo_formal (
    input wire       clk,
    input wire       rst_n,
    input wire       clear,
    input wire       push,
    input wire [7:0] data_in,
    input wire       pop,
    input wire       follow  // follow the byte taken in this clock
);

  localparam int DEPTH = 8;  // as on the chip

  wire [7:0] data_out;
  wire empty, full;

  fifo dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .push(push), .data_in(data_in),
      .pop(pop), .data_out(data_out), .empty(empty), .full(full)
  );

  // The registers start with any value; the first clock is a reset, later ones may come at any time.
  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  // The model: how many bytes are held, and how many are ahead of the one followed.
  reg [7:0] held, ahead, value;
  reg following;
  wire takes = push && held < DEPTH;
  wire gives = pop && held > 0;

  always @(posedge clk)
    if (!rst_n || clear) begin
      held <= 0;
      following <= 0;
    end else begin
      held <= held + takes - gives;
      if (following && gives) begin
        ahead <= ahead - 1;
        following <= ahead != 0;
      end else if (!following && follow && takes) begin
        following <= 1;
        ahead <= held - gives;
        value <= data_in;
      end
    end

  // The unit's own registers, joined by name when the design is flattened. Only for the induction.
  (* hierconn *) wire [3:0] \dut.wr ;
  (* hierconn *) wire [3:0] \dut.rd ;
  (* hierconn *) wire [7:0] \dut.mem[0] ;
  (* hierconn *) wire [7:0] \dut.mem[1] ;
  (* hierconn *) wire [7:0] \dut.mem[2] ;
  (* hierconn *) wire [7:0] \dut.mem[3] ;
  (* hierconn *) wire [7:0] \dut.mem[4] ;
  (* hierconn *) wire [7:0] \dut.mem[5] ;
  (* hierconn *) wire [7:0] \dut.mem[6] ;
  (* hierconn *) wire [7:0] \dut.mem[7] ;
  wire [63:0] mem = {\dut.mem[7] , \dut.mem[6] , \dut.mem[5] , \dut.mem[4] ,
                     \dut.mem[3] , \dut.mem[2] , \dut.mem[1] , \dut.mem[0] };
  wire [2:0] place = \dut.rd + ahead;

  always @(*)
    if (ready) begin
      assert (empty == (held == 0));
      assert (full == (held == DEPTH));
      if (following && ahead == 0) assert (data_out == value);

      // Ties for the induction, proven as well.
      assert (held <= DEPTH && held[3:0] == \dut.wr - \dut.rd );
      if (following) assert (ahead < held && mem[8*place+:8] == value);
    end

  // The proof is not empty: these can all happen.
  always @(posedge clk)
    if (ready && rst_n && !clear) begin
      cover (full && push && pop);
      cover (empty && push && pop);
      cover (following && ahead == 0 && pop && value == 8'hA5 && held == DEPTH);
      cover (following && ahead == DEPTH - 1);
    end

endmodule
