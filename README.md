# vban-reorder

VBAN receiver for Linux with a packet reorder buffer. PipeWire's `module-vban-recv` doesn't have one, so if your UDP packets show up out of order you get constant audio glitches. This fixes that.

## The problem

VBAN is a UDP audio streaming protocol. UDP packets can arrive out of order — this is normal, especially if your network path goes through a Thunderbolt dock, USB dock, WiFi, or really anything that isn't a direct ethernet cable.

PipeWire's VBAN receiver doesn't handle this at all. When a packet arrives out of order, it resyncs by zeroing the entire audio buffer and restarting from scratch. Every. Single. Time. The VBAN header has a frame counter that tells you exactly where each packet belongs, but the module just... doesn't use it for that. It only checks if the counter matches what it expects, and if it doesn't, it panics.

The RTP module in the same codebase handles this correctly. The VBAN module just never got the same treatment.

I filed an upstream issue to get this fixed in PipeWire itself:
**[pipewire#5145](https://gitlab.freedesktop.org/pipewire/pipewire/-/issues/5145)**

This repo is my workaround until that happens.

## What it does

It's a single Python script. No dependencies beyond the standard library.

It listens on UDP 6980, reads VBAN packets, and sorts them by frame counter before outputting raw PCM to stdout. You pipe that into `pacat` and you're done.

There are two phases:

1. **Startup** — collects 30 packets (~64ms at 48kHz), sorts them, writes them out. Builds up enough initial buffer to absorb jitter from the start.

2. **Streaming** — min-heap reorder buffer keyed on the frame counter. Packets flush in order as they become contiguous. If a gap doesn't fill in time (buffer depth exceeded), it force-flushes and moves on. Old/duplicate packets get dropped.

## Install

```bash
cp vban-receiver.py ~/.local/bin/vban-receiver.py
chmod +x ~/.local/bin/vban-receiver.py

cp vban-receiver.service ~/.config/systemd/user/vban-receiver.service
systemctl --user daemon-reload
systemctl --user enable --now vban-receiver.service
```

Make sure PipeWire's own VBAN receiver module isn't also listening on port 6980, or this won't be able to bind.

## Configuration

The `pacat` flags in the service file need to match whatever your VBAN sender is configured to. The defaults assume S16LE stereo at 48kHz, which is what VoiceMeeter defaults to:

```
--format=s16le --rate=48000 --channels=2 --latency-msec=100
```

There are two constants at the top of the script you might want to tweak:

- `REORDER_DEPTH` (default 8) — how many packets to hold in the buffer waiting for a gap to fill. 8 works for my setup where ~7% of packets arrive out of order with up to 5-7 positions of displacement. If your network is worse, bump it up.
- `PREBUF_PACKETS` (default 30) — how many packets to collect at startup before playing anything.

## My setup

- VoiceMeeter Banana on Windows sending VBAN over an HP Thunderbolt 4 Dock
- The TB4 dock multiplexes ethernet and DisplayPort over one Thunderbolt link, which causes bursty delivery and ~7% packet reordering
- Receiving on Manjaro Linux, PipeWire 1.4.10

I used [Claude Code](https://claude.ai/claude-code) to research the PipeWire source, confirm the problem, and write this script.

## License

MIT
