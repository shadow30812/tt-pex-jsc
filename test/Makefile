# Makefile
# See https://docs.cocotb.org/en/stable/quickstart.html for more info

# defaults
SIM ?= icarus
FST ?= -fst # Use more efficient FST format

# Gate simulation follows the physical constraint. Keep the 27 ns RTL regressions.
ifeq ($(GATES),yes)
export PEX_CLK_NS := $(shell python3 -c 'import json; print(json.load(open("../src/config.json"))["CLOCK_PERIOD"])')
endif
export PEX_CLK_NS ?= 27
# The submitted gate-level build has a codec. Its testbench also probes the register.
export PEX_TEST_CODEC := $(if $(filter yes,$(CODEC) $(CODEC1) $(GATES)),1,0)
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(CURDIR)/../src
PROJECT_SOURCES = tt_um_shadow30812_pex.v pex_reset_sync.v pex_host_spi.v pex_csr.v pex_engine.v pex_imem.v pex_fifo.v pex_clkdiv.v pex_crc.v pex_pins.v pex_codec.v sram_bb.v

ifneq ($(GATES),yes)

# RTL simulation:
SIM_BUILD				= sim_build/rtl
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))

else

# Gate level simulation:
SIM_BUILD				= sim_build/gl
COMPILE_ARGS    += -DGL_TEST
COMPILE_ARGS    += -DFUNCTIONAL
COMPILE_ARGS    += -DSIM
# Cell models for the PDK in $(PDK) (ihp-sg13cmos5l or ihp-sg13g2), e.g. sg13cmos5l_stdcell.v
PDK ?= ihp-sg13cmos5l
PDK_CELL_PREFIX = $(patsubst ihp-%,%,$(PDK))
PDK_LIBS_REF = $(PDK_ROOT)/$(PDK)/libs.ref
VERILOG_SOURCES += $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_io/verilog/$(PDK_CELL_PREFIX)_io.v
# Newer PDK versions ship the UDP (user-defined primitive) models in a separate file
VERILOG_SOURCES += $(wildcard $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_stdcell/verilog/$(PDK_CELL_PREFIX)_udp.v)
VERILOG_SOURCES += $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_stdcell/verilog/$(PDK_CELL_PREFIX)_stdcell.v

# this gets copied in by the GDS action workflow
VERILOG_SOURCES += $(CURDIR)/gate_level_netlist.v

endif

# Allow sharing configuration between design and testbench via `include`:
# IHP's behavioural model of the SRAM macro. SIM skips its blackbox in src/sram_bb.v.
SRAM_MODEL = $(CURDIR)/ip/ihp_sram/RM_IHPSG13_1P_64x16_c2.v $(CURDIR)/ip/ihp_sram/RM_IHPSG13_1P_core_behavioral.v

# SRAM=yes (RTL): IMEM in the SRAM macro instead of flip-flops
ifeq ($(SRAM),yes)
SIM_BUILD       := $(SIM_BUILD)_sram
COMPILE_ARGS    += -DPEX_SRAM -DFUNCTIONAL -DSIM
VERILOG_SOURCES += $(SRAM_MODEL)
endif

# Gate level: a netlist hardened with the SRAM instantiates the macro, so always add its model
ifeq ($(GATES),yes)
COMPILE_ARGS    += -DSIM
VERILOG_SOURCES += $(SRAM_MODEL)
endif

# CODEC=yes: build the line codec into every engine (isa.md 13)
ifeq ($(CODEC),yes)
SIM_BUILD       := $(SIM_BUILD)_codec
COMPILE_ARGS    += -DPEX_CODEC
endif
# CODEC1=yes: the line codec in engine 1 only, and no CRC unit in engine 1 (docs/codec.md)
ifeq ($(CODEC1),yes)
SIM_BUILD       := $(SIM_BUILD)_codec1
COMPILE_ARGS    += -DPEX_CODEC1
endif

COMPILE_ARGS 		+= -I$(SRC_DIR)

# Include the testbench sources:
VERILOG_SOURCES += $(CURDIR)/tb.v
TOPLEVEL = tb

# List test modules to run, separated by commas and without the .py suffix:
COCOTB_TEST_MODULES = test,test_pairs,test_reset,test_host
ifeq ($(GATES),yes)
ifeq ($(PEX_CLK_NS),20.832)
export PYTHONPATH := $(abspath ../sw):$(PYTHONPATH)
COCOTB_TEST_MODULES := $(COCOTB_TEST_MODULES),test_usb_fs_line,test_usb_fs_device,test_spi_modes,test_uart_spi_bridge,bench.rtl_extra_pins
endif
endif

# cocotb's recipes interpolate the filter into a shell assignment. Pass it
# via the environment so regex metacharacters reach cocotb intact.
ifneq ($(COCOTB_TEST_FILTER),)
export PEX_TEST_FILTER := $(value COCOTB_TEST_FILTER)
override COCOTB_TEST_FILTER := $$PEX_TEST_FILTER
endif

# include cocotb's make rules to take care of the simulator setup
include $(shell cocotb-config --makefiles)/Makefile.sim
