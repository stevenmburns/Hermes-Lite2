SIM ?= verilator
TOPLEVEL_LANG ?= verilog
PWD=$(shell pwd)
TOPDIR=$(PWD)/../../rtl

NS ?= 24
export NS
SIM_BUILD ?= sim_build_ns$(NS)

VERILOG_SOURCES += $(TOPDIR)/radio_openhpsdr1/hb_iir_shared.v

TOPLEVEL = hb_iir_shared
COMPILE_ARGS += -GNS=$(NS) -Wno-fatal -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC

GPI_IMPL := vpi
export TOPLEVEL_LANG
MODULE=test_hb_iir

include $(shell cocotb-config --makefiles)/Makefile.sim
