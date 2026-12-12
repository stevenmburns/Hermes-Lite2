# Makefile: the 75.50 receive chain on PolarFire SoC, for size and timing.
#
# On the machine with Libero:
#   make pnr                         MPFS095T (the Discovery Kit's die), 12 receivers
#   make pnr DIE=MPFS160T PKG=FCVG484 NR=8
#   make synth ...                   synthesis only
#   make report                      the last run's summary
# From another machine (copies gateware/rtl and gateware/polarfire, then runs there):
#   make remote BUILD_HOST=skylake TARGET=pnr NR=12
#
# Libero's free licence offers MPFS025T/095T/160T only.

DIE   ?= MPFS095T
PKG   ?= FCSG325
SPEED ?= -1
NR    ?= 12
NAME  ?= $(DIE)_nr$(NR)
BUILD := build/$(NAME)
# The 75.50 build's macros (variants/hl2b5up_cicfir12_hb/hermeslite.qsf) less
# USE_ALTSYNCRAM, so the NCO's coarse ROM is the behavioral $readmemb one.
DEFINES := CIC_SHARED CIC_FIR CIC_N6 CIC_FIR_HB

LIBERO_HOME ?= /usr/local/microchip/Libero_SoC_2026.1
LIBERO      ?= $(LIBERO_HOME)/Libero_SoC/Designer/bin/libero
export DISPLAY ?= :99
export LM_LICENSE_FILE ?= 1702@$(shell hostname)
export SALT_LICENSE_SERVER ?= 1702@$(shell hostname)

RTL := $(abspath ../rtl)
PF  := $(abspath .)
# The 75.50 receive chain under radio.v (as sim_cocotb/many_rx, CHAIN=cicfirhb)
HL2_SRCS := $(addprefix $(RTL)/, nco/mix2.v nco/nco2.v nco/sincos.v nco/coarserom.v nco/finerom.v \
    primitives/sim/multipliers.v radio_openhpsdr1/cic.v radio_openhpsdr1/cic_comb.v \
    radio_openhpsdr1/cic_integrator.v radio_openhpsdr1/receiver_ciconly.v \
    radio_openhpsdr1/cic_fir_shared.v radio_openhpsdr1/hb_iir_shared.v)

BUILD_HOST ?= skylake
REMOTE_DIR ?= storage/hl2-polarfire
TARGET     ?= pnr

.PHONY: synth pnr report remote clean
synth pnr:
	rm -rf $(BUILD) && mkdir -p $(BUILD)
	cp libero/build.tcl $(BUILD)/
	# Libero's own parser picks the files Synplify gets, and it knows no macros
	# but those in the source. So the HL2 sources go in as one file, hl2_rx.v:
	# the 75.50 macros, then an `include of each source. radio.v is a copy that
	# declares as logic the outputs it drives from always blocks (Quartus
	# accepts them as nets; Libero does not).
	sed -E -f libero/radio_logic.sed $(RTL)/radio_openhpsdr1/radio.v > $(BUILD)/radio.v
	! grep -nE '^output +[^lrw ]' $(BUILD)/radio.v
	printf '`define %s 1\n' $(DEFINES) > $(BUILD)/hl2_rx.v
	printf '`include "%s"\n' $(abspath $(BUILD))/radio.v $(HL2_SRCS) >> $(BUILD)/hl2_rx.v
	cd $(BUILD) && $(LIBERO) SCRIPT:build.tcl "SCRIPT_ARGS:$(DIE) $(PKG) $(SPEED) $(NR) $@ $(RTL) $(PF)" \
	    LOGFILE:build.log >build.out 2>&1 || true
	@grep -h "^BUILD" $(BUILD)/build.log || true
	@grep -q "^BUILD finished" $(BUILD)/build.log || { echo "Build failed: see $(BUILD)/build.log"; exit 1; }
	$(MAKE) --no-print-directory report NAME=$(NAME)

report:
	@python3 tools/report.py $(BUILD)

remote:
	ssh $(BUILD_HOST) mkdir -p $(REMOTE_DIR)/gateware
	rsync -a --delete --exclude build ../rtl ../polarfire $(BUILD_HOST):$(REMOTE_DIR)/gateware/
	ssh $(BUILD_HOST) "cd $(REMOTE_DIR)/gateware/polarfire && make $(TARGET) DIE=$(DIE) PKG=$(PKG) SPEED=$(SPEED) NR=$(NR)"

clean:
	rm -rf build
