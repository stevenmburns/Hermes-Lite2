SIM ?= verilator
TOPLEVEL_LANG ?= verilog
TOPDIR = $(PWD)/../../rtl
VERILOG_SOURCES += $(TOPDIR)/pa_seq.v
TOPLEVEL = pa_seq
MODULE = test_pa_seq
# Short tick so the test runs fast: TICK_CLKS clocks per 0.25 ms tick.
export TICK_CLKS ?= 8
include $(shell cocotb-config --makefiles)/Makefile.sim
