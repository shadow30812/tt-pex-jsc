"""Convert an observed Pi window to VCD without filling in unseen transitions."""
import json
import sys
from pathlib import Path

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
row = rows[int(sys.argv[2])]
print("""$timescale 1ns $end
$scope module pi $end
$var wire 1 ! sck_copy $end
$var wire 1 " mosi_then_miso $end
$upscope $end
$enddefinitions $end""")
for t, clk, bit in row['changes']:
    print(f'#{t}\n{clk}!\n{bit}"')
print('#' + str(row['window_ns']))
