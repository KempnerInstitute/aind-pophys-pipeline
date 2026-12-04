"""Summarize classifier GPU benchmark runs: a job folder gets summary.tsv; a parent folder gets one table row per job."""
import json
import os
import re
import statistics
import sys

MARKERS = {
    "roi_start": "Starting: Creating centered ROI images",
    "roi_end": "Completed: Created ROI images",
    "net_start": "starting: running data through network",
    "net_end": "completed: running data through network",
    "stage_start": "stage_start: process_type=Image cell classification",
    "stage_end": "stage_complete: process_type=Image cell classification",
}
TQDM = re.compile(r"(\d+)/(\d+) \[[\d:]+<[^,\]]*,\s*([\d.]+)(it/s|s/it)\]")
COLUMNS = ["rep", "wall_s", "stage_s", "roi_images_s", "roinet_s", "batches", "batches_per_s",
           "gpu_mem_peak_mib", "gpu_util_pct", "gpu_power_w", "device", "check", "max_float_diff"]


def read_env(job_dir):
    env = {}
    with open(os.path.join(job_dir, "env.txt")) as f:
        for line in f:
            key, sep, value = line.rstrip("\n").partition("=")
            if sep:
                env[key] = value
    return env


def number(text):
    try:
        return float(text)
    except ValueError:
        return None


def read_gpu(job_dir):
    samples = []
    path = os.path.join(job_dir, "gpu.csv")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                fields = [number(x.strip()) for x in line.split(",")]
                if len(fields) >= 4 and None not in fields[:3]:
                    samples.append(fields[:4])
    return samples


def interval(times, start, end):
    if start in times and end in times:
        return times[end] - times[start]
    return None


def read_rep(rep_dir, gpu):
    times, bars, device = {}, [], ""
    # tqdm redraws with \r inside one stamped line; universal newlines would split it.
    with open(os.path.join(rep_dir, "run.log"), errors="replace", newline="\n") as f:
        for line in f:
            stamp, _, text = line.partition(" ")
            stamp = number(stamp)
            if stamp is None:
                continue
            for key, marker in MARKERS.items():
                if key not in times and marker in text:
                    times[key] = stamp
            if "Using device:" in text:
                device = text.split("Using device:", 1)[1].strip()
            matches = list(TQDM.finditer(text))
            if matches:
                bars.append((stamp, matches[-1]))
    with open(os.path.join(rep_dir, "timing.txt")) as f:
        start, end = (float(x) for x in f.read().split())
    with open(os.path.join(rep_dir, "compare.json")) as f:
        compare = json.load(f)

    row = {"wall_s": end - start, "stage_s": interval(times, "stage_start", "stage_end"),
           "roi_images_s": interval(times, "roi_start", "roi_end"),
           "roinet_s": interval(times, "net_start", "net_end"), "device": device}
    if "net_start" in times and "net_end" in times:
        in_pass = [m for t, m in bars if times["net_start"] <= t <= times["net_end"] + 1]
        if in_pass:
            done, rate, unit = int(in_pass[-1].group(1)), float(in_pass[-1].group(3)), in_pass[-1].group(4)
            row["batches"] = done
            row["batches_per_s"] = rate if unit == "it/s" else 1.0 / rate
        window = [s for s in gpu if times["net_start"] <= s[0] <= times["net_end"]]
        if window:
            row["gpu_util_pct"] = statistics.mean(s[1] for s in window)
            powers = [s[3] for s in window if s[3] is not None]
            row["gpu_power_w"] = statistics.mean(powers) if powers else None
    in_rep = [s[2] for s in gpu if start <= s[0] <= end]
    row["gpu_mem_peak_mib"] = max(in_rep) if in_rep else None
    passed = compare["planes"] > 0 and not compare["mismatched"] and device.startswith("cuda")
    row["check"] = "pass" if passed else "FAIL"
    row["max_float_diff"] = compare["max_float_diff"]
    return row


def read_job(job_dir):
    gpu = read_gpu(job_dir)
    rows = []
    reps = sorted((d for d in os.listdir(job_dir) if d.startswith("rep-")), key=lambda d: int(d[4:]))
    for rep in reps:
        rep_dir = os.path.join(job_dir, rep)
        if os.path.exists(os.path.join(rep_dir, "compare.json")):
            row = read_rep(rep_dir, gpu)
            row["rep"] = int(rep[4:])
            rows.append(row)
    return rows


def text(value, digits=2):
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def write_tsv(job_dir, rows):
    with open(os.path.join(job_dir, "summary.tsv"), "w") as f:
        f.write("\t".join(COLUMNS) + "\n")
        for row in rows:
            cells = [text(row.get(c)) for c in COLUMNS]
            cells[COLUMNS.index("max_float_diff")] = f"{row['max_float_diff']:.3g}"
            f.write("\t".join(cells) + "\n")


def median(rows, key):
    values = [r[key] for r in rows if r.get(key) is not None]
    return statistics.median(values) if values else None


def table_row(env, rows):
    warm = [r for r in rows if r["rep"] > 0] or rows
    wall = median(warm, "wall_s")
    billing = number(env.get("billing", ""))
    peaks = [r["gpu_mem_peak_mib"] for r in warm if r.get("gpu_mem_peak_mib") is not None]
    cold = [r["wall_s"] for r in rows if r["rep"] == 0]
    return [
        env.get("gpu_name", "").replace("NVIDIA ", ""), env.get("partition", ""), env.get("cpu_model", ""),
        str(len(warm)), text(median(warm, "roinet_s")), text(median(warm, "batches_per_s")),
        text(median(warm, "roi_images_s")), text(median(warm, "stage_s")), text(wall),
        text(cold[0] if cold else None), env.get("install_s", ""),
        text(max(peaks) / 1024 if peaks else None), text(median(warm, "gpu_util_pct"), 0),
        text(billing * wall / 3600 if billing and wall else None, 1),
        "pass" if all(r["check"] == "pass" for r in rows) else "FAIL",
        f"{max(r['max_float_diff'] for r in rows):.2g}",
    ]


HEADER = ["GPU", "Partition", "Host CPU", "Warm runs", "ROInet pass (s)", "Batches/s", "ROI images (s)",
          "Classification stage (s)", "Repetition (s)", "Cold run (s)", "Library install (s)",
          "Peak GPU memory (GiB)", "GPU util. in pass (%)", "Billing per repetition (billing-h)",
          "Output check", "Max float diff"]


def print_table(table):
    print("| " + " | ".join(HEADER) + " |")
    print("|" + " --- |" * len(HEADER))
    for row in table:
        print("| " + " | ".join(row) + " |")


def main(path):
    if os.path.exists(os.path.join(path, "env.txt")):
        rows = read_job(path)
        write_tsv(path, rows)
        print_table([table_row(read_env(path), rows)] if rows else [])
        return
    table = []
    for name in sorted(os.listdir(path)):
        job_dir = os.path.join(path, name)
        if os.path.exists(os.path.join(job_dir, "env.txt")):
            rows = read_job(job_dir)
            if rows:
                table.append(table_row(read_env(job_dir), rows))
            else:
                print(f"{name}: no finished repetitions", file=sys.stderr)
    print_table(table)


if __name__ == "__main__":
    main(sys.argv[1])
