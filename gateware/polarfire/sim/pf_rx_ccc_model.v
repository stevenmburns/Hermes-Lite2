// pf_rx_ccc_model.v: simulation stand-in for the PolarFire PLL that
// libero/build.tcl generates (pf_rx_ccc): OUT0 at 76.8 MHz and OUT1 at twice
// that, rising edges aligned, and PLL_LOCK_0 after a few reference clocks.
//
// The two outputs are made in one process, as tb_many_rx makes clk and
// clk_2x, so their edges come in the same order within a time step and the
// two benches' captures can be compared bit for bit. Like a real PLL the
// outputs do not follow REF_CLK_0's phase; OUT0's period is 4 * HALF_2X,
// 13 ns as tb_many_rx's.

`timescale 1ps / 1ps

module pf_rx_ccc #(
  parameter HALF_2X = 3250      // half of OUT1's period, ps
) (
  input      PLL_POWERDOWN_N_0,
  input      REF_CLK_0,
  output reg OUT0_FABCLK_0 = 1'b0,
  output reg OUT1_FABCLK_0 = 1'b0,
  output reg PLL_LOCK_0 = 1'b0
);
  always begin
    #HALF_2X;
    OUT1_FABCLK_0 = ~OUT1_FABCLK_0;
    if (OUT1_FABCLK_0) OUT0_FABCLK_0 = ~OUT0_FABCLK_0;
  end

  reg [3:0] count = 0;
  always @(posedge REF_CLK_0)
    if (!PLL_POWERDOWN_N_0) begin count <= 0; PLL_LOCK_0 <= 1'b0; end
    else if (count != 4'hf) count <= count + 1;
    else PLL_LOCK_0 <= 1'b1;
endmodule
