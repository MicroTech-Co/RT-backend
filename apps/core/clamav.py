"""Minimal clamd client (INSTREAM over TCP)."""

import socket
import struct

from django.conf import settings

CHUNK_SIZE = 1024 * 1024


class ScanUnavailable(Exception):
    """clamd can't be reached — the task is retried later."""


class ScanTooLarge(Exception):
    """File exceeds clamd's StreamMaxLength."""


def scan_file(path):
    """Return (is_clean, signature_or_None)."""
    try:
        with socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=settings.CLAMAV_TIMEOUT) as sock:
            sock.sendall(b'zINSTREAM\0')
            with open(path, 'rb') as fh:
                while chunk := fh.read(CHUNK_SIZE):
                    sock.sendall(struct.pack('!L', len(chunk)) + chunk)
            sock.sendall(struct.pack('!L', 0))
            reply = b''
            while not reply.endswith(b'\0'):
                data = sock.recv(4096)
                if not data:
                    break
                reply += data
    except OSError as exc:
        raise ScanUnavailable(str(exc)) from exc

    result = reply.decode(errors='replace').strip('\0').strip()
    if result.endswith('OK'):
        return True, None
    if result.endswith('FOUND'):
        return False, result.split(':', 1)[-1].replace('FOUND', '').strip()
    if 'size limit' in result.lower():
        raise ScanTooLarge(result)
    raise ScanUnavailable(result or 'Empty reply from clamd')
