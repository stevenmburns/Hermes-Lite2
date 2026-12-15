// Hold the reported PA current for HOLD_MS after the PA drain supply switches on.
//
// At key-down the MAX11613 current-sense input reads full scale for a few
// milliseconds: the bias LDO switching on (2-4 ms after TX on stock 74.2) or the
// drain-supply inrush with the bias already up (15-22 ms with the bias held on,
// 75.22 and later). Apps read that as a 4095 PA current. While the hold runs,
// cur_out keeps the value from before key-down. Forward and reverse power are
// not held: RF can start within a few ms when the host's TX latency is short.

module pa_cur_hold #(
  parameter HOLD_MS = 30
) (
  input               clk,
  input               msec_pulse,   // one clk-wide pulse per millisecond
  input               drain_on,     // pwr_envpa
  input        [11:0] cur_in,
  output logic [11:0] cur_out = 12'h000
);

logic       drain_on_d = 1'b0;
logic [5:0] hold_cnt   = 6'd0;

wire rise = drain_on & ~drain_on_d;

always @(posedge clk) begin
  drain_on_d <= drain_on;
  if (rise)
    hold_cnt <= HOLD_MS[5:0];
  else if (msec_pulse && hold_cnt != 6'd0)
    hold_cnt <= hold_cnt - 6'd1;

  if (!rise && hold_cnt == 6'd0)
    cur_out <= cur_in;
end

endmodule
