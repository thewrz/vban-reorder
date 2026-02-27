#!/usr/bin/env python3
"""
VBAN receiver with packet reorder buffer.
Sorts out-of-order packets by frame counter before outputting PCM.
"""
import socket
import sys
import signal
import os
import struct
import heapq

VBAN_HEADER_SIZE = 28
MAGIC = b"VBAN"

# Reorder buffer: hold packets for this many frame slots before flushing
# With ~7% reorder rate and max displacement of ~5 frames, 8 slots is safe
REORDER_DEPTH = 8


def main():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 2097152)
    sock.bind(("0.0.0.0", 6980))

    fd = sys.stdout.buffer.fileno()

    # Phase 1: pre-buffer to fill reorder queue and build initial latency
    PREBUF_PACKETS = 30  # ~30 * 103/48000 = ~64ms at 48kHz
    prebuf = []
    for _ in range(PREBUF_PACKETS):
        data = sock.recv(4096)
        if len(data) > VBAN_HEADER_SIZE and data[:4] == MAGIC:
            fc = struct.unpack("<I", data[24:28])[0]
            pcm = data[VBAN_HEADER_SIZE:]
            prebuf.append((fc, pcm))

    # Sort pre-buffer by frame counter and write
    prebuf.sort(key=lambda x: x[0])
    for fc, pcm in prebuf:
        os.write(fd, pcm)

    next_expected = prebuf[-1][0] + 1 if prebuf else 0

    # Phase 2: streaming with reorder buffer
    # Use a min-heap keyed by frame counter
    reorder_buf = []
    dropped = 0

    while True:
        try:
            data = sock.recv(4096)
            if len(data) <= VBAN_HEADER_SIZE or data[:4] != MAGIC:
                continue

            fc = struct.unpack("<I", data[24:28])[0]
            pcm = data[VBAN_HEADER_SIZE:]

            # Skip old/duplicate packets
            if fc < next_expected:
                dropped += 1
                continue

            heapq.heappush(reorder_buf, (fc, pcm))

            # Flush all packets that are in order from the front
            while reorder_buf and reorder_buf[0][0] == next_expected:
                _, out_pcm = heapq.heappop(reorder_buf)
                os.write(fd, out_pcm)
                next_expected += 1

            # If buffer is too deep, force flush the oldest
            # (we've waited long enough for the missing packet)
            while len(reorder_buf) > REORDER_DEPTH:
                out_fc, out_pcm = heapq.heappop(reorder_buf)
                os.write(fd, out_pcm)
                next_expected = out_fc + 1
                # Flush any now-contiguous packets
                while reorder_buf and reorder_buf[0][0] == next_expected:
                    _, out_pcm = heapq.heappop(reorder_buf)
                    os.write(fd, out_pcm)
                    next_expected += 1

        except (BrokenPipeError, KeyboardInterrupt):
            break


if __name__ == "__main__":
    main()
