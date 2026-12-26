// What src/fsm_ram.sv promises, with the kit's model of the memory block, for every table, every order
// of its inputs and any length of time:
//   - While run is 0, out is 0 and load writes a row. While run is 1, load changes nothing.
//   - In the first clock of a run out is 0. In the second the FSM is in row 0.
//   - In a row, out is that row's out. The FSM stays until the input named by wait_sel is high; then
//     it goes to target if the input named by check_sel is high, otherwise to the next row, and 0
//     comes after 63.
//   - The table is kept over a stop, a new start and a reset.
// Shown for one row, which is left open, so it holds for each. A row that was never written may hold
// anything.

`default_nettype none

module fsm_ram_formal (
    input wire        clk,
    input wire        rst_n,
    input wire        run,
    input wire        load,
    input wire [ 5:0] load_addr,
    input wire [15:0] load_row,
    input wire [ 7:0] in
);

  wire [3:0] out;

  fsm_ram dut (
      .clk(clk), .rst_n(rst_n), .run(run), .load(load), .load_addr(load_addr), .load_row(load_row),
      .in(in), .out(out)
  );

  reg ready = 0;
  always @(posedge clk) ready <= 1;
  always @(*) assume (ready || !rst_n);

  // The row looked at, and what the host last wrote there.
  (* anyconst *) reg [5:0] place;
  reg [15:0] row;
  reg written = 0;
  always @(posedge clk)
    if (!run && load && load_addr == place) begin
      row <= load_row;
      written <= 1;
    end
  wire [2:0] wait_sel = row[15:13], check_sel = row[12:10];

  // The unit's own signals, joined by name when the design is flattened.
  (* hierconn *) wire [5:0] \dut.next ;
  (* hierconn *) wire [5:0] \dut.addr ;
  (* hierconn *) wire \dut.live ;
  (* hierconn *) wire [15:0] \dut.row ;

  // Where the FSM is. From the row looked at it goes where the promise says, from another row (which is
  // the row looked at in another proof) where the unit goes.
  reg [5:0] state;
  reg started;
  wire here = started && state == place && written;
  always @(posedge clk)
    if (!rst_n || !run) started <= 0;
    else begin
      started <= 1;
      if (!started)            state <= 0;
      else if (!here)          state <= \dut.next ;
      else if (!in[wait_sel])  state <= place;
      else if (in[check_sel])  state <= row[9:4];
      else                     state <= place == 63 ? 0 : place + 1;
    end

  // Every row of the memory by name, made in units.sby: rows[16*i+:16] is row i.
  `include "rows.svh"

  always @(*)
    if (ready) begin
      if (!run || !started) assert (out == 0);
      if (run && here) assert (out == row[3:0]);
      if (started) assert (\dut.addr == state);

      // Ties for the induction, proven as well.
      assert (\dut.live == started);
      if (written) assert (rows[16*place+:16] == row);
      if (started) assert (\dut.row == rows[16*state+:16]);
    end

  always @(posedge clk)
    if (ready && rst_n) begin
      cover (run && here && place == 3 && out == 4'hA);
      cover (run && here && load && load_addr == place && load_row != row);
      cover (run && here && $past(run && here) && place == 5);
    end

endmodule
