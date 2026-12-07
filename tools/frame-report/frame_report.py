#!/usr/bin/env python3
"""Summarize and A/B-compare MacBox GDK Metal and host frame-timing logs."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import statistics
import sys
from typing import Any

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

METAL_SUMMARY_RE = re.compile(
    r"metal frame summary\b|"
    r"\bfps=(?P<fps>[\d.]+)\s+frame_ms=(?P<frame_ms>[\d.]+)"
)
METAL_STATS_RE = re.compile(
    r"macbox_metal:\s+stats/frame\s+\(n=(?P<n>\d+)\s+(?P<secs>[\d.]+)s\):"
)
METAL_GPU_MS_RE = re.compile(
    r"macbox_metal:\s+gpu_ms/frame\s+\(n=(?P<n>\d+)\):\s+"
    r"cb=(?P<cb>[\d.]+)\s+mfx=(?P<mfx>[\d.]+)\s+\|\s+"
    r"comp\(title=(?P<comp_title>[\d.]+)\s+clamp=(?P<comp_clamp>[\d.]+)\s+"
    r"mix=(?P<comp_mix>[\d.]+)\s+aux=(?P<comp_aux>[\d.]+)\)\s+\|\s+"
    r"rend\(vtx=(?P<rend_vtx>[\d.]+)\s+frag=(?P<rend_frag>[\d.]+)\s+"
    r"depth=(?P<rend_depth>[\d.]+)\s+color=(?P<rend_color>[\d.]+)\)\s+\|\s+"
    r"blit\(sdepth=(?P<blit_sdepth>[\d.]+)\s+other=(?P<blit_other>[\d.]+)\)\s+\|\s+"
    r"enc_sum=(?P<enc_sum>[\d.]+)"
)
HOST_SUMMARY_RE = re.compile(
    r"(?P<fps>[\d.]+)\s+fps,\s+(?P<ms>[\d.]+)\s+ms/frame\s+"
    r"\((?P<prep>[\d.]+)\s+preparing:.*?;\s+(?P<gpu>[\d.]+)\s+on the GPU"
)
PRESENTS_RE = re.compile(
    r"presents over (?P<n>\d+).*?median (?P<p50>[\d.]+).*?"
    r"95th percentile (?P<p95>[\d.]+).*?longest (?P<worst>[\d.]+)"
)


def strip_ansi(line: str) -> str:
    return ANSI_RE.sub("", line)


def _kv_float(line: str, key: str) -> float | None:
    match = re.search(rf"\b{re.escape(key)}=([\d.]+)", line)
    return float(match[1]) if match else None


def _kv_int(line: str, key: str) -> int | None:
    match = re.search(rf"\b{re.escape(key)}=(\d+)", line)
    return int(match[1]) if match else None


def percentile(values: list[float], pct: float) -> float:
    """Linear-interpolated percentile in [0, 100] matching standard frame telemetry."""
    if not values:
        raise ValueError("Cannot compute percentile of empty sequence")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    frac = rank - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def parse_log(lines: Any) -> dict[str, Any]:
    """Parse MacBox Metal and host telemetry lines into structured samples."""
    window_fps: list[float] = []
    window_frame_ms: list[float] = []
    window_gpu_ms: list[float] = []
    window_upload_ms: list[float] = []
    window_present_ms: list[float] = []
    wrapped_mib_samples: list[int] = []

    metal_stats_frames = 0
    hud_avg_fps: list[float] = []
    hud_min_fps: list[float] = []
    enc_cpu_ms: list[float] = []
    gpu_gap_ms: list[float] = []
    res_gib_samples: list[float] = []

    gpu_breakdowns: list[dict[str, float]] = []
    long_frames_ms: list[float] = []
    long_frame_guard_ms: list[float] = []

    host_p50_ms: list[float] = []
    host_p95_ms: list[float] = []
    host_worst_ms: list[float] = []
    host_frames = 0

    last_metal_frame: int | None = None
    metal_summary_frames = 0

    for raw in lines:
        line = strip_ansi(raw)

        if "metal long frame" in line:
            fms = _kv_float(line, "frame_ms")
            if fms is not None:
                long_frames_ms.append(fms)
            gws = _kv_float(line, "guard_waits_ms")
            if gws is not None:
                long_frame_guard_ms.append(gws)
            continue

        if "metal frame summary" in line or (
            "frame_ms=" in line and "fps=" in line and "gpu_ms=" in line
        ):
            fps = _kv_float(line, "fps")
            fms = _kv_float(line, "frame_ms")
            if fps is not None and fms is not None:
                window_fps.append(fps)
                window_frame_ms.append(fms)
                frame_no = _kv_int(line, "frame")
                if frame_no is not None:
                    if last_metal_frame is not None and frame_no > last_metal_frame:
                        metal_summary_frames += frame_no - last_metal_frame
                    elif last_metal_frame is None:
                        metal_summary_frames += max(1, int(round(fps * 5.0)))
                    last_metal_frame = frame_no
                gms = _kv_float(line, "gpu_ms")
                if gms is not None:
                    window_gpu_ms.append(gms)
                ums = _kv_float(line, "upload_ms")
                if ums is not None:
                    window_upload_ms.append(ums)
                pms = _kv_float(line, "present_ms")
                if pms is not None:
                    window_present_ms.append(pms)
                wmib = _kv_int(line, "wrapped_mib")
                if wmib is not None:
                    wrapped_mib_samples.append(wmib)
            continue

        m_stats = METAL_STATS_RE.search(line)
        if m_stats:
            n_frames = int(m_stats["n"])
            secs = float(m_stats["secs"])
            metal_stats_frames += n_frames
            if secs > 0 and n_frames > 0 and not window_fps:
                fps = n_frames / secs
                window_fps.append(fps)
                window_frame_ms.append(1000.0 / fps)
            hud_match = re.search(
                r"hud\(min=([-\d.]+)\s+avg=([-\d.]+)", line
            )
            if hud_match:
                h_min = float(hud_match[1])
                h_avg = float(hud_match[2])
                if h_min >= 0:
                    hud_min_fps.append(h_min)
                if h_avg >= 0:
                    hud_avg_fps.append(h_avg)
            enc_match = re.search(r"enc_cpu=([\d.]+)ms", line)
            if enc_match:
                enc_cpu_ms.append(float(enc_match[1]))
            gap_match = re.search(r"gpu_gap=([\d.]+)ms", line)
            if gap_match:
                gpu_gap_ms.append(float(gap_match[1]))
            res_match = re.search(r"res=\d+\(([\d.]+)GiB", line)
            if res_match:
                res_gib_samples.append(float(res_match[1]))
            continue

        m_gpu = METAL_GPU_MS_RE.search(line)
        if m_gpu:
            n = max(1, int(m_gpu["n"]))
            cb = float(m_gpu["cb"])
            mfx = float(m_gpu["mfx"])
            comp = (
                float(m_gpu["comp_title"])
                + float(m_gpu["comp_clamp"])
                + float(m_gpu["comp_mix"])
                + float(m_gpu["comp_aux"])
            )
            rend = (
                float(m_gpu["rend_vtx"])
                + float(m_gpu["rend_frag"])
                + float(m_gpu["rend_depth"])
                + float(m_gpu["rend_color"])
            )
            blit = float(m_gpu["blit_sdepth"]) + float(m_gpu["blit_other"])
            enc_sum = float(m_gpu["enc_sum"])
            gpu_breakdowns.append(
                {
                    "n": float(n),
                    "cb": cb,
                    "mfx": mfx,
                    "comp": comp,
                    "rend": rend,
                    "blit": blit,
                    "enc_sum": enc_sum,
                }
            )
            continue

        m_pres = PRESENTS_RE.search(line)
        if m_pres:
            host_frames += int(m_pres["n"])
            host_p50_ms.append(float(m_pres["p50"]))
            host_p95_ms.append(float(m_pres["p95"]))
            host_worst_ms.append(float(m_pres["worst"]))
            continue

        m_host = HOST_SUMMARY_RE.search(line)
        if m_host:
            fps = float(m_host["fps"])
            ms = float(m_host["ms"])
            window_fps.append(fps)
            window_frame_ms.append(ms)
            window_gpu_ms.append(float(m_host["gpu"]))
            continue

    return {
        "window_fps": window_fps,
        "window_frame_ms": window_frame_ms,
        "window_gpu_ms": window_gpu_ms,
        "window_upload_ms": window_upload_ms,
        "window_present_ms": window_present_ms,
        "wrapped_mib_samples": wrapped_mib_samples,
        "metal_stats_frames": metal_stats_frames,
        "metal_summary_frames": metal_summary_frames,
        "hud_avg_fps": hud_avg_fps,
        "hud_min_fps": hud_min_fps,
        "enc_cpu_ms": enc_cpu_ms,
        "gpu_gap_ms": gpu_gap_ms,
        "res_gib_samples": res_gib_samples,
        "gpu_breakdowns": gpu_breakdowns,
        "long_frames_ms": long_frames_ms,
        "long_frame_guard_ms": long_frame_guard_ms,
        "host_p50_ms": host_p50_ms,
        "host_p95_ms": host_p95_ms,
        "host_worst_ms": host_worst_ms,
        "host_frames": host_frames,
    }


def _weighted_avg(items: list[dict[str, float]], key: str) -> float:
    total_w = sum(item["n"] for item in items)
    return round(sum(item[key] * item["n"] for item in items) / total_w, 3)


def summarize(parsed: dict[str, Any]) -> dict[str, Any]:
    """Produce a compact numeric summary from parsed log telemetry."""
    frame_ms = list(parsed["window_frame_ms"])
    fps_list = list(parsed["window_fps"])
    if not frame_ms and parsed["host_p50_ms"]:
        frame_ms = list(parsed["host_p50_ms"])
        fps_list = [1000.0 / ms for ms in frame_ms if ms > 0]

    if not frame_ms:
        raise ValueError("No frame timing windows found in log")

    all_ms_for_tail = frame_ms + parsed["long_frames_ms"]
    p50_ms = round(
        statistics.median(parsed["host_p50_ms"])
        if parsed["host_p50_ms"]
        else percentile(frame_ms, 50.0),
        2,
    )
    p95_ms = round(
        statistics.median(parsed["host_p95_ms"])
        if parsed["host_p95_ms"]
        else percentile(all_ms_for_tail, 95.0),
        2,
    )
    p99_ms = round(percentile(all_ms_for_tail, 99.0), 2)
    worst_ms = round(
        max(
            all_ms_for_tail
            + (parsed["host_worst_ms"] if parsed["host_worst_ms"] else [0.0])
        ),
        2,
    )

    median_fps = round(statistics.median(fps_list), 2)
    mean_fps = round(statistics.fmean(fps_list), 2)
    mean_ms = round(statistics.fmean(frame_ms), 2)

    spikes_33ms = sum(1 for ms in all_ms_for_tail if ms > 33.34)
    spikes_50ms = sum(1 for ms in all_ms_for_tail if ms > 50.0)

    total_frames = (
        parsed["metal_stats_frames"]
        or parsed["metal_summary_frames"]
        or parsed["host_frames"]
        or len(frame_ms)
    )

    summary: dict[str, Any] = {
        "windows": len(frame_ms),
        "frames": total_frames,
        "median_fps": median_fps,
        "mean_fps": mean_fps,
        "mean_ms": mean_ms,
        "p50_ms": p50_ms,
        "p95_ms": p95_ms,
        "p99_ms": p99_ms,
        "worst_ms": worst_ms,
        "long_frames": len(parsed["long_frames_ms"]),
        "spikes_over_33ms": spikes_33ms,
        "spikes_over_50ms": spikes_50ms,
    }

    if parsed["hud_avg_fps"]:
        summary["hud_avg_fps"] = round(statistics.fmean(parsed["hud_avg_fps"]), 2)
    if parsed["hud_min_fps"]:
        summary["hud_min_fps"] = round(min(parsed["hud_min_fps"]), 2)
    if parsed["window_gpu_ms"]:
        summary["avg_gpu_ms"] = round(statistics.fmean(parsed["window_gpu_ms"]), 2)
    if parsed["window_upload_ms"]:
        summary["avg_upload_ms"] = round(statistics.fmean(parsed["window_upload_ms"]), 2)
    if parsed["window_present_ms"]:
        summary["avg_present_ms"] = round(statistics.fmean(parsed["window_present_ms"]), 2)
    if parsed["enc_cpu_ms"]:
        summary["avg_enc_cpu_ms"] = round(statistics.fmean(parsed["enc_cpu_ms"]), 2)
    if parsed["gpu_gap_ms"]:
        summary["avg_gpu_gap_ms"] = round(statistics.fmean(parsed["gpu_gap_ms"]), 2)
    if parsed["wrapped_mib_samples"]:
        summary["peak_wrapped_mib"] = max(parsed["wrapped_mib_samples"])
    if parsed["res_gib_samples"]:
        summary["peak_res_gib"] = round(max(parsed["res_gib_samples"]), 2)
    if parsed["gpu_breakdowns"]:
        summary["gpu_breakdown_ms"] = {
            k: _weighted_avg(parsed["gpu_breakdowns"], k)
            for k in ("cb", "mfx", "comp", "rend", "blit", "enc_sum")
        }

    return summary


def compare_summaries(base: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    """Compute percentage deltas (candidate vs baseline) for key A/B metrics."""
    metrics = (
        "median_fps",
        "mean_fps",
        "mean_ms",
        "p50_ms",
        "p95_ms",
        "p99_ms",
        "worst_ms",
        "long_frames",
        "spikes_over_33ms",
        "spikes_over_50ms",
        "avg_gpu_ms",
        "avg_enc_cpu_ms",
        "avg_gpu_gap_ms",
        "peak_wrapped_mib",
        "peak_res_gib",
    )
    deltas: dict[str, dict[str, Any]] = {}
    for key in metrics:
        if key not in base or key not in cand:
            continue
        b = float(base[key])
        c = float(cand[key])
        pct = None if b == 0 else round(((c - b) / b) * 100.0, 2)
        deltas[key] = {"baseline": base[key], "candidate": cand[key], "delta_pct": pct}
    return {"baseline": base, "candidate": cand, "deltas": deltas}


def format_single(summary: dict[str, Any]) -> str:
    lines = [
        f"Windows: {summary['windows']} | Frames: {summary['frames']}",
        (
            f"FPS: median={summary['median_fps']:.2f}, mean={summary['mean_fps']:.2f}"
            + (
                f", hud_avg={summary['hud_avg_fps']:.2f}, hud_min={summary['hud_min_fps']:.2f}"
                if "hud_avg_fps" in summary and "hud_min_fps" in summary
                else ""
            )
        ),
        (
            f"Frame time (ms): mean={summary['mean_ms']:.2f}, P50={summary['p50_ms']:.2f}, "
            f"P95={summary['p95_ms']:.2f}, P99={summary['p99_ms']:.2f}, worst={summary['worst_ms']:.2f}"
        ),
        (
            f"Spikes: long_frames={summary['long_frames']}, "
            f">33.3ms={summary['spikes_over_33ms']}, >50ms={summary['spikes_over_50ms']}"
        ),
    ]
    if "gpu_breakdown_ms" in summary:
        gb = summary["gpu_breakdown_ms"]
        lines.append(
            f"GPU ms/frame: cb={gb['cb']:.2f}, mfx={gb['mfx']:.2f}, "
            f"comp={gb['comp']:.2f}, rend={gb['rend']:.2f}, blit={gb['blit']:.2f} "
            f"(enc_sum={gb['enc_sum']:.2f})"
        )
    elif "avg_gpu_ms" in summary:
        lines.append(f"GPU ms/frame: avg={summary['avg_gpu_ms']:.2f}")
    extras: list[str] = []
    if "avg_enc_cpu_ms" in summary:
        extras.append(f"enc_cpu={summary['avg_enc_cpu_ms']:.2f}ms")
    if "avg_gpu_gap_ms" in summary:
        extras.append(f"gpu_gap={summary['avg_gpu_gap_ms']:.2f}ms")
    if "peak_wrapped_mib" in summary:
        extras.append(f"peak_wrapped={summary['peak_wrapped_mib']}MiB")
    if "peak_res_gib" in summary:
        extras.append(f"peak_res={summary['peak_res_gib']:.2f}GiB")
    if extras:
        lines.append("Metal details: " + ", ".join(extras))
    return "\n".join(lines)


def format_compare(report: dict[str, Any]) -> str:
    lines = ["Metric                | Baseline  | Candidate | Delta"]
    lines.append("----------------------+-----------+-----------+----------")
    for key, row in report["deltas"].items():
        pct = "n/a" if row["delta_pct"] is None else f"{row['delta_pct']:+.2f}%"
        lines.append(
            f"{key:<21} | {str(row['baseline']):>9} | {str(row['candidate']):>9} | {pct:>8}"
        )
    return "\n".join(lines)


def load_summary(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8", errors="replace") as fh:
        return summarize(parse_log(fh))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path, help="One log path, or two with --compare")
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Compare two logs: <baseline.log> <candidate.log>",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    try:
        if args.compare:
            if len(args.logs) != 2:
                parser.error("--compare requires exactly two log paths: <baseline> <candidate>")
            base = load_summary(args.logs[0])
            cand = load_summary(args.logs[1])
            result = compare_summaries(base, cand)
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(format_compare(result))
        else:
            if len(args.logs) != 1:
                parser.error("Provide one log path, or pass --compare with two log paths")
            result = load_summary(args.logs[0])
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print(format_single(result))
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
