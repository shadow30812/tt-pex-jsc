# RM_IHPSG13_1P_64x16_c2

IHP SRAM macro, 64 words x 16 bits, single port: one per engine as the instruction memory
(`pex_imem` IMPL = "SRAM", guide/08_sram.md). 236.8 x 64.36 um, metal up to Metal4.

Files copied unchanged from [IHP-Open-PDK](https://github.com/IHP-GmbH/IHP-Open-PDK)
`ihp-sg13g2/libs.ref/sg13g2_sram/{lef,gds,lib}/` at commit `87d87d893bf6`,
Apache License 2.0. `ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram` is a link to the same library.
Kept in the repo so the build does not depend on which PDK version the CI installs.
