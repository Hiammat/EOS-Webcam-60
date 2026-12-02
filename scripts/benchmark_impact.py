"""Reproducible gaming-workload benchmark for EOS Webcam 60.

Measures isolated per-process CPU %, Windows GPU Engine % (3D/Copy/Compute),
RAM (Working Set MB), real Canon USB Native FPS, and Virtual Camera Output FPS
while running alongside an external GPU load (e.g. OCCT 3D Adaptive) plus a
calibrated multi-core gaming CPU load simulator.

Usage:
    # 1. Start OCCT -> 3D Adaptive (Steady 75-85%)
    # 2. Power on and connect your Canon EOS camera via USB (WinUSB)
    # 3. Run:
    python scripts/benchmark_impact.py --duration 35 --warmup 8
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _cpu_game_worker(stop_evt: mp.Event, duty_cycle: float) -> None:
    """Simulate realistic game-engine CPU activity (mixed float math + cache traffic)."""
    period = 0.02  # 50 Hz burst cadence (~game tick)
    busy_s = period * max(0.05, min(0.95, duty_cycle))
    sleep_s = max(0.001, period - busy_s)
    acc = 1.0001
    while not stop_evt.is_set():
        t_end = time.perf_counter() + busy_s
        while time.perf_counter() < t_end:
            acc = math.sin(acc) * math.cos(acc) + 1.234567
        if sleep_s > 0:
            time.sleep(sleep_s)


def _webcam_child_process(
    mode: str,
    width: int,
    height: int,
    stop_evt: mp.Event,
    stats_queue: mp.Queue,
) -> None:
    """Run CapturePipeline + VirtualCamera in an isolated process for exact PID telemetry."""
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

    from eos_webcam_60.pipeline import CapturePipeline, PipelineSettings

    settings = PipelineSettings(
        width=width,
        height=height,
        target_fps=60,
        mode=mode,  # type: ignore[arg-type]
        mirror=True,
        crop_16_9=True,
        keep_lcd_on=False,
        demo_mode=False,
    )
    pipe = CapturePipeline(settings=settings)
    pipe.start()
    pipe.set_virtual_camera(True)

    try:
        while not stop_evt.is_set():
            snap = pipe.get_telemetry()
            try:
                stats_queue.put_nowait(
                    {
                        "ts": time.perf_counter(),
                        "connected": snap.connected,
                        "camera": snap.camera_model,
                        "usb_fps": snap.usb_fps,
                        "output_fps": snap.output_fps,
                        "vcam_active": snap.vcam_active,
                        "vcam_device": snap.vcam_device,
                    }
                )
            except Exception:
                pass
            time.sleep(0.5)
    finally:
        pipe.stop()


def _sample_gpu_windows(target_pid: int | None) -> tuple[float, float]:
    """Query Windows GPU Engine counters for (total_3d_pct, target_pid_total_gpu_pct).

    Uses a single fast PowerShell Get-Counter call so readings match Windows Task Manager.
    """
    pid_filter = f"pid_{target_pid}_" if target_pid is not None else "__NONE__"
    ps_cmd = (
        "$s = (Get-Counter '\\GPU Engine(*)\\Utilization Percentage' -ErrorAction SilentlyContinue).CounterSamples;"
        "$total3d = ($s | Where-Object { $_.InstanceName -match 'engtype_3d' } | Measure-Object CookedValue -Sum).Sum;"
        f"$procGpu = ($s | Where-Object {{ $_.InstanceName -like '*{pid_filter}*' }} | Measure-Object CookedValue -Sum).Sum;"
        "if ($null -eq $total3d) { $total3d = 0 };"
        "if ($null -eq $procGpu) { $procGpu = 0 };"
        "Write-Output ([math]::Round($total3d,2).ToString([System.Globalization.CultureInfo]::InvariantCulture) + ',' + "
        "[math]::Round($procGpu,2).ToString([System.Globalization.CultureInfo]::InvariantCulture))"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            text=True,
            timeout=6,
            stderr=subprocess.DEVNULL,
        ).strip()
        parts = out.splitlines()[-1].split(",")
        return float(parts[0]), float(parts[1])
    except Exception:
        return 0.0, 0.0


def run_phase(
    label: str,
    mode: str | None,
    width: int,
    height: int,
    warmup_s: int,
    duration_s: int,
) -> dict[str, Any]:
    """Measure one benchmark scenario and return aggregated statistics."""
    print(f"\n--- Phase: {label} (warmup {warmup_s}s + sample {duration_s}s) ---", flush=True)
    logical_cpus = psutil.cpu_count(logical=True) or 1

    stop_evt = mp.Event()
    stats_queue: mp.Queue = mp.Queue(maxsize=512)
    child: mp.Process | None = None
    proc: psutil.Process | None = None

    if mode is not None:
        child = mp.Process(
            target=_webcam_child_process,
            args=(mode, width, height, stop_evt, stats_queue),
            daemon=True,
        )
        child.start()
        proc = psutil.Process(child.pid)
        proc.cpu_percent(interval=None)  # prime counter

    psutil.cpu_percent(interval=None)

    # Warm-up window
    t_warm = time.perf_counter() + warmup_s
    while time.perf_counter() < t_warm:
        while not stats_queue.empty():
            try:
                stats_queue.get_nowait()
            except Exception:
                break
        time.sleep(0.25)

    # Drain queue right before sampling
    while not stats_queue.empty():
        try:
            stats_queue.get_nowait()
        except Exception:
            break

    if proc is not None:
        proc.cpu_percent(interval=None)
    psutil.cpu_percent(interval=None)

    sys_cpu_samples: list[float] = []
    proc_cpu_samples: list[float] = []
    proc_ram_samples: list[float] = []
    sys_gpu_3d_samples: list[float] = []
    proc_gpu_samples: list[float] = []
    usb_fps_samples: list[float] = []
    out_fps_samples: list[float] = []
    camera_model = "N/A"
    vcam_device = "N/A"

    t_end = time.perf_counter() + duration_s
    sample_idx = 0
    while time.perf_counter() < t_end:
        t_tick = time.perf_counter()
        gpu_3d, proc_gpu = _sample_gpu_windows(child.pid if child else None)

        sys_cpu = psutil.cpu_percent(interval=None)
        sys_cpu_samples.append(sys_cpu)
        sys_gpu_3d_samples.append(gpu_3d)
        proc_gpu_samples.append(proc_gpu)

        if proc is not None and proc.is_running():
            # Normalize by logical CPU count to match Windows Task Manager %
            p_cpu = proc.cpu_percent(interval=None) / float(logical_cpus)
            p_ram_mb = proc.memory_info().rss / (1024.0 * 1024.0)
            proc_cpu_samples.append(p_cpu)
            proc_ram_samples.append(p_ram_mb)

        while not stats_queue.empty():
            try:
                item = stats_queue.get_nowait()
                if item.get("connected"):
                    camera_model = item.get("camera", camera_model)
                if item.get("vcam_active"):
                    vcam_device = item.get("vcam_device", vcam_device)
                if item.get("usb_fps", 0.0) > 1.0:
                    usb_fps_samples.append(float(item["usb_fps"]))
                if item.get("output_fps", 0.0) > 1.0:
                    out_fps_samples.append(float(item["output_fps"]))
            except Exception:
                break

        sample_idx += 1
        if sample_idx % 5 == 0:
            p_c = proc_cpu_samples[-1] if proc_cpu_samples else 0.0
            o_f = out_fps_samples[-1] if out_fps_samples else 0.0
            print(
                f"  t={sample_idx:>2d} | SysCPU={sys_cpu:5.1f}% | SysGPU3D={gpu_3d:5.1f}% | "
                f"AppCPU={p_c:4.2f}% | AppGPU={proc_gpu:4.2f}% | OutFPS={o_f:5.1f}",
                flush=True,
            )

        elapsed = time.perf_counter() - t_tick
        if elapsed < 1.0:
            time.sleep(1.0 - elapsed)

    if child is not None:
        stop_evt.set()
        child.join(timeout=6.0)
        if child.is_alive():
            child.terminate()
            child.join(timeout=2.0)
        time.sleep(1.0)  # allow Canon USB handle to settle cleanly before next phase

    def _avg(vals: list[float]) -> float:
        return round(statistics.mean(vals), 2) if vals else 0.0

    result = {
        "label": label,
        "mode": mode or "baseline",
        "resolution": f"{width}x{height}" if mode else "—",
        "camera": camera_model,
        "vcam_device": vcam_device,
        "sys_cpu_avg_pct": _avg(sys_cpu_samples),
        "sys_gpu_3d_avg_pct": _avg(sys_gpu_3d_samples),
        "app_cpu_avg_pct": _avg(proc_cpu_samples),
        "app_cpu_peak_pct": round(max(proc_cpu_samples), 2) if proc_cpu_samples else 0.0,
        "app_gpu_avg_pct": _avg(proc_gpu_samples),
        "app_ram_avg_mb": round(statistics.mean(proc_ram_samples), 1) if proc_ram_samples else 0.0,
        "usb_fps_avg": round(statistics.mean(usb_fps_samples), 1) if usb_fps_samples else 0.0,
        "output_fps_avg": round(statistics.mean(out_fps_samples), 1) if out_fps_samples else 0.0,
        "output_fps_min": round(min(out_fps_samples), 1) if out_fps_samples else 0.0,
        "samples": len(sys_cpu_samples),
    }
    print(f"  => Result: {json.dumps(result)}", flush=True)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark EOS Webcam 60 under gaming load.")
    parser.add_argument("--warmup", type=int, default=8, help="Warm-up seconds per phase.")
    parser.add_argument("--duration", type=int, default=35, help="Sampling seconds per phase.")
    parser.add_argument(
        "--cpu-threads",
        type=int,
        default=6,
        help="Worker processes simulating light game CPU load (0 to disable).",
    )
    parser.add_argument(
        "--cpu-duty",
        type=float,
        default=0.75,
        help="Per-worker busy duty cycle (0.0-1.0). 6 workers @ 0.75 ~= 28% on 16T CPU.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=REPO_ROOT / "benchmark_results.json",
        help="Path to write structured JSON results.",
    )
    args = parser.parse_args()

    # Start simulated light gaming CPU load across multiple cores
    cpu_stop = mp.Event()
    cpu_workers: list[mp.Process] = []
    for _ in range(max(0, args.cpu_threads)):
        p = mp.Process(target=_cpu_game_worker, args=(cpu_stop, args.cpu_duty), daemon=True)
        p.start()
        cpu_workers.append(p)

    print(
        f"Started {len(cpu_workers)} gaming CPU-load workers (duty={args.cpu_duty:.2f}). "
        f"Warmup={args.warmup}s, Sample={args.duration}s per phase.",
        flush=True,
    )

    phases = [
        ("Baseline (OCCT + Game CPU Load)", None, 0, 0),
        ("Gaming / Eco (720p60)", "eco", 1280, 720),
        ("Soft Blend 60 FPS (720p60)", "blend", 1280, 720),
        ("Smooth 60 FPS CPU · DIS Flow (720p60)", "optical_flow", 1280, 720),
        ("Smooth 60 FPS CPU · DIS Flow (1080p60)", "optical_flow", 1920, 1080),
    ]

    results: list[dict[str, Any]] = []
    try:
        for label, mode, w, h in phases:
            results.append(run_phase(label, mode, w, h, args.warmup, args.duration))
    finally:
        cpu_stop.set()
        for p in cpu_workers:
            p.join(timeout=2.0)
            if p.is_alive():
                p.terminate()

    args.json_out.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print("\n================ MARKDOWN SUMMARY ================")
    print(
        "| Mode | Resolution | App GPU % | App CPU % (Avg / Peak) | RAM (MB) | USB Native FPS | Output FPS (Avg / Min) | System GPU 3D % |"
    )
    print("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in results:
        if r["mode"] == "baseline":
            print(
                f"| **{r['label']}** | — | — | — | — | — | — | {r['sys_gpu_3d_avg_pct']:.1f}% |"
            )
        else:
            print(
                f"| **{r['label']}** | `{r['resolution']}` | **{r['app_gpu_avg_pct']:.2f}%** | "
                f"{r['app_cpu_avg_pct']:.1f}% / {r['app_cpu_peak_pct']:.1f}% | "
                f"{r['app_ram_avg_mb']:.0f} MB | {r['usb_fps_avg']:.1f} fps | "
                f"**{r['output_fps_avg']:.1f}** / {r['output_fps_min']:.1f} fps | "
                f"{r['sys_gpu_3d_avg_pct']:.1f}% |"
            )
    print("==================================================")
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())
