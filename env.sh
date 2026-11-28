# env.sh -- source this from the repo root before working:  . ./env.sh
# Activates the project's Python env (pex/, see guide/01_setup.md) and appends the
# YosysHQ OSS CAD Suite (yosys, sby, smtbmc solvers) if it is installed in ~/eda.
# System iverilog/verilator stay first on PATH.
_PEX_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)
if [ -f "$_PEX_ROOT/pex/bin/activate" ]; then . "$_PEX_ROOT/pex/bin/activate"; fi
OSS_CAD_BIN=${OSS_CAD_BIN:-$HOME/eda/oss-cad-suite/bin}
case ":$PATH:" in *":$OSS_CAD_BIN:"*) ;; *) [ -d "$OSS_CAD_BIN" ] && PATH="$PATH:$OSS_CAD_BIN" ;; esac
export PATH PEX_ROOT="$_PEX_ROOT"
