// Second CIC stage and a decimate-by-5 FIR for the cicfir receiver chain,
// shared by NS I/Q streams with all state in block RAM. receiver_ciconly.v
// with CIC_SHARED feeds it cic_s1's 4.8 MHz output, and it returns 24-bit
// samples at 384, 192, 96 or 48 ksps, chosen by `rate` (radio.v's rx_rate).
//
//   cic_s1 (R=16, per receiver) -> CIC N=4 R=5/10/20 -> FIR /5 -> 192/96/48 kHz
//                                  CIC N=4 R=5       -> FIR x2/5 -> 384 kHz
//
// See "384 mode" below.
//
// cic_s2_shared's R=25 CIC alone leaves about +-35 kHz free of aliases. Here
// the CIC decimates only to 5x the output rate, where its images fall far from
// the band, and the FIR (cic_fir_coefs.vh, from sim_cocotb/cic_fir/design.py)
// removes everything that would fold onto +-80 kHz at 192 kHz. The same FIR
// serves every rate: against the output rate the whole response scales, so the
// clean band is +-80, +-40 or +-20 kHz. The output level matches
// cic_s2_shared's at every rate.
//
// Second CIC. Same scheme as cic_s2_shared: in_strobe (strobe1 of receiver 0,
// one clock in 16) starts a frame; in frame phase j each lane reads stream j's
// four integrators and in phase j+1 writes them back. Every R-th frame the lane
// also stores each stream's new last integrator, then runs the four combs for
// all its streams (5 clocks a stream). R changes only at a decimation boundary.
//
// Widths. R=20 needs 18 + 4*log2(20) = 36 bits. The input is shifted left by
// 8, 4 or 0 bits for R = 5, 10, 20, so R^4 * 2^shift is 625 * 2^8 at every
// rate and the value always fills the same 36-bit frame. The registers are
// pruned from the bottom (Hogenauer, for R=20 and an 18-bit output, would
// allow [35:1], [35:5], [35:9], [35:12]). The integrators keep frame bits
// [35:0], [35:5], [35:8], [35:8] and the combs [35:8]: 36 + 31 + 28 + 28 =
// 123 bits a stream, against 4 x 28 = 112 before. At R=5 the input's low 8
// frame bits are zero, so every register holds exactly the old 28-bit R=5
// design's value shifted up by 8, and the 192 ksps output is bit-identical to
// it. At R=10 and R=20 the pruning adds about 0.02 and 0.07 LSB rms at the 18-bit
// output, with no DC part (the first integrator, whose truncation would reach
// DC, keeps every bit). The output is frame bits [35:18], rounded:
// x * 625 / 1024 at every rate.
//
// FIR. Each unit owns S streams, keeps the last 128 samples of each in one
// M9K (so FIR_NTAPS <= 123: the 5 samples written during a run must not
// overwrite one being read), and has one 18x18 multiplier. All units step through the taps in
// lockstep and share one coefficient table. Every 5th CIC output starts a run
// of S * FIR_NTAPS clocks, and out_strobe follows the last stream's result.
//
// 384 mode (rate 3). The FIR becomes a 105-tap prototype at 1.92 MHz (the
// 960 kHz stream with a zero between samples) kept at every 5th point
// (sim_cocotb/cic_fir/design384.py), so output n uses only even or only odd
// taps: 53 or 52 multiplies. Each unit serves all S = 3 streams (159 clocks a
// run) and runs after the 5th and 2nd CIC output of each group, 160 and 240
// clocks apart, so every receiver works at 384 ksps.
// Both coefficient sets share one M9K (cic_fir_crom.vh). The x2/5 set has a
// shift 2 smaller, so its products are scaled by 4 into the same accumulator
// and output stage; the result equals rounding at its own shift. Clean band
// +-160 kHz, flat to 0.14 dB (CIC droop compensated, -1 dB at 169 kHz); the second CIC's image
// from 800 kHz limits rejection to about -83 dBc at 80 kHz, -68 at 120 kHz
// and -56 at 160 kHz. A longer FIR would not improve any of that. Mode changes happen only after a 5th CIC output, where
// both modes start a run. 192 ksps output is unchanged, bit for bit.
//
// Output timing. out_data holds each result until the next run overwrites
// it, at least FIR_NTAPS clocks after the next run starts; the next run starts
// 160 or 240 (384k), 400, 800 or 1600 clocks after this one. With NS=24 (S=3) the earliest
// overwrite comes 153 clocks after out_strobe at 192k (123 taps) and about 80 at
// 384k (53 taps; slot 0 of the next run), and radio.v reads all receivers
// within 2*NR clocks of it.

// Double-rate 384k (RX384_DBL, CIC_N6 and CIC_FIR_HB builds with NS >= 20).
// With dbl high at rx_rate 3, cic_s1 runs at R=8 (strobe1 every 8th clock) and
// this block runs the 192k chain at twice the clock rate for streams 0..9
// (receivers 0..4): second CIC R=5 to 1.92 MHz, the narrow x2/5 set to 768
// kHz, and the half-band to 384 kHz, flat and alias-free to about 95% of the
// band instead of 75%. Each block does twice the work per stream on half the
// streams: the lanes take 5 streams each (streams 5..9 move to lane 1's slots
// 0..4) and run their combs for 5, the FIR runs slot 0 only (unit g holds
// stream g there), and the half-band makes 10-stream passes. Sample for
// sample it is the 192k chain, so model.py's rate-2 output is the reference.
// The mode is taken with rsel, when a decimation cycle ends; a switch costs a
// transient, as any rate change does.

module cic_fir_shared #(
  parameter NS = 24                       // I/Q streams, 1..36
) (
  input                       clock,
  input                       in_strobe,  // strobe1 of receiver 0
  input      [NS*18-1:0]      in_data,    // stream s at [s*18 +: 18]
  input      [1:0]            rate,       // rx_rate: 0 48k, 1 96k, 2 192k, 3 384k
`ifdef RX384_DBL
  input                       dbl,        // with rate 3: double-rate mode, streams 0..9
`endif
  output reg                  out_strobe = 1'b0,
  output     [NS*24-1:0]      out_data    // stream s at [s*24 +: 24]
);

  //------------------------------------------------------------- second CIC
  // A lane takes at most 12 streams: its comb run (5 clocks a stream, from
  // phase L + 2) must end before the next decimation frame, 80 clocks later.
  // CIC_N6 builds use cic_r5_lane6 (N=6, 6 clocks a stream: 72 clocks) and
  // their own FIR coefficients (cic_fir_coefs_n6.vh, cic_fir_crom_n6.vh).
  localparam LANES = (NS + 11) / 12;
  localparam L     = (NS + LANES - 1) / LANES;

  reg [3:0] ph = 4'd0;      // frame phase, saturates at 15
  reg [4:0] cnt2 = 5'd0;    // frame count mod R

  // rsel: 0 R=5 (192k), 1 R=10 (96k), 2 R=20 (48k). Taken from `rate` only
  // when a decimation cycle ends, so every output is a whole R-frame sum.
  reg  [1:0] rsel = 2'd0;
  wire [1:0] rsel_req = (rate == 2'd0) ? 2'd2 : (rate == 2'd1) ? 2'd1 : 2'd0;
  wire [4:0] cyc_last = (rsel == 2'd2) ? 5'd19 : (rsel == 2'd1) ? 5'd9 : 5'd4;

  // dblm: double-rate mode in force, taken with rsel.
`ifdef RX384_DBL
  wire dbl_req = dbl && (rate == 2'd3);
`else
  wire dbl_req = 1'b0;
`endif
  reg  dblm = 1'b0;
  localparam DS = 10;                     // streams in double-rate mode

  always @(posedge clock) begin
    if (in_strobe) begin
      ph <= 4'd0;
      if (cnt2 == cyc_last) begin
        cnt2 <= 5'd0;
        rsel <= rsel_req;
        dblm <= dbl_req;
      end else begin
        cnt2 <= cnt2 + 5'd1;
      end
    end else if (ph != 4'd15) begin
      ph <= ph + 4'd1;
    end
  end

  wire dec_frame = (cnt2 == cyc_last);

  wire [NS*18-1:0] c2_data;
  wire [NS*18-1:0] c2_lane;              // lane outputs in lane order
  wire [LANES-1:0] lane_done;

`ifdef RX384_DBL
`ifndef CIC_N6
  RX384_DBL_needs_CIC_N6 error_no_cic_n6 ();
`endif
`ifndef CIC_FIR_HB
  RX384_DBL_needs_CIC_FIR_HB error_no_hb ();
`endif
`endif

  genvar g;
  generate
    for (g = 0; g < LANES; g = g + 1) begin : LANE
      localparam FIRST = g * L;
      localparam COUNT = (NS - FIRST < L) ? NS - FIRST : L;
      wire [COUNT*18-1:0] lane_in;
`ifdef RX384_DBL
      // Double-rate mode: lane 1's slots 0..4 take streams 5..9.
      if (g == 1) begin : DBL_IN
        if (COUNT > DS / 2) begin : REST
          assign lane_in[COUNT*18-1:(DS/2)*18] = in_data[(FIRST+DS/2)*18 +: (COUNT-DS/2)*18];
        end
        assign lane_in[(DS/2)*18-1:0] = dblm ? in_data[(DS/2)*18 +: (DS/2)*18]
                                             : in_data[FIRST*18 +: (DS/2)*18];
      end else begin : IN
        assign lane_in = in_data[FIRST*18 +: COUNT*18];
      end
`else
      assign lane_in = in_data[FIRST*18 +: COUNT*18];
`endif
`ifdef CIC_N6
      cic_r5_lane6 #(.L(COUNT)) lane (
`else
      cic_r5_lane #(.L(COUNT)) lane (
`endif
        .clock    (clock),
        .ph       (ph),
        .dec_frame(dec_frame),
        .rsel     (rsel),
`ifdef RX384_DBL
        .dbl      (dblm),
`endif
        .in_data  (lane_in),
        .out_data (c2_lane[FIRST*18 +: COUNT*18]),
        .done     (lane_done[g])
      );
    end
  endgenerate

  // Double-rate mode: streams 5..9 come back from lane 1's slots 0..4.
`ifdef RX384_DBL
  generate
    if (NS < 2 * DS || LANES != 2 || L < DS) begin : BAD_NS
      RX384_DBL_needs_NS_20_to_24 error_ns ();
    end
  endgenerate
  assign c2_data[(DS/2)*18-1:0] = c2_lane[(DS/2)*18-1:0];
  assign c2_data[DS*18-1:(DS/2)*18] = dblm ? c2_lane[L*18 +: (DS/2)*18]
                                           : c2_lane[DS*18-1:(DS/2)*18];
  assign c2_data[NS*18-1:DS*18] = c2_lane[NS*18-1:DS*18];
`else
  assign c2_data = c2_lane;
`endif

  //-------------------------------------------------------------------- FIR
`ifdef CIC_N6
  `include "cic_fir_coefs_n6.vh"
`else
  `include "cic_fir_coefs.vh"
`endif

  // Streams per FIR unit. CIC_N6 (receive-only) builds use 2, so 12 units
  // for 24 streams: the x2/5 FIR then has 157 taps (79 a phase, 158 clocks a
  // 384k run) instead of 105, and the /5 FIR's runs take 246 of 400 clocks.
`ifdef CIC_N6
  localparam S     = 2;
`else
  localparam S     = 3;
`endif
  localparam UNITS = (NS + S - 1) / S;
  localparam NSP   = UNITS * S;                  // padded stream count

  // Coefficients for both modes in one M9K: the /5 FIR at 0.., the x2/5 FIR at 256..
  (* romstyle = "M9K" *) reg [17:0] crom [0:511];
`ifdef CIC_FIR_HB
  `include "cic_fir_crom_hb.vh"
`elsif CIC_N6
  `include "cic_fir_crom_n6.vh"
`else
  `include "cic_fir_crom.vh"
`endif
  // The x2/5 FIR has a smaller shift; its products are scaled up to FIR_SHIFT.
  localparam D384 = FIR_SHIFT - FIR384_SHIFT;
  // CIC_FIR_HB: the FIR keeps HBF fraction bits under the 24-bit LSB for hb_iir_shared.
`ifdef CIC_FIR_HB
  localparam HBF = 4;
`else
  localparam HBF = 0;
`endif
  localparam OW = 24 + HBF;
  // cic_s1 truncates its output (drops 2 bits), which shifts it by -3/8 LSB on
  // average. The gain from there to the 24-bit output is 47.68 in every build and
  // mode, so every receiver's output sits 17.88 LSB below zero: a spur at the
  // center of each receiver (I and Q both, +23 dB over the noise in a 64k FFT of
  // a 192k recording). The FIR's rounding constant adds it back. DCFIX9 is
  // 17.88 * 2^9; in units of 2^9 it is exact in every mode (D384 <= 4).
  localparam DCFIX9 = 9155;
  localparam DCFIX  = DCFIX9 <<< (FIR_SHIFT - 9);

  // Pad the CIC output so every unit has S streams; extra streams read zero.
  wire [NSP*18-1:0] fir_in;
  assign fir_in[NS*18-1:0] = c2_data;
  generate
    if (NSP > NS) begin : PAD
      assign fir_in[NSP*18-1:NS*18] = {(NSP - NS) * 18{1'b0}};
    end
  endgenerate

  // Unit g, slot j holds stream g + UNITS*j.
  //
  // Write side: after each CIC output, write slot j of every unit in clock j.
  reg       wr_run = 1'b0;
  reg [1:0] wr_j = 2'd0;
  reg [6:0] wp = 7'd0;                           // where the next sample goes
  reg [2:0] dcnt = 3'd0;                         // CIC outputs mod 5
  reg       run_go = 1'b0;
  reg       run_par = 1'b0;                      // 384 mode: odd-tap phase
  // fm: 384 mode (x2/5 FIR). It changes only after the 5th
  // CIC output of a group, where both modes start a run: /5 runs there; x2/5
  // runs there (even taps) and after the 2nd output (odd taps), so outputs come
  // 2 and 3 CIC outputs (160 and 240 clocks) apart.
  // CIC_FIR_HB (idea C): x2/5 at every rate. Below 384k the FIR runs at twice
  // the output rate with the narrow set (crom 0..), and hb_iir_shared halves it;
  // at 384k it uses the 384k set (crom 256..) and the half-band passes it through.
  // nb (narrow) is taken from rx_rate where fm would be.
`ifdef CIC_FIR_HB
  reg       fm = 1'b1;
  reg       nb = 1'b1;
`else
  reg       fm = 1'b0;
  wire      nb = 1'b0;
`endif

  always @(posedge clock) begin
    run_go <= 1'b0;
    if (lane_done[0]) begin
      wr_run <= 1'b1;
      wr_j   <= 2'd0;
    end else if (wr_run) begin
      if (wr_j == S - 1) begin
        wr_run <= 1'b0;
        wp     <= wp + 7'd1;
        dcnt   <= (dcnt == 3'd4) ? 3'd0 : dcnt + 3'd1;
        run_go <= (dcnt == 3'd4) || (fm && dcnt == 3'd1);
        run_par <= (dcnt == 3'd1);
`ifdef CIC_FIR_HB
        if (dcnt == 3'd4) nb <= (rate != 2'd3) || dblm;
`else
        if (dcnt == 3'd4) fm <= (rate == 2'd3);
`endif
      end
      wr_j <= wr_j + 2'd1;
    end
  end

  // Run sequencer, shared by all units: slot j, tap k, reading x[base - k].
  // In 384 mode tap k uses coefficient 2k + par of the x2/5 FIR.
  reg       run = 1'b0;
  reg [1:0] rj = 2'd0;
  reg [6:0] rk = 7'd0;
  reg [6:0] base = 7'd0;
  reg [1:0] jlast = 2'd0;
  reg [6:0] klast = 7'd0;
  reg       par = 1'b0;
  reg       nb_run = 1'b0;                       // nb of the run in progress
  reg       nb_done = 1'b0;                      // nb of the last run to finish

  wire klast_hit = (rk == klast);
  wire rlast = run && (rj == jlast) && klast_hit;

  always @(posedge clock) begin
    if (run_go) nb_run <= nb;
    if (rlast) nb_done <= nb_run;
  end

  always @(posedge clock) begin
    if (run_go) begin
      run   <= 1'b1;
      rj    <= 2'd0;
      rk    <= 7'd0;
      base  <= wp - 7'd1;                        // newest sample
      par   <= run_par;
      jlast <= dblm ? 2'd0 : S - 1;              // double rate: slot 0 holds streams 0..9
      // Odd phase: 52 taps plus crom[256 + 105] = 0, so both phases take 53
      // clocks a slot: 159 a run, within the 160 before the next can start.
      klast <= fm ? FIR384_NTAPS / 2 : FIR_NTAPS - 1;
    end else if (run) begin
      if (klast_hit) begin
        rk <= 7'd0;
        rj <= rj + 2'd1;
      end else begin
        rk <= rk + 7'd1;
      end
      if (rlast) run <= 1'b0;
    end
  end

  wire [8:0] raddr = {rj, base - rk};

  // Pipeline: t0 address, t1 RAM/ROM out, t2 product, t3 accumulate,
  // t4 shift, saturate and store.
  reg signed [17:0] coef_q = 18'sd0;
  wire [8:0] caddr = nb ? {1'b0, rk, par} : fm ? 9'd256 + {1'b0, rk, par} : {2'b00, rk};
  reg        v1 = 1'b0, v2 = 1'b0;
  reg        f1 = 1'b0, f2 = 1'b0;               // first tap
  reg        l1 = 1'b0, l2 = 1'b0;               // last tap
  reg [1:0]  j1 = 2'd0, j2 = 2'd0;
  reg        fin_strobe = 1'b0;
  reg        fin_d = 1'b0;
`ifdef CIC_FIR_HB
  wire       hb_strobe;
`endif

  always @(posedge clock) begin
    coef_q <= crom[caddr];
    v1 <= run;             v2 <= v1;
    f1 <= run && rk == 0;  f2 <= f1;
    l1 <= run && klast_hit; l2 <= l1;
    j1 <= rj;              j2 <= j1;
    fin_strobe <= v2 && l2 && (j2 == jlast);
    fin_d      <= fin_strobe;               // the unit stores its result a clock after the sum
`ifdef CIC_FIR_HB
    out_strobe <= hb_strobe;
`else
    out_strobe <= fin_d;
`endif
  end

  wire [NSP*OW-1:0] fir_out;

  generate
    for (g = 0; g < UNITS; g = g + 1) begin : UNIT
      // The write data is a plain mux on wr_j over constant slices. Written as
      // fir_in[(g + UNITS*wr_j)*18 +: 18], Quartus builds a multiplier and a
      // shifter per unit when UNITS is not a power of 2 (12: +2200 LE).
      wire [17:0] wsel [0:3];
      genvar j;
      for (j = 0; j < 4; j = j + 1) begin : WSEL
        if (j < S) begin : USED
          assign wsel[j] = fir_in[(g + UNITS*j)*18 +: 18];
        end else begin : UNUSED
          assign wsel[j] = 18'd0;
        end
      end
      cic_fir_unit #(.S(S), .SHIFT(FIR_SHIFT), .D384(D384), .HBF(HBF), .DCFIX(DCFIX)) unit (
        .clock  (clock),
        .wr_en  (wr_run),
        .wr_addr({wr_j, wp}),
        .wr_data(wsel[wr_j]),
        .raddr  (raddr),
        .coef   (coef_q),
        .fm     (fm),
        .nb     (nb_run),
        .v2(v2), .f2(f2), .l2(l2), .j2(j2),
        .out_data(fir_out[g*S*OW +: S*OW])
      );
    end
  endgenerate

  // Stream s is unit s % UNITS, slot s / UNITS.
  wire [NS*OW-1:0] fir_data;
  generate
    for (g = 0; g < NS; g = g + 1) begin : OUTMAP
      assign fir_data[g*OW +: OW] = fir_out[((g % UNITS)*S + g / UNITS)*OW +: OW];
    end
  endgenerate

`ifdef CIC_FIR_HB
  // fin_d: every FIR result is in place. The half-band reads them in its first
  // pass (NS + 1 clocks); the FIR overwrites them no sooner than about 80 clocks on.
  hb_iir_shared #(.NS(NS), .F(HBF), .HS(DS)) hb (
    .clock     (clock),
    .in_strobe (fin_d),
    .bypass    (~nb_done),
    .half      (dblm),
    .in_data   (fir_data),
    .out_strobe(hb_strobe),
    .out_data  (out_data),
    .overrun   ()
  );
`else
  assign out_data = fir_data;
`endif

endmodule


// One FIR unit: S streams' delay lines in one RAM and one multiply-accumulate.
module cic_fir_unit #(
  parameter S = 3,
  parameter SHIFT = 13,
  parameter D384 = 2,                     // 384 mode: products scaled up by 2^D384
  parameter HBF = 0,                      // fraction bits kept under the 24-bit LSB (CIC_FIR_HB: 4)
  parameter DCFIX = 0                     // added to the rounding constant (units of 2^-SHIFT output LSB)
) (
  input                    clock,
  input                    wr_en,
  input      [8:0]         wr_addr,
  input      [17:0]        wr_data,
  input      [8:0]         raddr,
  input  signed [17:0]     coef,          // already registered, aligned with RAM output
  input                    fm,            // 384 mode: scale products
  input                    nb,            // narrow set: round at SHIFT - HBF, else at SHIFT
  input                    v2, f2, l2,    // product stage: valid, first tap, last tap
  input      [1:0]         j2,            // product stage: stream
  output reg [S*(24+HBF)-1:0] out_data = {S*(24+HBF){1'b0}}
);
  localparam OW = 24 + HBF;
  localparam OSH = SHIFT - HBF;

  (* ramstyle = "M9K" *) reg [17:0] mem [0:511];
  integer k;
  initial for (k = 0; k < 512; k = k + 1) mem[k] = 18'd0;

  reg signed [17:0] x = 18'sd0;
  always @(posedge clock) begin
    if (wr_en) mem[wr_addr] <= wr_data;
    x <= mem[raddr];
  end

  reg signed [35:0] prod = 36'sd0;
  reg signed [43:0] acc = 44'sd0;
  always @(posedge clock) prod <= x * coef;

  // acc_next is the sum including this product; on the last tap it is the
  // result. Each sum starts from the rounding constant, so rounding costs no
  // adder, and the result is registered before it is shifted and saturated.
  // With HBF > 0 the result is always taken at SHIFT - HBF. In the narrow
  // (half-band) runs it is rounded there; in 384k runs it is rounded at SHIFT,
  // so dropping the HBF fraction bits afterwards (hb_iir_shared's bypass) gives
  // exactly the HBF = 0 output.
  localparam signed [43:0] RND  = (44'sd1 <<< (SHIFT - 1)) + DCFIX;
  localparam signed [43:0] RNDN = (44'sd1 <<< (OSH - 1)) + DCFIX;
  wire signed [43:0] prod_e   = {{8{prod[35]}}, prod};
  wire signed [43:0] acc_next = (f2 ? ((nb && HBF != 0) ? RNDN : RND) : acc) + (fm ? (prod_e <<< D384) : prod_e);

  reg signed [43:0] res = 44'sd0;
  reg [1:0]         res_j = 2'd0;
  reg               res_v = 1'b0;

  // res >> OSH keeps 44 - OSH bits; the limits are the OW-bit extremes at that width.
  wire signed [43:0]     ysh = res >>> OSH;
  wire signed [43-OSH:0] y   = ysh[43-OSH:0];
  localparam signed [43-OSH:0] YMAX = (44'sd1 <<< (OW - 1)) - 1;
  localparam signed [43-OSH:0] YMIN = -(44'sd1 <<< (OW - 1));
  wire [OW-1:0] ysat = (y > YMAX) ? YMAX[OW-1:0] : (y < YMIN) ? YMIN[OW-1:0] : y[OW-1:0];

  always @(posedge clock) begin
    if (v2) acc <= acc_next;
    res_v <= v2 && l2;
    if (v2 && l2) begin
      res   <= acc_next;
      res_j <= j2;
    end
    if (res_v) out_data[res_j*OW +: OW] <= ysat;
  end

endmodule


// One lane of the shared second CIC: N=4, R=5/10/20, pruned to an 18-bit
// output (see the widths note at the top of the file).
module cic_r5_lane #(
  parameter L = 12                        // streams in this lane, 1..12
) (
  input                     clock,
  input       [3:0]         ph,
  input                     dec_frame,
  input       [1:0]         rsel,         // 0 R=5, 1 R=10, 2 R=20
  input       [L*18-1:0]    in_data,
  output reg  [L*18-1:0]    out_data = {L*18{1'b0}},
  output reg                done = 1'b0
);

  localparam AW = (L > 8) ? 4 : (L > 4) ? 3 : (L > 2) ? 2 : 1;

  //--------------------------------------------------------------- integrators
  // Word: {i4 [35:8], i3 [35:8], i2 [35:5], i1 [35:0]}: 28+28+31+36 bits
  (* ramstyle = "M9K" *) reg [122:0] imem [0:(1<<AW)-1];
  reg [122:0] iq = 123'd0;
  integer k;
  initial for (k = 0; k < (1 << AW); k = k + 1) imem[k] = 123'd0;

  wire          rd_slot = (ph < L);
  wire [AW-1:0] rd_idx  = ph[AW-1:0];

  reg               upd = 1'b0;
  reg [AW-1:0]      upd_idx = {AW{1'b0}};
  reg signed [17:0] x = 18'sd0;
  reg               upd_dec = 1'b0;

  // Unpacked so the input select is a plain mux on rd_idx. Written as
  // in_data[rd_idx*18 +: 18], Quartus builds a multiplier and a shifter, and
  // that was the slowest clock_76p8MHz path with every clock 10% faster.
  wire [17:0] in_w [0:(1<<AW)-1];
  genvar g;
  generate
    for (g = 0; g < (1 << AW); g = g + 1) begin: IN_SEL
      if (g < L) begin: USED
        assign in_w[g] = in_data[g*18 +: 18];
      end else begin: UNUSED
        assign in_w[g] = 18'd0;          // never written back: upd is low
      end
    end
  endgenerate

  always @(posedge clock) begin
    iq      <= imem[rd_idx];
    upd     <= rd_slot;
    upd_idx <= rd_idx;
    upd_dec <= dec_frame;
    x       <= in_w[rd_idx];
  end

  wire [35:0] i1 = iq[35:0];
  wire [30:0] i2 = iq[66:36];
  wire [27:0] i3 = iq[94:67];
  wire [27:0] i4 = iq[122:95];

  // The input in the 36-bit frame: x * 2^8, 2^4 or 2^0 for R = 5, 10, 20.
  wire [35:0] xs = (rsel == 2'd2) ? {{18{x[17]}}, x}
                 : (rsel == 2'd1) ? {{14{x[17]}}, x, 4'd0}
                 :                  {{10{x[17]}}, x, 8'd0};

  // All four adds use old values, as a chain of registered integrators does.
  // Each takes the one before it without the bits it does not keep.
  wire [35:0] i1n = i1 + xs;
  wire [30:0] i2n = i2 + i1[35:5];
  wire [27:0] i3n = i3 + i2[30:3];
  wire [27:0] i4n = i4 + i3;

  always @(posedge clock) begin
    if (upd) imem[upd_idx] <= {i4n, i3n, i2n, i1n};
  end

  //--------------------------------------------------------------------- combs
  // Address {stream, stage}: stage 0 holds the new last integrator; stages
  // 1..4 hold each comb's previous input. Each comb takes the new output of
  // the one before it, so the four combs act as (1 - z^-1)^4 with no delay.
  (* ramstyle = "M9K" *) reg [27:0] cmem [0:(1<<(AW+3))-1];
  reg [27:0] cq = 28'd0;
  initial for (k = 0; k < (1 << (AW + 3)); k = k + 1) cmem[k] = 28'd0;

  reg          crun = 1'b0;
  reg [AW-1:0] cs = {AW{1'b0}};
  reg [2:0]    ck = 3'd0;
  reg          cv = 1'b0;
  reg [AW-1:0] cs_d = {AW{1'b0}};
  reg [2:0]    ck_d = 3'd0;
  reg [27:0]   carry = 28'd0;

  wire cstart = dec_frame && (ph == L + 1) && !crun;
  wire clast  = crun && (cs == L - 1) && (ck == 3'd4);

  always @(posedge clock) begin
    if (cstart) begin
      crun <= 1'b1;
      cs   <= {AW{1'b0}};
      ck   <= 3'd0;
    end else if (crun) begin
      if (ck == 3'd4) begin
        ck <= 3'd0;
        cs <= cs + 1'b1;
      end else begin
        ck <= ck + 3'd1;
      end
      if (clast) crun <= 1'b0;
    end
    cq   <= cmem[{cs, ck}];
    cv   <= crun;
    cs_d <= cs;
    ck_d <= ck;
  end

  wire [27:0] diff = carry - cq;

  // The last comb's output (frame bits [35:8]) is registered, then rounded
  // to frame bits [35:18] a clock later: |x * 625 * 2^8| < 2^35, so
  // |d4| < 2^27 and the result fits after >> 10.
  reg [27:0]   d4 = 28'd0;
  reg [AW-1:0] d4_s = {AW{1'b0}};
  reg          d4_v = 1'b0;
  wire signed [27:0] drnd = $signed(d4) + 28'sd512;

  always @(posedge clock) begin
    if (upd && upd_dec) begin
      cmem[{upd_idx, 3'd0}] <= i4n;
    end else if (cv && ck_d != 3'd0) begin
      cmem[{cs_d, ck_d}] <= carry;
    end
  end

  always @(posedge clock) begin
    done <= 1'b0;
    d4_v <= cv && ck_d == 3'd4;
    if (cv) begin
      if (ck_d == 3'd0) begin
        carry <= cq;
      end else begin
        carry <= diff;
        if (ck_d == 3'd4) begin
          d4   <= diff;
          d4_s <= cs_d;
        end
      end
    end
    if (d4_v) begin
      out_data[d4_s*18 +: 18] <= drnd[27:10];
      if (d4_s == L - 1) done <= 1'b1;
    end
  end

endmodule


// CIC_N6: one lane of the shared second CIC with N=6, R=5/10/20, pruned to an
// 18-bit output. Same scheme as cic_r5_lane, two more stages.
//
// Widths. R=20 needs 18 + 6*log2(20) = 44 bits. The input is shifted left by
// 12, 6 or 0 bits for R = 5, 10, 20, so R^6 * 2^shift is 5^6 * 2^12 at every
// rate and the value always fills the same 44-bit frame (|x| * 5^6 * 2^12 <
// 2^43). Hogenauer for R=20 and an 18-bit output allows integrators of 42, 38,
// 34, 31, 28 and 25 bits and combs of 24..20; the first integrator keeps all
// 44 (its truncation would reach DC), the others keep frame bits [43:6],
// [43:10], [43:13], [43:16], [43:19], and the combs work on [43:19] (25 bits).
// The output is frame bits [43:26], rounded: x * 5^6 / 2^14 (0.954 x, against
// 0.610 x for N=4; the N=6 FIR's gain makes up the difference).
//
// Combs. Six combs at one clock each would take 7 clocks a stream with the new
// last integrator read from the comb memory too (84 > 80 at R=5), and its
// writes share the comb memory's one write port. So the new last integrator
// goes to its own small memory (bank) when the integrators update, and each
// stream's comb run takes 6 clocks: 72 for 12 streams, from phase L + 2. Stream
// s reads bank[s] at clock 14 + 6s of the decimation frame, before the next
// decimation frame rewrites it at clock 81 + s.
module cic_r5_lane6 #(
  parameter L = 12                        // streams in this lane, 1..12
) (
  input                     clock,
  input       [3:0]         ph,
  input                     dec_frame,
  input       [1:0]         rsel,         // 0 R=5, 1 R=10, 2 R=20
`ifdef RX384_DBL
  input                     dbl,          // 8-clock frames: combs for slots 0..4 only
`endif
  input       [L*18-1:0]    in_data,
  output reg  [L*18-1:0]    out_data = {L*18{1'b0}},
  output reg                done = 1'b0
);

  localparam AW = (L > 8) ? 4 : (L > 4) ? 3 : (L > 2) ? 2 : 1;

  //--------------------------------------------------------------- integrators
  // Word: {i6 [43:19], i5 [43:16], i4 [43:13], i3 [43:10], i2 [43:6], i1 [43:0]}:
  // 25+28+31+34+38+44 = 200 bits.
  (* ramstyle = "M9K" *) reg [199:0] imem [0:(1<<AW)-1];
  reg [199:0] iq = 200'd0;
  integer k;
  initial for (k = 0; k < (1 << AW); k = k + 1) imem[k] = 200'd0;

  wire          rd_slot = (ph < L);
  wire [AW-1:0] rd_idx  = ph[AW-1:0];

  reg               upd = 1'b0;
  reg [AW-1:0]      upd_idx = {AW{1'b0}};
  reg signed [17:0] x = 18'sd0;
  reg               upd_dec = 1'b0;

  wire [17:0] in_w [0:(1<<AW)-1];
  genvar g;
  generate
    for (g = 0; g < (1 << AW); g = g + 1) begin: IN_SEL
      if (g < L) begin: USED
        assign in_w[g] = in_data[g*18 +: 18];
      end else begin: UNUSED
        assign in_w[g] = 18'd0;          // never written back: upd is low
      end
    end
  endgenerate

  always @(posedge clock) begin
    iq      <= imem[rd_idx];
    upd     <= rd_slot;
    upd_idx <= rd_idx;
    upd_dec <= dec_frame;
    x       <= in_w[rd_idx];
  end

  wire [43:0] i1 = iq[43:0];
  wire [37:0] i2 = iq[81:44];
  wire [33:0] i3 = iq[115:82];
  wire [30:0] i4 = iq[146:116];
  wire [27:0] i5 = iq[174:147];
  wire [24:0] i6 = iq[199:175];

  // The input in the 44-bit frame: x * 2^12, 2^6 or 2^0 for R = 5, 10, 20.
  wire [43:0] xs = (rsel == 2'd2) ? {{26{x[17]}}, x}
                 : (rsel == 2'd1) ? {{20{x[17]}}, x, 6'd0}
                 :                  {{14{x[17]}}, x, 12'd0};

  // All six adds use old values; each takes the one before it without the
  // bits it does not keep.
  wire [43:0] i1n = i1 + xs;
  wire [37:0] i2n = i2 + i1[43:6];
  wire [33:0] i3n = i3 + i2[37:4];
  wire [30:0] i4n = i4 + i3[33:3];
  wire [27:0] i5n = i5 + i4[30:3];
  wire [24:0] i6n = i6 + i5[27:3];

  always @(posedge clock) begin
    if (upd) imem[upd_idx] <= {i6n, i5n, i4n, i3n, i2n, i1n};
  end

  // The new last integrator of each stream, written in the decimation frame.
  (* ramstyle = "M9K" *) reg [24:0] bank [0:(1<<AW)-1];
  initial for (k = 0; k < (1 << AW); k = k + 1) bank[k] = 25'd0;
  always @(posedge clock) begin
    if (upd && upd_dec) bank[upd_idx] <= i6n;
  end

  //--------------------------------------------------------------------- combs
  // Address {stream, stage}: stage k = 1..6 holds comb k's previous input.
  // Run step ck = 0..5 is comb ck + 1; comb 1 takes bank[stream], each later
  // comb the new output of the one before it: (1 - z^-1)^6 with no delay.
  (* ramstyle = "M9K" *) reg [24:0] cmem [0:(1<<(AW+3))-1];
  reg [24:0] cq = 25'd0;
  reg [24:0] bq = 25'd0;
  initial for (k = 0; k < (1 << (AW + 3)); k = k + 1) cmem[k] = 25'd0;

  reg          crun = 1'b0;
  reg [AW-1:0] cs = {AW{1'b0}};
  reg [2:0]    ck = 3'd0;
  reg          cv = 1'b0;
  reg [AW-1:0] cs_d = {AW{1'b0}};
  reg [2:0]    ck_d = 3'd0;
  reg [24:0]   carry = 25'd0;

  // Double-rate mode: 8-clock frames, so the integrators reach slots 0..7 and
  // the combs run for slots 0..4 from phase 6 (30 clocks, inside the 40-clock
  // decimation frame; bank[s] is read by clock 7 + 6s, rewritten at 41 + s).
`ifdef RX384_DBL
  localparam LD = (L < 5) ? L : 5;
  wire [AW-1:0] clast_s = dbl ? LD - 1 : L - 1;
  wire [3:0]    cst_ph  = dbl ? LD + 1 : L + 1;
`else
  wire [AW-1:0] clast_s = L - 1;
  wire [3:0]    cst_ph  = L + 1;
`endif
  wire cstart = dec_frame && (ph == cst_ph) && !crun;
  wire clast  = crun && (cs == clast_s) && (ck == 3'd5);

  always @(posedge clock) begin
    if (cstart) begin
      crun <= 1'b1;
      cs   <= {AW{1'b0}};
      ck   <= 3'd0;
    end else if (crun) begin
      if (ck == 3'd5) begin
        ck <= 3'd0;
        cs <= cs + 1'b1;
      end else begin
        ck <= ck + 3'd1;
      end
      if (clast) crun <= 1'b0;
    end
    cq   <= cmem[{cs, ck + 3'd1}];
    bq   <= bank[cs];
    cv   <= crun;
    cs_d <= cs;
    ck_d <= ck;
  end

  wire [24:0] cin  = (ck_d == 3'd0) ? bq : carry;
  wire [24:0] diff = cin - cq;

  always @(posedge clock) begin
    if (cv) cmem[{cs_d, ck_d + 3'd1}] <= cin;
  end

  // The last comb's output (frame bits [43:19]) is registered, then rounded
  // to frame bits [43:26]: |x * 5^6 * 2^12| < 2^43, so |d6| < 2^24 and the
  // result fits after >> 7.
  reg [24:0]   d6 = 25'd0;
  reg [AW-1:0] d6_s = {AW{1'b0}};
  reg          d6_v = 1'b0;
  wire signed [24:0] drnd = $signed(d6) + 25'sd64;

  always @(posedge clock) begin
    done <= 1'b0;
    d6_v <= cv && ck_d == 3'd5;
    if (cv) begin
      carry <= diff;
      if (ck_d == 3'd5) begin
        d6   <= diff;
        d6_s <= cs_d;
      end
    end
    if (d6_v) begin
      out_data[d6_s*18 +: 18] <= drnd[24:7];
      if (d6_s == clast_s) done <= 1'b1;
    end
  end

endmodule
