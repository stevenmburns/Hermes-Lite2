// Polyphase IIR half-band decimator (decimate by 2), shared by NS I/Q streams
// with all state in block RAM.
//
//   H(z) = 1/2 [A0(z^2) + z^-1 A1(z^2)],   A(z^2) = prod (b + z^-2) / (1 + b z^-2)
//
// An order-21 elliptic half-band low-pass (sim_cocotb/hb_iir/design_hb.py):
// flat within 0.01 dB to 0.245 of the input rate, -3 dB at 0.25, below -98 dB
// from 0.266. At 384 ksps in that is flat to 94 kHz, -3 dB at 96 and stop from
// 102. Branch 0 has 6 first-order all-pass sections (the first, b = 0, is a
// plain delay), branch 1 has 5. One multiply a section.
//
// Inputs alternate between the branches, starting with branch 0. A branch-1
// input runs branch 1 only; a branch-0 input runs branch 0 and then writes
// every stream's output, (r0 + r1) / 2, where r1 is branch 1's latest result.
// So out_strobe comes after every second in_strobe.
//
// bypass (sampled with in_strobe): a run timed as branch 0's that carries
// in_data through the carry RAM unchanged and writes in_data >> F (the F
// fraction bits dropped) to out_data, leaving the filter state alone. Its
// out_strobe comes at the same point as a filtered run's, so out_data's hold
// time is the same across a switch. The branch order counts only filtered
// inputs. cic_fir_shared uses it at 384k.
//
// Each section: y[m] = x[m-1] + T(b * (x[m] - y[m-1])), b in Q0.17, where T
// truncates toward zero. Rounding to nearest there leaves limit cycles of 1 to
// 3 output LSBs after the input stops; truncation toward zero leaves none and
// adds no more noise with F = 4 fraction bits.
//
// Widths. The input has F fraction bits under the 24-bit output LSB (IW = 24
// + F). The worst-case peak gain from the branch input to any node is 6.7 (at
// x - y[m-1] of branch 0's last section), so W = IW + 3 bits never overflows.
// The output is rounded half up and saturated to 24 bits. sim_cocotb/hb_iir
// checks it bit for bit against model_hb.py.
//
// Schedule. A run does one section for every stream, then the next section:
// K passes of SL = max(NS, 8) clocks (at least 8 so a stream's result is
// written back before the next pass reads it). Branch 0 takes 6 * SL + 6
// clocks, 150 with NS = 24, so in_strobe may come every 150 clocks or more
// (200 at 384 ksps in). in_data is read during the first pass, so it must hold
// for SL + 1 clocks after in_strobe. The state lives in five RAMs: x[m-1] of
// every section (both branches), y[m-1] of branch 0 and of branch 1 (two, so
// branch 0's last pass can read r1 beside its own state), and a per-stream
// carry, a section's output waiting for the next pass.
//
// out_data[s] is written during branch 0's last pass and holds until the next
// one, two runs later. out_strobe follows the last stream's write.
//
// half (sampled with in_strobe): passes of HS clocks for streams 0..HS-1, the
// others left alone, so branch 0 takes 6 * HS + 6 clocks. cic_fir_shared's
// double-rate 384k mode uses it (HS = 10: 66 clocks, in_strobe 80 or 120
// clocks apart).

module hb_iir_shared #(
  parameter NS = 24,                      // I/Q streams, 1..64
  parameter F  = 4,                       // fraction bits under the output LSB
  parameter HS = 8                        // streams in a half run, 8..NS
) (
  input                       clock,
  input                       in_strobe,
  input                       bypass,     // with in_strobe: pass in_data through (dropping F bits)
  input                       half,       // with in_strobe: passes of HS clocks, streams 0..HS-1 only
  input      [NS*(24+F)-1:0]  in_data,    // stream s at [s*(24+F) +: 24+F], signed
  output reg                  out_strobe = 1'b0,
  output reg [NS*24-1:0]      out_data = {NS*24{1'b0}},
  output reg                  overrun = 1'b0  // sticky: in_strobe came during a run
);

  localparam IW = 24 + F;
  localparam W  = IW + 3;
  localparam BQ = 17;
  localparam K0 = 6, K1 = 5;
  localparam SL = (NS < 8) ? 8 : NS;
  localparam SW = (SL <= 8) ? 3 : (SL <= 16) ? 4 : (SL <= 32) ? 5 : 6;
  localparam AW = 3 + SW;                 // {section, stream}

  function signed [17:0] beta(input br, input [2:0] k);
    case ({br, k})
      4'b0_000: beta = 18'sd0;
      4'b0_001: beta = 18'sd15158;
      4'b0_010: beta = 18'sd48989;
      4'b0_011: beta = 18'sd82489;
      4'b0_100: beta = 18'sd107637;
      4'b0_101: beta = 18'sd126581;
      4'b1_000: beta = 18'sd4020;
      4'b1_001: beta = 18'sd31072;
      4'b1_010: beta = 18'sd66599;
      4'b1_011: beta = 18'sd96128;
      4'b1_100: beta = 18'sd117535;
      default:  beta = 18'sd0;
    endcase
  endfunction

  //--------------------------------------------------------------- schedule
  reg          phase = 1'b0;              // branch of the next input
  reg          busy = 1'b0;
  reg          br = 1'b0;
  reg          byp = 1'b0;
  reg  [2:0]   k = 3'd0;
  reg  [SW-1:0] s = {SW{1'b0}};
  reg          hr = 1'b0;                 // half run: SL is HS
  wire [2:0]   klast = br ? 3'd4 : 3'd5;
  wire [SW-1:0] slast = hr ? HS - 1 : SL - 1;

  always @(posedge clock) begin
    if (in_strobe) begin
      if (busy) overrun <= 1'b1;
      busy  <= 1'b1;
      byp   <= bypass;
      hr    <= half;
      br    <= phase & ~bypass;
      if (!bypass) phase <= ~phase;
      k     <= 3'd0;
      s     <= {SW{1'b0}};
    end else if (busy) begin
      if (s == slast) begin
        s <= {SW{1'b0}};
        if (k == klast) busy <= 1'b0;
        else k <= k + 3'd1;
      end else
        s <= s + 1'b1;
    end
  end

  wire          v0 = busy & (s < NS);     // a half run's s never passes HS - 1
  wire [AW-1:0] a0 = {k, s};

  //--------------------------------------------------------------- memories
  (* ramstyle = "M9K" *) reg [W-1:0] xm  [0:(1<<(AW+1))-1];   // {br, k, s}
  (* ramstyle = "M9K" *) reg [W-1:0] ym0 [0:(1<<AW)-1];
  (* ramstyle = "M9K" *) reg [W-1:0] ym1 [0:(1<<AW)-1];
  (* ramstyle = "M9K" *) reg [W-1:0] cm  [0:(1<<SW)-1];
  integer i;
  initial begin
    for (i = 0; i < (1<<(AW+1)); i = i + 1) xm[i] = {W{1'b0}};
    for (i = 0; i < (1<<AW); i = i + 1) begin ym0[i] = {W{1'b0}}; ym1[i] = {W{1'b0}}; end
    for (i = 0; i < (1<<SW); i = i + 1) cm[i] = {W{1'b0}};
  end

  reg  [W-1:0] xm_q = {W{1'b0}}, ym0_q = {W{1'b0}}, ym1_q = {W{1'b0}}, cm_q = {W{1'b0}};
  // branch 0's last pass reads branch 1's last y[m-1], which is r1
  wire [AW-1:0] a_ym1 = br ? a0 : {3'd4, s};

  // write port (stage 4)
  reg           v4 = 1'b0, br4 = 1'b0, out4 = 1'b0, byp4 = 1'b0;
  reg  [AW-1:0] a4 = {AW{1'b0}};
  reg  [SW-1:0] s4 = {SW{1'b0}};
  reg  signed [W-1:0] x4 = {W{1'b0}}, y4 = {W{1'b0}}, r14 = {W{1'b0}};

  always @(posedge clock) begin
    xm_q  <= xm[{br, a0}];
    ym0_q <= ym0[a0];
    ym1_q <= ym1[a_ym1];
    cm_q  <= cm[s];
    if (v4 & ~byp4) begin
      xm[{br4, a4}] <= x4;
      if (br4) ym1[a4] <= y4; else ym0[a4] <= y4;
    end
    if (v4) cm[s4] <= y4;
  end

  //--------------------------------------------------------------- datapath
  // stage 1: RAM data out
  reg           v1 = 1'b0, br1 = 1'b0, first1 = 1'b0, out1 = 1'b0, byp1 = 1'b0;
  reg  [AW-1:0] a1 = {AW{1'b0}};
  reg  [SW-1:0] s1 = {SW{1'b0}};
  reg  signed [IW-1:0] in1 = {IW{1'b0}};
  reg  signed [17:0]   b1 = 18'sd0;
  always @(posedge clock) begin
    v1     <= v0;
    br1    <= br;
    first1 <= (k == 3'd0);
    out1   <= ~br & (k == klast);
    byp1   <= byp;
    a1     <= a0;
    s1     <= s;
    in1    <= (s < NS) ? in_data[s*IW +: IW] : {IW{1'b0}};
    b1     <= beta(br, k);
  end
  wire signed [W-1:0] x1  = first1 ? {{(W-IW){in1[IW-1]}}, in1} : cm_q;
  wire signed [W-1:0] yd1 = br1 ? ym1_q : ym0_q;

  // stage 2: d = x - y[m-1]
  reg           v2 = 1'b0, br2 = 1'b0, out2 = 1'b0, byp2 = 1'b0;
  reg  [AW-1:0] a2 = {AW{1'b0}};
  reg  [SW-1:0] s2 = {SW{1'b0}};
  reg  signed [W-1:0] x2 = {W{1'b0}}, xd2 = {W{1'b0}}, d2 = {W{1'b0}}, r12 = {W{1'b0}};
  reg  signed [17:0]  b2 = 18'sd0;
  always @(posedge clock) begin
    v2 <= v1; br2 <= br1; out2 <= out1; a2 <= a1; s2 <= s1; byp2 <= byp1;
    x2 <= x1; xd2 <= xm_q; d2 <= x1 - yd1; r12 <= ym1_q; b2 <= b1;
  end

  // stage 3: product
  reg           v3 = 1'b0, br3 = 1'b0, out3 = 1'b0, byp3 = 1'b0;
  reg  [AW-1:0] a3 = {AW{1'b0}};
  reg  [SW-1:0] s3 = {SW{1'b0}};
  reg  signed [W-1:0]    x3 = {W{1'b0}}, xd3 = {W{1'b0}}, r13 = {W{1'b0}};
  reg  signed [W+17:0]   p3 = {(W+18){1'b0}};
  always @(posedge clock) begin
    v3 <= v2; br3 <= br2; out3 <= out2; a3 <= a2; s3 <= s2; byp3 <= byp2;
    x3 <= x2; xd3 <= xd2; r13 <= r12; p3 <= b2 * d2;
  end

  // stage 4: y = x[m-1] + product truncated toward zero
  wire signed [W+17:0] p3t = p3 + (p3[W+17] ? {{(W+1){1'b0}}, {BQ{1'b1}}} : {(W+18){1'b0}});
  wire signed [W+17:0] q3  = p3t >>> BQ;
  always @(posedge clock) begin
    v4 <= v3; br4 <= br3; out4 <= out3 & v3; a4 <= a3; s4 <= s3; byp4 <= byp3;
    x4 <= x3; r14 <= r13; y4 <= byp3 ? x3 : xd3 + q3[W-1:0];
  end

  // output: (r0 + r1) / 2 rounded half up, saturated to 24 bits
  wire signed [W:0]     sum = y4 + r14 + (1 <<< F);
  wire signed [W-F-1:0] yo  = sum[W:F+1];
  localparam signed [W-F-1:0] YMAX = (1 <<< 23) - 1;
  localparam signed [W-F-1:0] YMIN = -(1 <<< 23);
  wire [23:0] ysat = (yo > YMAX) ? 24'h7fffff : (yo < YMIN) ? 24'h800000 : yo[23:0];

  always @(posedge clock) begin
    if (out4) out_data[s4*24 +: 24] <= byp4 ? x4[IW-1:F] : ysat;
    out_strobe <= out4 & (s4 == (hr ? HS - 1 : NS - 1));
  end

endmodule
