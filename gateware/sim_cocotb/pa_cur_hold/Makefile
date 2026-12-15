SIM ?= verilator
TOPLEVEL_LANG ?= verilog
TOPDIR = $(PWD)/../../rtl
VERILOG_SOURCES += $(TOPDIR)/pa_cur_hold.v
TOPLEVEL = pa_cur_hold
MODULE = test_pa_cur_hold
# Short millisecond so the test runs fast: MS_CLKS clocks per msec_pulse.
export MS_CLKS ?= 20
include $(shell cocotb-config --makefiles)/Makefile.sim
