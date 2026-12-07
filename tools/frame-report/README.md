# `frame-report`

Summarize and A/B-compare MacBox GDK runtime logs (`MACBOX_LOG=info`, `MACBOX_METAL_STATS=1|2`).

## Capture a Run

```bash
MACBOX_LOG=info MACBOX_METAL_STATS=2 \
  tools/macos/run.sh run --execute /path/to/title.exe 2>&1 | tee run-baseline.log
```

## Summarize One Log

```bash
python3 tools/frame-report/frame_report.py run-baseline.log
python3 tools/frame-report/frame_report.py run-baseline.log --json
```

## A/B Compare Two Runs

```bash
python3 tools/frame-report/frame_report.py --compare run-baseline.log run-candidate.log
```

## Tests

```bash
python3 -m unittest discover -s tools/frame-report -v
```
