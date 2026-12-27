"""Read only offline captures reconstructed from PEX Manchester pad transitions."""
from pathlib import Path
import subprocess
import sys

EXPECTED = {
    "arp": ["Request who-has 192.0.2.2 tell 192.0.2.1"],
    "vlan": ["vlan 37", "Request who-has 192.0.2.2"],
    "lldp": ["Port ID TLV", "P0", "TTL 120s"],
    "icmp": ["ICMP echo request", "id 4660, seq 1"],
    "icmp6": ["[icmp6 sum ok]", "ICMP6, echo request", "id 4660, seq 1"],
    "dns": ["[udp sum ok]", "4660+ A? pex.test."],
    "tftp": ["[udp sum ok]", 'RRQ "demo.bin" octet'],
    "syslog": ["[udp sum ok]", "Dec 27 12:00:00 p ok"],
    "rip": ["[udp sum ok]", "RIPv2, Request", "metric: 16"],
    "coap": ["[udp sum ok]", "UDP, length 8"],
    "pause": ["Opcode Pause"],
    "eapol": ["EAPOL start (1) v2"],
    "ptp": ["PTPv2", "sync msg", "length : 44"],
}


def verify(folder):
    for name, labels in EXPECTED.items():
        path = folder / (name + ".pcap")
        result = subprocess.run(["tcpdump", "-t", "-n", "-e", "-vvv", "-r", str(path)],
                                capture_output=True, text=True, check=True, timeout=15).stdout
        path.with_suffix(".txt").write_text(result)
        if any(label not in result for label in labels) or any(
                error in result.lower() for error in ("bad cksum", "incorrect", "invalid", "[|")):
            raise ValueError(f"{name}: unexpected decode {result}")
        frame = path.read_bytes()[40:]
        # tcpdump 4.99.4 stops at UDP for CoAP. Check v1 CON GET, message ID,
        # Uri-Path option and payload length directly against the captured bytes.
        if name == "coap" and (frame[36:40] != bytes.fromhex("16330010") or
                               frame[42:50] != bytes.fromhex("40011234b3706578")):
            raise ValueError("expected CoAP GET /pex on port 5683")
        if name == "pause" and frame[14:18] != b"\0\x01\0\x20":
            raise ValueError("expected 32 pause quanta")
        print("PASS", name)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
