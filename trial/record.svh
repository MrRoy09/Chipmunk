// Writes every change of `watch` to the file given as +rec=, for trial/judge.py.
  integer rec_fd;
  reg [1023:0] rec_path;
  initial begin
    if (!$value$plusargs("rec=%s", rec_path)) $fatal(1, "need +rec=file");
    rec_fd = $fopen(rec_path, "w");
    $fdisplay(rec_fd, "0 %b", watch);
  end
  always @(watch) $fdisplay(rec_fd, "%0.3f %b", $realtime, watch);
