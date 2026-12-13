SIM ?= verilator
TOPLEVEL_LANG ?= verilog
PWD=$(shell pwd)
TOPDIR=$(PWD)/../../rtl
PYTHON ?= python3

FRAMES ?= 3000
STIM_LEN = $(shell echo $$(( $(FRAMES) * 16 )))
export FRAMES
# DBL=0 or DBL=1 builds with RX384_DBL and drives dbl low or high (R=16 or
# R=8, see model.py); unset builds without the option, as before.
DBL ?=
export DBL
ifneq ($(DBL),)
SIM_BUILD ?= sim_build_dbl$(DBL)
DBL_ARGS = +define+RX384_DBL=1 -GDBL=$(DBL)
endif
SIM_BUILD ?= sim_build

# The receiver under test; RX_V lets a candidate file stand in for it.
RX_V ?= $(TOPDIR)/radio_openhpsdr1/receiver_ciconly.v

VERILOG_SOURCES += $(PWD)/tb_cic_s1.sv
VERILOG_SOURCES += $(RX_V)
VERILOG_SOURCES += $(TOPDIR)/radio_openhpsdr1/cic_comb.v
VERILOG_SOURCES += $(TOPDIR)/radio_openhpsdr1/cic_integrator.v

TOPLEVEL = tb_cic_s1
COMPILE_ARGS += -GSTIM_LEN=$(STIM_LEN) +define+CIC_SHARED=1 $(DBL_ARGS) \
                --timing -Wno-fatal -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC

GPI_IMPL := vpi
export TOPLEVEL_LANG
MODULE=test_cic_s1

# stim.mem is read at time 0, so it is written before every run. The rule
# follows the include so that cocotb's target stays the default.
CUSTOM_SIM_DEPS += stim

include $(shell cocotb-config --makefiles)/Makefile.sim

.PHONY: stim
stim:
	FRAMES=$(FRAMES) $(PYTHON) model.py

clean::
	rm -f stim.mem out.txt
