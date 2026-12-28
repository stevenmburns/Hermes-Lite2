// PA supply sequencing: drain first, bias later, drain hang.
//
// The drain-to-gate feedback caps (B97/B105) couple the drain supply's switch-on step onto the PA gates.
// If the gate bias is already rising when the drain steps, the kick adds to it and the PA conducts
// amps for about a millisecond. So at key-down the drain supply (pwr_envpa) switches on first and the
// gate-bias LDO (pwr_envbias) only BIAS_DLY ticks after key-down, by which time the kick has decayed.
// At key-up the bias goes off at once and the drain stays on for DRAIN_HANG ticks more with the bias
// off (the PA draws nothing): a re-key inside the hang sees no drain step at all. The bias still waits
// BIAS_DLY after every key-down, inside the hang too, because key-down brings a second, smaller gate
// bump of about 2 ms even without a drain step (likely the driver supply +VOP switching on, coupled
// through B99); a bias that rises on top of it overshoots.
//
// tick: one-clock pulse every 0.25 ms (control.v qmsec_pulse). pa_tx_on: transmit with the PA in
// circuit. pa_ok: the PA may be powered at all (PA enabled, not VNA, not over temperature); dropping it
// ends the hang at once.
module pa_seq #(
  parameter BIAS_DLY   = 11,   // ticks after key-down before the bias may switch on (2.5-2.75 ms)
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

// Time since key-down, saturating; restarts at every key-up. A cold key-down switches the drain on
// at the same moment, so this is also the time the drain has been up.
always @(posedge clk) begin
  if (~pa_tx_on) up_cnt <= 4'd0;
  else if (tick & ~(&up_cnt)) up_cnt <= up_cnt + 4'd1;
end

assign pwr_envbias = pa_tx_on & (up_cnt >= BIAS_DLY[3:0]);

endmodule
