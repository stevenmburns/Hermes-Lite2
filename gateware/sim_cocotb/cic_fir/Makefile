SIM ?= verilator
TOPLEVEL_LANG ?= verilog
PWD=$(shell pwd)
TOPDIR=$(PWD)/../../rtl

NS ?= 24
export NS
RATE ?= 2
export RATE
CIC_N ?= 4
export CIC_N
# HB=1: the CIC_FIR_HB build (idea C, needs CIC_N=6): x2/5 at every rate, then hb_iir_shared.
HB ?= 0
export HB
ifeq ($(HB),1)
SIM_BUILD ?= sim_build_ns$(NS)_n$(CIC_N)_hb
else
SIM_BUILD ?= sim_build_ns$(NS)_n$(CIC_N)
endif

VERILOG_SOURCES += $(PWD)/tb_cic_fir.sv
VERILOG_SOURCES += $(TOPDIR)/radio_openhpsdr1/cic_fir_shared.v
ifeq ($(HB),1)
VERILOG_SOURCES += $(TOPDIR)/radio_openhpsdr1/hb_iir_shared.v
endif

TOPLEVEL = tb_cic_fir
COMPILE_ARGS += -GNS=$(NS) --timing -Wno-fatal -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC \
                -Wno-SELRANGE -Wno-UNOPTFLAT -Wno-CASEINCOMPLETE \
                +incdir+$(TOPDIR)/radio_openhpsdr1
ifeq ($(CIC_N),6)
COMPILE_ARGS += +define+CIC_N6
endif
ifeq ($(HB),1)
COMPILE_ARGS += +define+CIC_FIR_HB
endif
# The coefficients are an include, which Verilator's build does not track.
CUSTOM_COMPILE_DEPS += $(wildcard $(TOPDIR)/radio_openhpsdr1/cic_fir_coefs*.vh $(TOPDIR)/radio_openhpsdr1/cic_fir_crom*.vh)

GPI_IMPL := vpi
export TOPLEVEL_LANG
MODULE=test_cic_fir

include $(shell cocotb-config --makefiles)/Makefile.sim
