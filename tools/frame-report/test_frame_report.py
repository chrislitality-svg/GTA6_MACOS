"""Unit tests for MacBox GDK frame_report log parsing and A/B comparison."""

import json
from pathlib import Path
import tempfile
import unittest

from frame_report import compare_summaries, main, parse_log, summarize

SAMPLE_BASELINE = """\
\x1b[32m2026-12-07T08:00:05Z\x1b[0m INFO gdk_gpu::metal: frame=150 fps=29.50 frame_ms=33.90 gpu_ms=26.1 upload_ms=1.2 present_ms=0.45 drawable=1280x720 wrapped_mib=3800 wraps=240 "metal frame summary"
macbox_metal: stats/frame (n=150 5.0s): cbs=4.0 enc(c=10.0 r=8.0 b=2.0) disp=40.0 draw=200.0 mesh=0.0 ind(c=2.0/0.0/u1=0.0 r=1.0/0.0) bar(c=1.0+0.0/n=0.0/s=0.0 r=0.0) sdepth=0.0 clruav=0.0 rpipe=2.0 rmerge=1.0 res_commit=1.00(0.20ms) enc_cpu=2.40ms gpu_gap=1.80ms(>.2:1.0 >2:0.5 max:4.20ms) hud(min=24.0 avg=29.5 <10=0 <5=0) tlab=64KiB res=120(4.20GiB w=0/0.00G th=1/1.00G(u=0.50G) rh=1/0.50G(u=0.25G) bh=1/0.10G st=0/0.00G sb=0/0.00G)
macbox_metal: gpu_ms/frame (n=150): cb=26.10 mfx=1.80 | comp(title=10.00 clamp=0.50 mix=0.40 aux=0.10) | rend(vtx=4.00 frag=8.00 depth=1.00 color=1.00) | blit(sdepth=0.20 other=0.30) | enc_sum=25.50
2026-12-07T08:00:08Z INFO gdk_gpu::metal: frame=210 frame_ms=62 present_ms=0.5 guard_waits_ms=12.4 protection_ms=1.0 exceptions=10 "metal long frame"
2026-12-07T08:00:10Z INFO gdk_gpu::metal: frame=300 fps=30.50 frame_ms=32.79 gpu_ms=25.0 upload_ms=0.9 present_ms=0.40 drawable=1280x720 wrapped_mib=3900 wraps=242 "metal frame summary"
macbox_metal: stats/frame (n=150 5.0s): cbs=4.0 enc(c=10.0 r=8.0 b=2.0) disp=40.0 draw=200.0 mesh=0.0 ind(c=2.0/0.0/u1=0.0 r=1.0/0.0) bar(c=1.0+0.0/n=0.0/s=0.0 r=0.0) sdepth=0.0 clruav=0.0 rpipe=2.0 rmerge=1.0 res_commit=1.00(0.20ms) enc_cpu=2.20ms gpu_gap=1.60ms(>.2:1.0 >2:0.5 max:3.10ms) hud(min=27.0 avg=30.5 <10=0 <5=0) tlab=64KiB res=120(4.25GiB w=0/0.00G th=1/1.00G(u=0.50G) rh=1/0.50G(u=0.25G) bh=1/0.10G st=0/0.00G sb=0/0.00G)
macbox_metal: gpu_ms/frame (n=150): cb=25.00 mfx=1.70 | comp(title=9.50 clamp=0.40 mix=0.40 aux=0.10) | rend(vtx=3.80 frag=7.60 depth=1.00 color=1.00) | blit(sdepth=0.20 other=0.30) | enc_sum=24.30
"""

SAMPLE_CANDIDATE = """\
2026-12-07T08:10:05Z INFO gdk_gpu::metal: frame=300 fps=58.00 frame_ms=17.24 gpu_ms=14.0 upload_ms=0.5 present_ms=0.25 drawable=1280x720 wrapped_mib=2900 wraps=180 "metal frame summary"
macbox_metal: stats/frame (n=300 5.0s): cbs=3.0 enc(c=6.0 r=5.0 b=1.0) disp=35.0 draw=180.0 mesh=0.0 ind(c=1.0/0.0/u1=0.0 r=1.0/0.0) bar(c=0.5+0.0/n=0.0/s=0.0 r=0.0) sdepth=0.0 clruav=0.0 rpipe=1.0 rmerge=2.0 res_commit=0.50(0.10ms) enc_cpu=1.10ms gpu_gap=0.40ms(>.2:0.1 >2:0.0 max:0.80ms) hud(min=54.0 avg=58.0 <10=0 <5=0) tlab=64KiB res=90(3.10GiB w=0/0.00G th=1/1.00G(u=0.40G) rh=1/0.40G(u=0.20G) bh=1/0.10G st=0/0.00G sb=0/0.00G)
macbox_metal: gpu_ms/frame (n=300): cb=14.00 mfx=1.50 | comp(title=5.00 clamp=0.20 mix=0.20 aux=0.10) | rend(vtx=2.00 frag=4.00 depth=0.50 color=0.50) | blit(sdepth=0.10 other=0.10) | enc_sum=12.70
2026-12-07T08:10:10Z INFO gdk_gpu::metal: frame=600 fps=60.00 frame_ms=16.67 gpu_ms=13.5 upload_ms=0.4 present_ms=0.22 drawable=1280x720 wrapped_mib=2950 wraps=182 "metal frame summary"
macbox_metal: stats/frame (n=300 5.0s): cbs=3.0 enc(c=6.0 r=5.0 b=1.0) disp=35.0 draw=180.0 mesh=0.0 ind(c=1.0/0.0/u1=0.0 r=1.0/0.0) bar(c=0.5+0.0/n=0.0/s=0.0 r=0.0) sdepth=0.0 clruav=0.0 rpipe=1.0 rmerge=2.0 res_commit=0.50(0.10ms) enc_cpu=1.00ms gpu_gap=0.30ms(>.2:0.0 >2:0.0 max:0.70ms) hud(min=57.5 avg=60.0 <10=0 <5=0) tlab=64KiB res=90(3.15GiB w=0/0.00G th=1/1.00G(u=0.40G) rh=1/0.40G(u=0.20G) bh=1/0.10G st=0/0.00G sb=0/0.00G)
macbox_metal: gpu_ms/frame (n=300): cb=13.50 mfx=1.40 | comp(title=4.80 clamp=0.20 mix=0.20 aux=0.10) | rend(vtx=1.90 frag=3.80 depth=0.50 color=0.50) | blit(sdepth=0.10 other=0.10) | enc_sum=12.20
"""

HOST_SAMPLE = """\
2026-12-07T08:20:05Z INFO gdk_gpu::host: 45.0 fps, 22.2 ms/frame (4.1 preparing: copies 0.5 ms 2.0 MB, textures 1.0 ms 5.0 MB; 15.2 on the GPU; 0.0 copying back 0.0 MB), 250 draws/frame
"""


class FrameReportTests(unittest.TestCase):
    def test_parses_metal_windows_long_frames_and_gpu_breakdown(self) -> None:
        parsed = parse_log(SAMPLE_BASELINE.splitlines())
        summary = summarize(parsed)

        self.assertEqual(summary["windows"], 2)
        self.assertEqual(summary["frames"], 300)
        self.assertEqual(summary["median_fps"], 30.0)
        self.assertEqual(summary["long_frames"], 1)
        self.assertEqual(summary["spikes_over_33ms"], 2)
        self.assertEqual(summary["spikes_over_50ms"], 1)
        self.assertEqual(summary["worst_ms"], 62.0)
        self.assertEqual(summary["peak_wrapped_mib"], 3900)
        self.assertEqual(summary["peak_res_gib"], 4.25)
        self.assertAlmostEqual(summary["gpu_breakdown_ms"]["cb"], 25.55, places=2)
        self.assertAlmostEqual(summary["avg_enc_cpu_ms"], 2.3, places=2)

    def test_parses_host_d3d12_summary_lines(self) -> None:
        summary = summarize(parse_log(HOST_SAMPLE.splitlines()))
        self.assertEqual(summary["windows"], 1)
        self.assertEqual(summary["median_fps"], 45.0)
        self.assertEqual(summary["mean_ms"], 22.2)
        self.assertEqual(summary["avg_gpu_ms"], 15.2)

    def test_compare_computes_expected_ab_deltas(self) -> None:
        base = summarize(parse_log(SAMPLE_BASELINE.splitlines()))
        cand = summarize(parse_log(SAMPLE_CANDIDATE.splitlines()))
        report = compare_summaries(base, cand)

        self.assertAlmostEqual(report["deltas"]["median_fps"]["delta_pct"], 96.67, places=2)
        self.assertLess(report["deltas"]["p95_ms"]["delta_pct"], -50.0)
        self.assertEqual(report["deltas"]["long_frames"]["delta_pct"], -100.0)

    def test_cli_single_and_compare_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            b_path = Path(tmp) / "base.log"
            c_path = Path(tmp) / "cand.log"
            b_path.write_text(SAMPLE_BASELINE, encoding="utf-8")
            c_path.write_text(SAMPLE_CANDIDATE, encoding="utf-8")

            self.assertEqual(main([str(b_path)]), 0)
            self.assertEqual(main(["--compare", str(b_path), str(c_path), "--json"]), 0)

            empty_path = Path(tmp) / "empty.log"
            empty_path.write_text("no telemetry here\n", encoding="utf-8")
            self.assertEqual(main([str(empty_path)]), 1)
            # Ensure JSON round-trip stays valid
            parsed_json = json.loads(
                json.dumps(compare_summaries(summarize(parse_log(SAMPLE_BASELINE.splitlines())),
                                             summarize(parse_log(SAMPLE_CANDIDATE.splitlines()))))
            )
            self.assertIn("deltas", parsed_json)


if __name__ == "__main__":
    unittest.main()
