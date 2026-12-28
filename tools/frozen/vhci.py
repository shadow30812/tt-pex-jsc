"""Disposable Linux runner only. Attach a full-speed loopback device on port zero."""
import socket
import sys
import time
from pathlib import Path

root = Path('/sys/devices/platform/vhci_hcd.0')
with socket.create_connection(('127.0.0.1', int(sys.argv[1]))) as sock:
    (root/'attach').write_text(f'0 {sock.fileno()} 65537 2')
    try:
        for _ in range(600):
            for vid in Path('/sys/bus/usb/devices').glob('*/idVendor'):
                try:
                    if (vid.read_text().strip() == 'ffff' and
                            (vid.parent/'idProduct').read_text().strip() == '0001' and
                            (vid.parent/'bConfigurationValue').read_text().strip() == '1'):
                        print('Linux configured', vid.parent, flush=True)
                        sys.exit(0)
                except FileNotFoundError:
                    pass
            time.sleep(.1)
        sys.exit('configuration timeout')
    finally:
        (root/'detach').write_text('0')
