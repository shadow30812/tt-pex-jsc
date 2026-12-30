`timescale 1ns / 1ps
// Bind two copies of the unchanged public pin harness, including separate
// management ports. The cocotb resolver supplies each chip's G3 input.
module can_pair;
    tb source_node();
    tb sink_node();
endmodule
