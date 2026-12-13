// cic_fir_shared bench. strobe1 is generated as receiver_ciconly.v does (one
// clock in 16). The test writes x_next during each frame; it is latched on the
// strobe1 edge, as cic_s1's output register is.

`timescale 1ns/1ps

module tb_cic_fir #(parameter NS = 24) (
  input  logic              clk,
  input  logic [NS*18-1:0]  x_next,
  input  logic [1:0]        rate,
  input  logic              dbl,          // RX384_DBL: strobe1 every 8th clock, dut.dbl
  output logic              strobe1,
  output logic              dut_strobe,
  output logic [NS*24-1:0]  dut_data
);

  logic [3:0] cnt1 = 4'd0;
  initial strobe1 = 1'b0;
  // As receiver_ciconly.v: every 16th clock, or every 8th with dbl.
  always @(posedge clk) begin
    cnt1    <= cnt1 + 4'd1;
    strobe1 <= dbl ? (cnt1[2:0] == 3'd7) : (cnt1 == 4'd15);
  end

  logic [NS*18-1:0] x = '0;
  always @(posedge clk) if (strobe1) x <= x_next;

  cic_fir_shared #(.NS(NS)) dut (
    .clock(clk), .in_strobe(strobe1), .in_data(x), .rate(rate),
`ifdef RX384_DBL
    .dbl(dbl),
`endif
    .out_strobe(dut_strobe), .out_data(dut_data));

endmodule
