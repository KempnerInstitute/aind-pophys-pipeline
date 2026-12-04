"""Compare finished pipeline runs: give the RESULTS_PATH of each run; reads nextflow/trace.txt and sacct."""
import csv
import datetime
import os
import re
import subprocess
import sys

SACCT_FIELDS = ["JobID", "Partition", "NodeList", "Submit", "Start", "End", "ElapsedRaw", "AllocTRES"]


def read_trace(results_path):
    with open(os.path.join(results_path, "nextflow", "trace.txt")) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    labels = [row["name"].split(" (")[0] for row in rows]
    return [(label if labels.count(label) == 1 else row["name"], row["native_id"])
            for label, row in zip(labels, rows)]


def timestamp(text):
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S")


def read_jobs(job_ids):
    out = subprocess.run(["sacct", "-X", "-n", "-P", "-j", ",".join(job_ids), "-o", ",".join(SACCT_FIELDS)],
                         stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
    jobs = {}
    for line in out.splitlines():
        job = dict(zip(SACCT_FIELDS, line.split("|")))
        billing = re.search(r"billing=([\d.]+)", job["AllocTRES"])
        gpu = re.search(r"gres/gpu:([^=,]+)=", job["AllocTRES"])
        jobs[job["JobID"]] = {
            "partition": job["Partition"], "node": job["NodeList"],
            "submit": timestamp(job["Submit"]), "start": timestamp(job["Start"]), "end": timestamp(job["End"]),
            "run_s": int(job["ElapsedRaw"]), "billing": float(billing.group(1)) if billing else 0.0,
            "gpu": gpu.group(1) if gpu else "",
        }
    return jobs


def clock(seconds):
    seconds = int(round(seconds))
    sign = "-" if seconds < 0 else ""
    hours, rest = divmod(abs(seconds), 3600)
    return f"{sign}{hours}:{rest // 60:02d}:{rest % 60:02d}"


def summarize(results_path):
    steps = read_trace(results_path)
    jobs = read_jobs([job_id for _, job_id in steps])
    run = {"name": os.path.basename(os.path.normpath(results_path)), "steps": {}}
    for label, job_id in steps:
        job = jobs[job_id]
        job["wait_s"] = (job["start"] - job["submit"]).total_seconds()
        job["billing_h"] = job["billing"] * job["run_s"] / 3600
        run["steps"][label] = job
    classifier = run["steps"]["classifier"]
    cpu_steps = [job for label, job in run["steps"].items() if label != "classifier"]
    nwb = run["steps"].get("ophys_nwb")
    other_ends = [job["end"] for job in cpu_steps if nwb and job["end"] <= nwb["submit"]]
    run.update({
        "gpu": classifier["gpu"].replace("nvidia_", ""), "partition": classifier["partition"],
        "end_to_end_s": (max(j["end"] for j in run["steps"].values())
                         - min(j["submit"] for j in run["steps"].values())).total_seconds(),
        "classifier_slack_s": (max(other_ends) - classifier["end"]).total_seconds() if other_ends else None,
        "cpu_wait_s": sum(job["wait_s"] for job in cpu_steps),
        "cpu_run_s": sum(job["run_s"] for job in cpu_steps),
        "cpu_billing_h": sum(job["billing_h"] for job in cpu_steps),
    })
    return run


def print_table(header, rows):
    print("| " + " | ".join(header) + " |")
    print("|" + " --- |" * len(header))
    for row in rows:
        print("| " + " | ".join(row) + " |")


def main(paths):
    runs = [summarize(path) for path in paths]
    print_table(
        ["Run", "Classifier partition", "GPU", "End to end", "Classifier queue wait", "Classifier job",
         "Classifier slack", "CPU steps run time", "CPU steps queue wait",
         "CPU steps billing (billing-h)", "Classifier billing (billing-h)"],
        [[r["name"], r["partition"], r["gpu"], clock(r["end_to_end_s"]),
          clock(r["steps"]["classifier"]["wait_s"]), clock(r["steps"]["classifier"]["run_s"]),
          clock(r["classifier_slack_s"]) if r["classifier_slack_s"] is not None else "",
          clock(r["cpu_run_s"]), clock(r["cpu_wait_s"]), f"{r['cpu_billing_h']:.1f}",
          f"{r['steps']['classifier']['billing_h']:.1f}"] for r in runs])
    print()
    labels = list(runs[0]["steps"])
    print_table(["Step job run time"] + [r["partition"] for r in runs],
                [[label] + [clock(r["steps"][label]["run_s"]) if label in r["steps"] else "" for r in runs]
                 for label in labels])


if __name__ == "__main__":
    main(sys.argv[1:])
