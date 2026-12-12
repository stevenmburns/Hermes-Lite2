# The many_rx receive tests (../../sim_cocotb/many_rx/test_many_rx.py, unchanged)
# against pf_rx_top: the PolarFire build's top, PLL model and behavioral NCO ROM,
# with the 75.50 receive chain (CHAIN=cicfirhb).
#
#   make            NR=12
#   make NR=4

SIM ?= verilator
TOPLEVEL_LANG ?= verilog
PWD := $(shell pwd)
RTL := $(abspath $(PWD)/../../rtl)
MANY_RX := $(abspath $(PWD)/../../sim_cocotb/many_rx)

NR ?= 12
CHAIN := cicfirhb
export NR CHAIN

# The four receive tests run; the others skip themselves here (the TX ones
# need TX, cross-build XBUILD, the shared-CIC comparison CHAIN=cicshared).

SIM_BUILD ?= sim_build_nr$(NR)$(if $(filter 1,$(XBUILD)),_xbuild)

# XBUILD=1: test_cross_build_capture alone, with the top's direct command port
# (see tb_pf_rx.sv); `make compare` checks it bit for bit against many_rx.
ifeq ($(XBUILD),1)
COMPILE_ARGS += +define+PF_RX_CMD_PORTS=1
export XBUILD
COCOTB_TEST_FILTER := test_cross_build_capture
export COCOTB_TEST_FILTER
endif

COMPILE_ARGS += -GNR=$(NR)
COMPILE_ARGS += +define+CIC_SHARED=1 +define+CIC_FIR=1 +define+CIC_N6=1 +define+CIC_FIR_HB=1
COMPILE_ARGS += +incdir+$(RTL) +incdir+$(RTL)/radio_openhpsdr1
COMPILE_ARGS += --timing -Wno-fatal -Wno-PROCASSWIRE -Wno-WIDTHEXPAND \
                -Wno-WIDTHTRUNC -Wno-CASEINCOMPLETE -Wno-IMPLICIT \
                -Wno-MULTIDRIVEN -Wno-UNOPTFLAT -Wno-PARAMNODEFAULT -Wno-TIMESCALEMOD

VERILOG_SOURCES += $(PWD)/tb_pf_rx.sv
VERILOG_SOURCES += $(PWD)/pf_rx_ccc_model.v
VERILOG_SOURCES += $(PWD)/../rtl/pf_rx_top.v
VERILOG_SOURCES += $(RTL)/radio_openhpsdr1/radio.v
VERILOG_SOURCES += $(addprefix $(RTL)/, nco/mix2.v nco/nco2.v nco/sincos.v nco/coarserom.v nco/finerom.v \
    primitives/sim/multipliers.v radio_openhpsdr1/cic.v radio_openhpsdr1/cic_comb.v \
    radio_openhpsdr1/cic_integrator.v radio_openhpsdr1/receiver_ciconly.v \
    radio_openhpsdr1/cic_fir_shared.v radio_openhpsdr1/hb_iir_shared.v)
CUSTOM_COMPILE_DEPS += $(wildcard $(RTL)/radio_openhpsdr1/cic_fir_crom_hb.vh $(RTL)/radio_openhpsdr1/cic_fir_coefs_n6.vh)

TOPLEVEL = tb_pf_rx
MODULE = test_many_rx
export PYTHONPATH := $(MANY_RX):$(PYTHONPATH)
GPI_IMPL := vpi

# The behavioral ROMs read these with $readmemb, from the run directory.
CUSTOM_SIM_DEPS += rom_images.stamp

include $(shell cocotb-config --makefiles)/Makefile.sim

rom_images.stamp: $(RTL)/nco/sincos_coarse.txt $(RTL)/nco/sin_fine.txt
	cp $^ .
	touch $@

# Bit-for-bit comparison with the HL2 bench: the same cross-build captures from
# sim_cocotb/many_rx (CHAIN=cicfirhb, NR=12) and from this bench.
.PHONY: compare
compare:
	$(MAKE) -C $(MANY_RX) CHAIN=cicfirhb NR=12 XBUILD=1 COCOTB_TEST_FILTER=test_cross_build_capture
	$(MAKE) NR=12 XBUILD=1
	for k in 0 1; do cp xbuild_cicfirhb_nr12_capture$$k.npy xbuild_pf_nr12_capture$$k.npy; \
	  cp $(MANY_RX)/xbuild_cicfirhb_nr12_capture$$k.npy .; done
	python3 $(MANY_RX)/compare_builds.py cicfirhb_nr12 pf_nr12
