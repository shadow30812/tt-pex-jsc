"""Conservative classification by decoded operand and configured pin width."""
from pathlib import Path
import json
from collections import Counter
from mutate import firmware

base=Path(__file__).parent
results=json.loads((base/'survivors.json').read_text())
original=json.loads((base/'faults.json').read_text())
assert [(x['row'],x['bit']) for x in results]==[(r['row'],b) for r in original for b in r['survivors']]
counts=Counter()
for item in results:
    fw=firmware('held%d'%item['row'])
    word=fw.words[item['word']]
    bit=item['bit']%16
    if item['first_failure']!='survived':
        counts['newly detected']+=1
    elif word>>12==13 and (word>>6)&3!=2 and bit<6:
        counts['unused timer immediate']+=1
    elif word>>12==15 and word&255==0 and bit<5:
        counts['unused NOP argument']+=1
    elif word>>12==7 and (word>>5)&7 in (0,3) and 1<=bit<=4 and fw.config['PINCTRL1']&0xe0==32:
        counts['outside one-bit SET window']+=1
    else:
        counts['unclassified']+=1
print(dict(counts))
