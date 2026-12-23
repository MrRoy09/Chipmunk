// FSM whose table lives in a kit memory block: steps through 64 rows loaded by the host.
//
// A row is 16 bits and says what to do in that state:
//   {wait_sel[2:0], check_sel[2:0], target[5:0], out[3:0]}
// Stay until in[wait_sel] is high, then go to target if in[check_sel] is high, otherwise to
// the next row (63 is followed by 0). out is driven for as long as the state lasts.
// A row that must not branch names the same input twice. A row that must not wait names an
// input the fabric ties high.
//
// The block reads on the clock edge and shows the row after it, so its address pins get the
// state being entered. addr is this module's own copy of that address.
//
// run = 0: out is low, the block belongs to the host, and load writes load_row to row load_addr.
// run = 1: the FSM starts at row 0 and load is ignored. The block is not cleared at reset, so
// out stays low for the first clock too, until row 0 has been read.

`default_nettype none

module fsm_ram (
    input  wire        clk,
    input  wire        rst_n,      // synchronous, active low
    input  wire        run,
    input  wire        load,
    input  wire [ 5:0] load_addr,
    input  wire [15:0] load_row,
    input  wire [ 7:0] in,
    output wire [ 3:0] out
);

  reg  [ 5:0] addr;
  reg         live;  // the block's output is row addr

  wire [15:0] row;
  wire [ 2:0] wait_sel, check_sel;
  wire [ 5:0] target;
  wire [ 3:0] row_out;
  assign {wait_sel, check_sel, target, row_out} = row;

  wire [5:0] next = !live          ? 6'd0 :
                    !in[wait_sel]  ? addr :
                    in[check_sel]  ? target : addr + 6'd1;

  always_ff @(posedge clk) begin
    if (!rst_n || !run) begin
      addr <= '0;
      live <= 1'b0;
    end else begin
      addr <= next;
      live <= 1'b1;
    end
  end

  assign out = run && live ? row_out : 4'b0;

  RM_IHPSG13_1P_64x16_c2 ram (
      .A_CLK (clk),
      .A_MEN (run || load),
      .A_WEN (!run && load),
      .A_REN (run),
      .A_ADDR(run ? next : load_addr),
      .A_DIN (load_row),
      .A_DLY (1'b1),  // the kit's model stops the simulation unless this is high
      .A_DOUT(row)
  );

endmodule
