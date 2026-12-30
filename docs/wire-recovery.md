# USB status and Ethernet recovery on the frozen layout

The [scheduled CAN exchange and Ethernet diagnostic](m6-autonomy.md) add error handling on the M6 netlist. Each test uses a simulated peer.

[The next experiments](autonomous-transactions.md) remove the mid-transfer USB installation for one request and demonstrate Ethernet replies with two, four or six bytes supplied at runtime. The v1.9 measurements below retain their original scope.

[Run 52396838166](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52396838166) passed all 29 cases in both RTL and gate simulation. The two status records and ARP record matched byte for byte.

These firmware experiments extend two of the 51 families. Both use the existing engines, SRAM and codec. The tests count falling edges on management chip select. Each measured window must have zero.

## USB full speed at 48 MHz

The [earlier cache](after-v17.md) needed the host to reload firmware between the last IN and status OUT. The [new pair](../sw/host/pex_usb_status.py) handles that transition itself. After SETUP the host installs a four-byte or eight-byte descriptor fragment. E0 queues copies of the entire DATA1 packet, including sync and CRC16, through the chain. A full FIFO stalls the producer. E1 can send another copy after a lost ACK. The first version put everything in E1 and needed 84 words. Sharing the work brings E1 down to 63 words and uses 12 or 18 words on E0.

The [peer](../sw/bench/rtl_status.py) sends an early ACK, a wrong address and a bad CRC5. Three IN requests must return the same bytes and DATA1 toggle. After two withheld ACKs the third ACK moves E1 into the status phase. An unpaired DATA1, a wrong OUT address and a damaged status CRC must get no reply. A valid OUT followed by an empty DATA1 must get ACK. RTL returned data after 13 clocks and the status ACK after nine, measured from the end of SE0.

This is a scheduled, address-zero read. Management SPI stays idle from installation through the final status ACK. The host still handles SETUP, installation and reinitialization. E1 halts on completion and E0 can remain blocked with queued copies. Clear both engines and FIFOs before reuse. Lost status ACKs, reset handling and arbitrary requests are outside this test. The general enumeration path is unchanged.

## Ethernet at 40 MHz

One [64-word image per engine](../sw/host/pex_arp_pair.py) serves two requester MAC addresses for the same 10.0.0.1 sender IP. The station owns 10.0.0.2. E1 accepts a 64-byte frame and forwards all 32 words to E0. It then sends a selector based on both halves of the request FCS. E0 checks the CRC residue independently. A rejection consumes the whole frame and returns a zero selector. Both engines can start again without a management command.

For a match, the selector supplies the destination and ARP target MAC prefix. E0 supplies the remaining reply words and the matching precomputed FCS. E1 inserts padding and generates Manchester transitions. Repeated address words and a byte swap in the preamble keep both programs within the memory limit.

The [Scapy peer](../sw/bench/rtl_arp_pair.py) checks six complete replies, with gaps of 436 or 437 clocks in RTL. It separately corrupts the body and each FCS half, then sends a valid frame for another IP. Each rejection must produce no high output samples and the next valid request must succeed. The peer checks all 2,304 samples of every reply, including preamble and FCS.

This is a two-entry filter. CRC collisions can match. The bench leaves room between requests and does not test truncated frames, arbitrary senders, a physical PHY or sustained traffic. ICMP still uses the older fixed image.

## Replay

Use the [frozen workflow](../.github/workflows/frozen.yaml) for the pinned netlist, cell models and comparison. For a local SRAM RTL run with Scapy 2.6.1 and the test dependencies installed, run the following from the repository root.

```sh
export PYTHONPATH="$PWD/sw:$PWD/sw/tests:$PYTHONPATH"
export PEX_CAPTURES="$(mktemp -d)"
for item in status:20.832 arp_pair:25; do
    make -C test SRAM=yes CODEC1=yes PEX_CLK_NS="${item#*:}" COCOTB_TEST_MODULES="bench.rtl_${item%:*}" COCOTB_PLUSARGS=-none || exit 1
    python3 -m cocotb_tools.check_results test/results.xml || exit 1
done
```

Compare status-4.json, status-8.json and arp-pair.json across the two modes. USB files summarize checked packets and SPI selections. Ethernet records the high sample positions. Functional gate models exclude interconnect delays.
