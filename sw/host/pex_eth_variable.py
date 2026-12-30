"""Host-free 10 Mbit/s diagnostic Ethernet reply on 40 MHz PEX.

Each request selects its own unicast peer address, two-byte token and
untagged frame size (64..1518 bytes including FCS). The reply returns
the token and fills the rest of the payload with zeros. E0 owns G19
(verdict), E1 drives G0 and receives G3. No management SPI during use.
"""
import pexasm

VALIDATOR = """.program eth_validator
.config in_shift=right out_shift=right autopull=1 pull_thresh=16 set_base=19 set_count=1

; Station 02:00:01:00:00:00 is the three little-endian words 2, 1, 0.
; G19 latches rejection until E1 samples it. Never block E1 on a bad frame.
start:    crc init
          set pins, 1
          set y, 2
dest:     out x, 16, crc
          xor x, y
          jmp !x, match
          set pins, 0
match:    jmp y--, dest

; Keep the peer address and token in four E1 FIFO slots. Reject group sources.
          out x, 16, crc
          mov isr, x
          push chain
          shl x, 15
          jmp !x, unicast
          set pins, 0
unicast:  set y, 1
peer:     out isr, 16, crc
          push chain
          jmp y--, peer

; Request EtherType 88 B5, followed by the two-byte token.
          ldy 181
          ldy 136
          out x, 16, crc
          xor x, y
          jmp !x, match3
          set pins, 0
match3:
          out isr, 16, crc
          push chain

; Tail words are FFxx for each byte including FCS. Zero is the terminator.
body:     out x, 16
          jmp !x, done
          in x, 8, crc
          jmp body
done:     crc check
          jmpf flag, ready
          set pins, 0 [3]

; E1 returns zero on rejection, or pad count minus one followed by peer and token.
ready:    irq set 4
          out y, 16
          jmpf !y, start

; Generate the reply from scratch, including the swapped MACs and type 88 B6.
          crc init
          set x, 2
dst:      out isr, 16, crc
          push chain
          jmp x--, dst
          set x, 2
src:      in x, 16, crc
          push chain
          jmp x--, src
          ldx 182
          ldx 136
          in x, 16, crc
          push chain
          out isr, 16, crc
          push chain
          mov isr, y
          push chain

; Feed the same number of zero bytes as E1 emits.
pad:      in null, 8, crc
          jmp y--, pad

; MOV CRC waits for the bit queue. Feed back the low FCS half as sent.
; In reflected order, 16 shifts expose the upper half mixed with the
; constant from 16 inverted feedback bits. XOR 0x12ff to unmix it.
fcs:      mov isr, crc
          in isr, 16, crc
          push chain
          mov x, crc
          ldy 18
          ldy 255
          xor x, y
          mov isr, x
          push chain
"""

LINE = """.program eth_line
.config in_shift=right out_shift=right jmp_pin=19 autopull=1 pull_thresh=16 cdc_ctrl=0x205 cdc_bitp=64 cdc_pins=96 cdc_sync=0xd555 cdc_smask=0xffff

; Hardware sync discards up to and including 55 D5. Forward eight
; words even on early end so E0 and E1 stay in step.
start:    codec hunt
          set y, 7
hdr:      in codec, 16
          push chain
          jmp y--, hdr

; There can be at most 1502 bytes left (1498 data + 4 FCS).
; Tag each byte with FF in the high half. Drain oversize traffic to idle.
          mov x, !null
budget:   ldy 5
          ldy 222
body:     in codec, 8
          jmpf flag, done
          in x, 8
          push chain
          jmp y--, body
          wait 1 event rxend
          jmp fail

; Reject a non-byte-aligned tail.
done:     in codec, 1
          jmpf flag, len
          jmp fail

; Y = 1497 - remaining budget = tail bytes - 5. This is the zero
; fill loop count minus one. Reject Y < 43, i.e. fewer than 64 bytes.
len:      ldx 5
          ldx 217
          sub x, y
          mov y, x
          sub x, 15
          sub x, 15
          sub x, 13
          shr x, 15
          jmp !x, finish
fail:     set y, 0

; Send the terminator, then wait for E0 to check the complete CRC.
finish:   mov isr, null
          push chain
          irq take 4
          jmpf pin, respond
reject:   set y, 0

; Return the count or zero. Drain four words in either case.
respond:  mov isr, y
          push chain
          set x, 3
replay:   out isr, 16
          jmpf !y, discard
          push chain
discard:  jmp x--, replay
          jmpf !y, start

; Wait at least the 96-bit interframe gap, then emit preamble and SFD.
          set x, 24
gap:      jmp x--, gap [15]
          ldx 85
          ldx 85
          set y, 2
pre:      mov osr, x
          out codec, 16
          jmp y--, pre
          ldx 213
          mov osr, ><x
          out codec, 16

; E0 sends eight header/token words, a counter and two FCS words.
          set x, 7
header:   out codec, 16
          jmp x--, header
          out y, 16
pad:      mov osr, null
          out codec, 8
          jmp y--, pad

; The last zero byte left OSR half full. Force a fresh FCS word.
          pull
          out codec, 16
          out codec, 16
          codec eop
          wait 1 event txidle
"""


def variable_pair():
    """Return the E0 and E1 programs with reflected Ethernet CRC and Manchester settings."""
    check, line = pexasm.assemble(VALIDATOR), pexasm.assemble(LINE)
    check.config.update(CRC_CFG=0xff, CRC_POLY_LO=0x1db7, CRC_POLY_HI=0x04c1,
                        CRC_RESID_LO=0xdd7b, CRC_RESID_HI=0xc704)
    return check, line
