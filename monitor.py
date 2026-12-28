#!/usr/bin/env python3
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import timedelta

try:
    import psutil
except ImportError:
    psutil = None

try:
    from colorama import init
    init(autoreset=True)
    HAS_COLOR = True
except ImportError:
    HAS_COLOR = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG = {
    "UpdateInterval": 2,
    "TopProcessCount": 5,
    "ShowTemperatures": True,
    "ShowThresholds": True,
    "Thresholds": {
        "CPU_Yellow": 70, "CPU_Red": 90,
        "RAM_Yellow": 70, "RAM_Red": 90,
        "Swap_Yellow": 50, "Swap_Red": 80,
        "Disk_Yellow": 80, "Disk_Red": 95,
        "Temp_Yellow": 70, "Temp_Red": 85,
    },
    "Metrics": {
        "CPU": True,
        "RAM": True,
        "Swap": True,
        "Disk": True,
        "DiskIO": True,
        "Net": True,
        "Uptime": True,
        "Processes": True,
        "Battery": True,
        "PerCore": True,
        "DiskPerPart": True,
    },
    "Colors": {
        "Reset": "\x1b[0m",
        "Text": "\x1b[38;2;201;209;217m",
        "Dim": "\x1b[38;2;102;102;102m",
        "Yellow": "\x1b[38;2;212;160;23m",
        "Red": "\x1b[38;2;217;83;79m",
        "Green": "\x1b[38;2;80;200;120m",
    },
}


def ensure_config():
    if not os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    def merge(dst, src):
        for k, v in src.items():
            if isinstance(v, dict):
                dst.setdefault(k, {})
                merge(dst[k], v)
            else:
                dst.setdefault(k, v)

    merge(cfg, DEFAULT_CONFIG)
    return cfg


def top_processes(metric, count):
    procs = []
    for p in psutil.process_iter(["name", "cpu_percent", "memory_info"]):
        try:
            if metric == "cpu":
                val = p.info["cpu_percent"] or 0
            else:
                val = p.info["memory_info"].rss if p.info["memory_info"] else 0
            procs.append((val, p.info["name"] or "?"))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    procs.sort(reverse=True)
    return procs[:count]


def human_time(seconds):
    return str(timedelta(seconds=int(seconds))).split(".")[0]


def human_bytes(n):
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


def c(text, tag, cfg):
    if not HAS_COLOR or not tag:
        return text
    C = cfg["Colors"]
    return C.get(tag, "") + text + C.get("Reset", "")


def tag_for(value, yellow, red, show):
    if not show:
        return None
    if value >= red:
        return "Red"
    if value >= yellow:
        return "Yellow"
    return None


def get_cpu_temp():
    try:
        temps = psutil.sensors_temperatures()
        if not temps:
            return None
        for key in ("coretemp", "k10temp", "cpu_thermal", "acpitz"):
            if key in temps and temps[key]:
                return temps[key][0].current
        for entries in temps.values():
            for e in entries:
                if e.current:
                    return e.current
    except Exception:
        pass
    return None


def get_nvidia_info():
    info = []
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
        for line in out.strip().splitlines():
            parts = [x.strip() for x in line.split(",")]
            if len(parts) == 5:
                info.append({
                    "name": parts[0],
                    "temp": float(parts[1]),
                    "util": float(parts[2]),
                    "mem_used": float(parts[3]),
                    "mem_total": float(parts[4]),
                })
    except Exception:
        pass
    return info


def section_header(title, cfg):
    return c(f"[{title}]", "Dim", cfg)


def build_system_lines(cfg, state):
    th = cfg["Thresholds"]
    show_thr = cfg["ShowThresholds"]
    m = cfg["Metrics"]
    lines = []

    if m.get("CPU"):
        cpu = psutil.cpu_percent(interval=None)
        lines.append(c("CPU", "Dim", cfg) + " " + c(f"{cpu:.0f}%", tag_for(cpu, th["CPU_Yellow"], th["CPU_Red"], show_thr), cfg))
        if m.get("PerCore"):
            cores = psutil.cpu_percent(percpu=True)
            lines.append("  " + " ".join(f"{x:.0f}%" for x in cores))
        freq = psutil.cpu_freq()
        if freq:
            lines.append(f"  {freq.current:.0f} MHz")

    if m.get("RAM"):
        ram = psutil.virtual_memory()
        lines.append(c("RAM", "Dim", cfg) + " " + c(f"{ram.percent:.0f}%", tag_for(ram.percent, th["RAM_Yellow"], th["RAM_Red"], show_thr), cfg) + f" {human_bytes(ram.used)}/{human_bytes(ram.total)}")

    if m.get("Swap"):
        sw = psutil.swap_memory()
        lines.append(c("Swap", "Dim", cfg) + " " + c(f"{sw.percent:.0f}%", tag_for(sw.percent, th["Swap_Yellow"], th["Swap_Red"], show_thr), cfg) + f" {human_bytes(sw.used)}/{human_bytes(sw.total)}")

    if m.get("Disk"):
        if m.get("DiskPerPart"):
            for part in psutil.disk_partitions():
                try:
                    usage = psutil.disk_usage(part.mountpoint)
                except Exception:
                    continue
                lines.append(c(f"Disk {part.device}", "Dim", cfg) + " " + c(f"{usage.percent:.0f}%", tag_for(usage.percent, th["Disk_Yellow"], th["Disk_Red"], show_thr), cfg) + f" {human_bytes(usage.used)}/{human_bytes(usage.total)}")
        else:
            usage = psutil.disk_usage("C:\\" if os.name == "nt" else "/")
            lines.append(c("Disk", "Dim", cfg) + " " + c(f"{usage.percent:.0f}%", tag_for(usage.percent, th["Disk_Yellow"], th["Disk_Red"], show_thr), cfg) + f" {human_bytes(usage.used)}/{human_bytes(usage.total)}")

    if m.get("DiskIO"):
        dio = psutil.disk_io_counters()
        if dio and state["disk"]:
            r = (dio.read_bytes - state["disk"].read_bytes) / 1024 / 1024
            w = (dio.write_bytes - state["disk"].write_bytes) / 1024 / 1024
            lines.append(c("IO", "Dim", cfg) + f" R {c(f'{r:.1f}', 'Green', cfg)} W {c(f'{w:.1f}', 'Green', cfg)} MB/s")
        state["disk"] = dio

    if m.get("Net"):
        net = psutil.net_io_counters()
        up = (net.bytes_sent - state["net"].bytes_sent) / 1024 / 1024
        down = (net.bytes_recv - state["net"].bytes_recv) / 1024 / 1024
        lines.append(c("Net", "Dim", cfg) + f" ↑ {c(f'{up:.2f}', 'Green', cfg)} ↓ {c(f'{down:.2f}', 'Green', cfg)} MB/s")
        state["net"] = net

    if m.get("Uptime"):
        lines.append(c("Uptime", "Dim", cfg) + " " + human_time(time.time() - psutil.boot_time()))
    if m.get("Processes"):
        lines.append(c("Procs", "Dim", cfg) + " " + str(len(psutil.pids())))
    if m.get("Battery"):
        try:
            bat = psutil.sensors_battery()
            if bat:
                pct = int(bat.percent)
                lines.append(c("Battery", "Dim", cfg) + " " + c(f"{pct}%", "Green" if pct > 30 else "Red", cfg))
        except Exception:
            pass

    return lines


def build_temp_lines(cfg):
    th = cfg["Thresholds"]
    show_thr = cfg["ShowThresholds"]
    lines = []

    cpu_temp = get_cpu_temp()
    lines.append("CPU " + (c(f"{cpu_temp:.0f}°C", tag_for(cpu_temp, th["Temp_Yellow"], th["Temp_Red"], show_thr), cfg) if cpu_temp is not None else "n/a"))
    lines.append("RAM n/a")

    nvidia = get_nvidia_info()
    if nvidia:
        for g in nvidia:
            lines.append("GPU " + c(f"{g['temp']:.0f}°C", tag_for(g["temp"], th["Temp_Yellow"], th["Temp_Red"], show_thr), cfg) + f" {g['util']:.0f}% {g['mem_used']:.0f}/{g['mem_total']:.0f}MB")
    else:
        lines.append("GPU n/a")
    return lines


def build_top_lines(cfg, metric):
    top_n = cfg["TopProcessCount"]
    lines = []
    for val, name in top_processes(metric, top_n):
        if metric == "cpu":
            lines.append(f"  {name[:18]:<18} {val:.1f}%")
        else:
            lines.append(f"  {name[:18]:<18} {human_bytes(val)}")
    return lines


def render(cfg, state):
    cols = shutil.get_terminal_size((100, 30)).columns

    system_lines = build_system_lines(cfg, state)
    temp_lines = build_temp_lines(cfg) if cfg.get("ShowTemperatures") else []
    cpu_top = build_top_lines(cfg, "cpu")
    ram_top = build_top_lines(cfg, "mem")

    left = [section_header("System", cfg)] + system_lines
    if temp_lines:
        left.append("")
        left.append(section_header("Temps", cfg))
        left.extend(temp_lines)

    right = [section_header("Top CPU", cfg)] + cpu_top + ["", section_header("Top RAM", cfg)] + ram_top

    col_width = max(30, cols // 2 - 1)
    lines = []
    max_lines = max(len(left), len(right))
    for i in range(max_lines):
        l = left[i] if i < len(left) else ""
        r = right[i] if i < len(right) else ""
        lines.append(l + " " * max(1, col_width - len(l)) + r)
    return lines


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


def render_error(msg, cfg):
    return [c(f"pcmon error: {msg}", "Red", cfg), c("Press Ctrl+C to exit.", "Dim", cfg)]


def safe_render(cfg, state):
    try:
        return render(cfg, state)
    except Exception as e:
        tb = traceback.format_exc().splitlines()
        short = tb[-3:] if len(tb) >= 3 else tb
        return render_error(str(e), cfg) + [c(x, "Dim", cfg) for x in short]


def main():
    parser = argparse.ArgumentParser(description="pcmon — terminal system monitor")
    parser.add_argument("--once", action="store_true", help="print once and exit")
    parser.add_argument("--config", help="path to config.json")
    args = parser.parse_args()

    global CONFIG_PATH
    if args.config:
        CONFIG_PATH = args.config

    if psutil is None:
        print("psutil is not installed. Run: pip install psutil")
        return 1

    try:
        cfg = ensure_config()
    except Exception as e:
        print(f"Failed to load config: {e}")
        return 1

    psutil.cpu_percent(interval=None)
    state = {
        "net": psutil.net_io_counters(),
        "disk": psutil.disk_io_counters(),
    }

    if args.once:
        for line in safe_render(cfg, state):
            print(line)
        return 0

    sys.stdout.write("\x1b[?25l")
    try:
        while True:
            lines = safe_render(cfg, state)
            clear_screen()
            for line in lines:
                sys.stdout.write(line + "\n")
            sys.stdout.flush()
            time.sleep(cfg["UpdateInterval"])
    except KeyboardInterrupt:
        sys.stdout.write("\x1b[?25h\n")
    except Exception as e:
        sys.stdout.write("\x1b[?25h\n")
        print(f"pcmon fatal: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())