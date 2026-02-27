# vban-reorder

A VBAN receiver for Linux that re-orders out-of-order UDP packets before playing them back.

## Why this exists

PipeWire's built-in VBAN receiver (`module-vban-recv`) has no packet reorder buffer. If UDP packets arrive out of order — which happens all the time with Thunderbolt/USB docks, WiFi, or any busy network path — the module resyncs by zeroing its entire audio buffer. This causes constant pops, dropouts, and glitches.

I filed an issue upstream to get this fixed properly in PipeWire:
**[pipewire#5145 — module-vban-recv: no packet reorder buffer](https://gitlab.freedesktop.org/pipewire/pipewire/-/issues/5145)**

Until that gets addressed, this script is my workaround. It sits between the UDP socket and PulseAudio/PipeWire, sorts packets by their VBAN frame counter, and outputs clean PCM.

## How it works

1. **Pre-buffer phase**: Collects the first 30 packets (~64ms at 48kHz), sorts them by frame counter, and writes them out. This builds initial latency to absorb jitter.

2. **Streaming phase**: Uses a min-heap (depth 8) keyed on the VBAN frame counter. Packets are flushed in order as they become contiguous. If a packet is too late (buffer exceeded), the oldest is force-flushed. Duplicates and old packets are dropped.

The output is raw PCM on stdout, piped into `pacat` for playback.

## Requirements

- Python 3 (no external dependencies, stdlib only)
- PipeWire with PulseAudio compatibility (for `pacat`), or plain PulseAudio
- A VBAN sender (e.g., VoiceMeeter on Windows)

## Install

```bash
# Copy the script
cp vban-receiver.py ~/.local/bin/vban-receiver.py
chmod +x ~/.local/bin/vban-receiver.py

# Install the systemd user service
cp vban-receiver.service ~/.config/systemd/user/vban-receiver.service
systemctl --user daemon-reload
systemctl --user enable --now vban-receiver.service
```

## Configuration

Edit the `pacat` arguments in the service file to match your VBAN sender's settings:

| pacat flag | What it does | Default |
|---|---|---|
| `--format` | Sample format | `s16le` |
| `--rate` | Sample rate in Hz | `48000` |
| `--channels` | Channel count | `2` |
| `--latency-msec` | PulseAudio playout buffer | `100` |

You can also tune the constants at the top of `vban-receiver.py`:

| Constant | What it does | Default |
|---|---|---|
| `REORDER_DEPTH` | Max packets to hold waiting for a gap to fill | `8` |
| `PREBUF_PACKETS` | Packets to collect before starting playback | `30` |

## Tested with

- VoiceMeeter Banana (Windows) sending VBAN PCM S16LE 48kHz stereo
- Network path through an HP Thunderbolt 4 Dock (~7% packet reordering, ~30ms bursty delivery)
- Manjaro Linux, PipeWire 1.4.10, KDE Plasma 6

## License

MIT
