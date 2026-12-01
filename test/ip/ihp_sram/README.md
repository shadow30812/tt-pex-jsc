# IHP SRAM simulation models

Copied unchanged from [IHP-Open-PDK](https://github.com/IHP-GmbH/IHP-Open-PDK)
`ihp-sg13g2/libs.ref/sg13g2_sram/verilog/` at commit `87d87d893bf6`, Apache License 2.0
(header in each file). `ihp-sg13cmos5l` uses the same SRAM library.

Used only by simulation with the SRAM IMEM (`SRAM=yes` in `test/Makefile`,
`PEX_SRAM=1` for lockstep and unit tests). Hardening uses the macro's LEF/GDS/lib, not
these files ([docs/sram.md](../../../docs/sram.md)).
