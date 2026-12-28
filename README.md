# ThresholdMonitor

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-blue)](https://github.com/TheBlueshiftHQ/ThresholdMonitor)
[![Release](https://img.shields.io/github/v/release/TheBlueshiftHQ/ThresholdMonitor)](https://github.com/TheBlueshiftHQ/ThresholdMonitor/releases)

Compact terminal system monitor with threshold coloring, top processes, and a two-column dashboard. Works on Windows and Linux.

## Features

- Two-column terminal dashboard: system metrics on the left, top processes on the right
- Threshold coloring — yellow/red for CPU, RAM, swap, disk, and temperature
- Top N processes by CPU and RAM
- Temperatures: CPU via psutil, GPU via nvidia-smi (when available)
- Configurable thresholds, colors, metrics, and refresh interval in config.json
- Error handling inside the terminal — errors are shown in the dashboard instead of a raw traceback
- One-shot mode (--once) and custom config path (--config)

## Requirements

- Python 3.9+
- psutil
- colorama (optional, for Windows ANSI colors)

## Install

pip install -r requirements.txt

## Run

python monitor.py

One-shot snapshot:

python monitor.py --once

Custom config:

python monitor.py --config path/to/config.json

## Configuration

config.json is created next to monitor.py on first run.

| Key | Description |
|---|---|
| UpdateInterval | Refresh interval in seconds |
| TopProcessCount | Number of top processes to show |
| ShowTemperatures | Enable/disable temperature section |
| ShowThresholds | Enable/disable threshold coloring |
| Thresholds | Yellow/red levels for CPU, RAM, swap, disk, temperature |
| Metrics | Enable/disable individual metric groups |
| Colors | ANSI colors used in the dashboard |

## Notes

- GPU temperature requires nvidia-smi in PATH (NVIDIA drivers).
- RAM temperature is not available via psutil on Windows and is shown as n/a.
- CPU temperature on Windows is often unavailable via psutil and is shown as n/a.
- Without colorama, the dashboard still works but without colors.

## License

MIT
