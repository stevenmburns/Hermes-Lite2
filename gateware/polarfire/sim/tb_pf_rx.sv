// tb_pf_rx.sv: pf_rx_top behind tb_many_rx's interface, so the many_rx
// receive tests (sim_cocotb/many_rx/test_many_rx.py) run unchanged against
// the PolarFire build: its top, the PLL model, and the behavioral NCO ROM.
//
// Differences from tb_many_rx, none visible to the receive tests:
//  - The clocks come from the PLL model (sim/pf_rx_ccc_model.v), fed with a
//    76.8 MHz reference; clk and clk_2x are its outputs.
//  - A command (cmd_rqst with cmd_addr/cmd_data) goes to pf_rx_top's byte-wide
//    loader: five bytes on the next five clocks, then cmd_load. That fits in
//    the seven clocks test_many_rx's command() takes.
//  - Reset is delayed seven clocks to match the commands' delay.
//  - pf_rx_top registers the ADC samples and the output stream once more.
//
// With PF_RX_CMD_PORTS (XBUILD=1 in the Makefile) the commands bypass the
// loader, reset is not delayed, and the top gets reset and each ADC sample one
// clock early, so its own registers bring them to the radio on the same clock
// as in tb_many_rx: the radio sees every event when tb_many_rx's does, and the
// captures can be compared bit for bit. (The radio's decimation counters run
// from power-up and are never reset, so any shift in when reset ends moves
// the output samples in time.)
//  - No transmitter (NT = 0): the TX ports are tied off and the TX tests are
//    not run.

`timescale 1ps / 1ps

module tb_pf_rx #(
  parameter NR = 12
) (
  input  logic        rst,
  input  logic        load_stim,
  input  logic        capture,
  input  logic        tx_run,
  input  logic        tx_capture,
  input  logic        ext_keydown_in,
  input  logic        ext_ptt_in,
  input  logic        qmsec_en,
  input  logic        seq_log,
  input  logic [ 5:0] cmd_addr,
  input  logic [31:0] cmd_data,
  input  logic        cmd_rqst,
  output logic        clk,
  output logic        clk_2x,
  output logic [31:0] clk_count,
  output logic [31:0] words,
  output logic [31:0] tx_samples,
  output logic [31:0] dac_words
);

  localparam STIM_LEN = 65536;

  // 76.8 MHz reference (period 13 ns, as tb_many_rx's clk)
  logic clk_ref = 1'b0;
  always #6500 clk_ref = ~clk_ref;

  initial begin
    tx_samples = 32'd0;
    dac_words  = 32'd0;
  end

  logic signed [11:0] stim [0:STIM_LEN-1];
  logic        [15:0] stim_index = 16'd0;
  logic signed [11:0] adc = 12'sd0;
  logic               rst_r = 1'b1;

  always @(posedge load_stim) $readmemh("stim.mem", stim);

  // The loader delivers a command seven clocks after cmd_rqst, where
  // tb_many_rx's radio sees it at once. Reset (for the ADC replay and the top)
  // is delayed as much, so the last frequency command still lands the same
  // number of clocks before reset ends: every NCO starts from zero together.
`ifdef PF_RX_CMD_PORTS
  wire rst_in = rst;
`else
  logic [6:0] rst_d = 7'h7f;
  always @(posedge clk) rst_d <= {rst_d[5:0], rst};
  wire rst_in = rst_d[6];
`endif
  always @(posedge clk) begin
    rst_r <= rst_in;
    if (rst_r) begin
      stim_index <= 16'd0;
      adc        <= 12'sd0;
      clk_count  <= 32'd0;
    end else begin
      stim_index <= stim_index + 16'd1;
      adc        <= stim[stim_index];
      clk_count  <= clk_count + 32'd1;
    end
  end

  // Command loader: {2'b00, addr, data}, most significant byte first.
  logic [39:0] cmd_word  = 40'd0;
  logic [ 2:0] cmd_left  = 3'd0;
  logic [ 7:0] cmd_byte  = 8'd0;
  logic        cmd_shift = 1'b0;
  logic        cmd_load  = 1'b0;
  always @(posedge clk) begin
    cmd_shift <= 1'b0;
    cmd_load  <= 1'b0;
    if (cmd_rqst) begin
      cmd_word <= {2'b00, cmd_addr, cmd_data};
      cmd_left <= 3'd5;
    end else if (cmd_left != 3'd0) begin
      cmd_byte  <= cmd_word[39:32];
      cmd_word  <= {cmd_word[31:0], 8'h00};
      cmd_shift <= 1'b1;
      cmd_left  <= cmd_left - 3'd1;
      if (cmd_left == 3'd1) cmd_load <= 1'b1;   // with the last byte's shift
    end
  end

  logic [23:0] rx_tdata;
  logic        rx_tlast, rx_tvalid;
  logic [ 1:0] rx_tuser;

`ifdef PF_RX_CMD_PORTS
  // What rst_r and adc become at the next clock, for the top to register.
  wire        [11:0] adc_next = rst_r ? 12'd0 : stim[stim_index];
`endif

  pf_rx_top #(.NR(NR)) dut (
    .clk_ref  (clk_ref),
`ifdef PF_RX_CMD_PORTS
    .rst      (rst_in),
    .adc      (adc_next),
    .cmd_addr   (cmd_addr),
    .cmd_data   (cmd_data),
    .cmd_rqst_in(cmd_rqst),
`else
    .rst      (rst_r),
    .adc      (adc),
`endif
    .cmd_byte (cmd_byte),
    .cmd_shift(cmd_shift),
    .cmd_load (cmd_load),
    .rx_tdata (rx_tdata),
    .rx_tvalid(rx_tvalid),
    .rx_tlast (rx_tlast),
    .rx_tuser (rx_tuser)
  );

  assign clk    = dut.clk;
  assign clk_2x = dut.clk_2x;

  // Upstream capture, as tb_many_rx writes it.
  integer fd = 0;
  initial words = 32'd0;
  always @(posedge capture) begin
    fd = $fopen("rx_stream.bin", "wb");
    words = 32'd0;
  end
  always @(negedge capture) begin
    if (fd != 0) $fclose(fd);
    fd = 0;
  end

  always @(posedge clk) begin
    if (capture && fd != 0 && rx_tvalid) begin
      $fwrite(fd, "%u", {8'h00, rx_tdata});
      $fwrite(fd, "%u", {clk_count[29:0], rx_tlast, 1'b1});
      words <= words + 32'd1;
    end
  end

endmodule
