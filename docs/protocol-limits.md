# What the pin tests leave open

The [gateway](../fpga/gateway/README.md) reads one of three JEDEC identification bytes per selection. No arbitrary flash read, mid-bit cancellation or direct SPI probe is claimed. The [compiler](partition.md) checks a restricted grammar with explicit initial conditions.

[Follow-up tests](recovery.md) cover queued USB replies during reset and a full-frame Ethernet CRC-32 check on the same layout.

The [protocol matrix](protocols.md) lists the evidence for each operation.
These are possible extensions. None counts toward the passing tests.

| Interface | Next change on the existing chip | Test that would demonstrate it |
| --- | --- | --- |
| USB full speed | Keep the four-clock loop. The [extended service](usb_full_speed.md) handles selected requests and STALL recovery. The [idle reset test](frozen-challenges.md#linux-as-usb-host) uses SPI. [Recovery tests](recovery.md) cover queued replies, a pending address and STALL. The [short-read cache](after-v17.md) survives two missed ACKs. General reads still need SPI. Mid-symbol reset remains open. | Reset after SET_ADDRESS, enumerate again at zero, reject unsupported requests and recover on the next SETUP. Measure turnaround under service delays. |
| Ethernet | The [one-shot sender](packet-replay.md) now accepts 54 payload bytes. [ARP and echo](recovery.md) check CRC-32 and reject stale FCS in the tested frames. The [repeat programs](after-v17.md) each answer three identical requests without a reload. A rejected frame may require a restart. | Vary addresses, lengths and payloads. Inject a bad FCS, a short frame and a late refill. Keep the digital Manchester tests separate from a physical 10BASE-T link. |
| ADB, DALI, RC5 and SIRC | Extend the [single-frame tests](after-v17.md) to include ADB replies, DALI backward frames and infrared repeats. | Measure turnaround, idle gaps and behavior when a peer stays silent. |
| CAN | Extend the [GPIO contender](autonomous-transactions.md) with resynchronization and error counters. | Vary the clock rates of two contenders and verify that the loser releases the bus. Check recovery after repeated missing ACKs. |
| I²C | The [reader](register-reads.md) assumes one controller and waits indefinitely for SCL. The [guard](field-interfaces.md) rejects held-low lines. The [bus clear](bus-recovery.md) bounds recovery on an exclusive bus. Add START/STOP tracking and a bounded retry policy. | Start while another controller owns the bus, release it, then repeat with SDA held low. |
| Streaming outputs | Measure the host refill deadline and report underruns. | Sweep the gap between SPI writes and check the first missed sample on the pins. |
| Device commands | Add readback and negative replies before expanding the command list. | Check a wrong ID, delayed readiness and corrupted replies against an independent target model. |

Firmware and host service can extend the digital tests. Electrical compliance,
real host interoperability and operation with physical transceivers still
need external equipment. A faster layout alone cannot establish those results.
