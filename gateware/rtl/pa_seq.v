// PA supply sequencing: drain first, bias later, drain hang.
//
// The drain-to-gate feedback caps (B97/B105) couple the drain supply's switch-on step onto the PA gates.
// If the gate bias is already rising when the drain steps, the kick adds to it and the PA conducts
// amps for about a millisecond. So at key-down the drain supply (pwr_envpa) switches on first and the
// gate-bias LDO (pwr_envbias) only after the drain has been up for BIAS_DLY ticks, by which time the
// kick has decayed. At key-up the bias goes off at once and the drain stays on for DRAIN_HANG ticks
// more with the bias off (the PA draws nothing): a re-key inside the hang sees no drain step at all,
// and gets its bias straight away.
//
// tick: one-clock pulse every 0.25 ms (control.v qmsec_pulse). pa_tx_on: transmit with the PA in
// circuit. pa_ok: the PA may be powered at all (PA enabled, not VNA, not over temperature); dropping it
// ends the hang at once.
module pa_seq #(
  parameter BIAS_DLY   = 9,    // ticks the drain must be up before the bias may switch on (2-2.25 ms)
  parameter DRAIN_HANG = 200   // ticks the drain stays on after key-up (50 ms)
) (
  input  clk,
  input  tick,
  input  pa_tx_on,
  input  pa_ok,
  output pwr_envpa,
  output pwr_envbias
);

logic [7:0] hang_cnt = 8'd0;
logic       hang     = 1'b0;
logic [3:0] up_cnt   = 4'd0;

always @(posedge clk) begin
  if (pa_tx_on) begin
    hang     <= 1'b1;
    hang_cnt <= DRAIN_HANG[7:0];
  end else if (~pa_ok | (hang_cnt == 8'd0)) begin
    hang     <= 1'b0;
    hang_cnt <= 8'd0;
  end else if (tick) begin
    hang_cnt <= hang_cnt - 8'd1;
  end
end

assign pwr_envpa = pa_tx_on | hang;

// Time the drain has been on, saturating; restarts whenever the drain is off.
always @(posedge clk) begin
  if (~pwr_envpa) up_cnt <= 4'd0;
  else if (tick & ~(&up_cnt)) up_cnt <= up_cnt + 4'd1;
end

assign pwr_envbias = pa_tx_on & (up_cnt >= BIAS_DLY[3:0]);

endmodule
