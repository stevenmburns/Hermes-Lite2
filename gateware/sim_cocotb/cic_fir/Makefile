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
SIM_BUILD ?= sim_build_ns$(NS)_n$(CIC_N)

VERILOG_SOURCES += $(PWD)/tb_cic_fir.sv
VERILOG_SOURCES += $(TOPDIR)/radio_openhpsdr1/cic_fir_shared.v

TOPLEVEL = tb_cic_fir
COMPILE_ARGS += -GNS=$(NS) --timing -Wno-fatal -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC \
                -Wno-SELRANGE -Wno-UNOPTFLAT -Wno-CASEINCOMPLETE \
                +incdir+$(TOPDIR)/radio_openhpsdr1
ifeq ($(CIC_N),6)
COMPILE_ARGS += +define+CIC_N6
endif
# The coefficients are an include, which Verilator's build does not track.
CUSTOM_COMPILE_DEPS += $(wildcard $(TOPDIR)/radio_openhpsdr1/cic_fir_coefs*.vh $(TOPDIR)/radio_openhpsdr1/cic_fir_crom*.vh)

GPI_IMPL := vpi
export TOPLEVEL_LANG
MODULE=test_cic_fir

include $(shell cocotb-config --makefiles)/Makefile.sim
