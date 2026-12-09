# Pophys pipeline on the Kempner AI cluster

This folder runs the pophys pipeline on the Kempner AI cluster (FASRC). It is a copy of `pipeline/`
with a Kempner SLURM configuration, job scripts and an environment file.

A head job runs Nextflow on a CPU node. Nextflow submits each pipeline step as its own SLURM job.
For a single-plane session the steps are:

1. Converter
2. Motion correction
3. Movie QC
4. Extraction
5. dF/F
6. Classifier (GPU)
7. Event detection
8. NWB packaging
9. Metadata aggregation

The example is the public single-plane session `single-plane-ophys_869385_2026-11-07_12-33-14`
(36.6 GiB). The step images, the model files, the example session and a Nextflow environment are
already on shared storage (see "Shared inputs"), so the example needs no downloads.

Tested: single-plane sessions. The multiplane steps (decrosstalk) have a configuration but were not
run on this cluster.

Before you start, you need three values: a cluster account, a CPU partition and a GPU partition that
the account can use. The defaults are the `kempner_dev` account, the `kempner_cpu` partition and the
`kempner_rtx` partition. Check your accounts with `sacctmgr show assoc user=$USER format=account`.

## Quick start: the example session

1. Connect to the cluster and get the repository:

   ```bash
   ssh <username>@login.rc.fas.harvard.edu
   git clone https://github.com/AllenNeuralDynamics/aind-pophys-pipeline.git
   ```

2. Make a run directory. The job scripts read `kempner_run.env` from the directory where you run
   `sbatch`, and Nextflow keeps its run history there.

   ```bash
   mkdir -p /path/to/run && cd /path/to/run
   cp /path/to/aind-pophys-pipeline/pipeline/kempner_cluster/kempner_run.env.example kempner_run.env
   cp /path/to/aind-pophys-pipeline/pipeline/kempner_cluster/*.sbatch .
   ```

3. Specify the cluster account, the CPU partition and the GPU partition. Set them at the top of
   `kempner_run.env`:

   | Variable | Value | Default |
   | --- | --- | --- |
   | `DEFAULT_ACCOUNT` | Cluster account for every step job | `kempner_dev` |
   | `DEFAULT_QUEUE` | CPU partition for the CPU steps | `kempner_cpu` |
   | `GPU_QUEUE` | GPU partition for the Classifier step (one partition only) | `kempner_rtx` |

   SLURM reads the head job's account and partition from the `#SBATCH` lines, not from
   `kempner_run.env`. Set the same account and CPU partition in `run_single_plane.sbatch` and
   `prepare_inputs.sbatch`:

   ```bash
   #SBATCH --account=kempner_dev
   #SBATCH --partition=kempner_cpu
   ```

   See "Partitions" for the limits of each partition.

4. In `kempner_run.env`, set these absolute paths:

   | Variable | Value |
   | --- | --- |
   | `PIPELINE_PATH` | `/path/to/aind-pophys-pipeline/pipeline/kempner_cluster` |
   | `PARAMS_FILE` | `/path/to/aind-pophys-pipeline/pipeline_parameters.json` |
   | `RESULTS_PATH` | Output folder, about 49 GB for the example |
   | `WORKDIR` | Nextflow work folder, about 100 GB for the example |

   Put `RESULTS_PATH` and `WORKDIR` on storage that all nodes can reach, for example your lab's
   netscratch folder.

5. Submit the head job:

   ```bash
   sbatch run_single_plane.sbatch
   ```

6. Monitor the run:

   ```bash
   squeue -u $USER                          # head job (nf-head) and step jobs (nf-<n>)
   tail -f head-<jobid>.out                 # Nextflow progress
   less $RESULTS_PATH/nextflow/nextflow.log # full Nextflow log
   ```

   At the end, `head-<jobid>.out` shows all 9 steps complete:

   ```text
   executor >  slurm (9)
   [63/bbb9bf] converter (converter)          | 1 of 1 ✔
   [a9/9d73d8] mot…ection (motion_correction) | 1 of 1 ✔
   ...
   [69/ff4c88] pip…ssing_metadata_aggregator) | 1 of 1 ✔
   Duration    : 57m 15s
   CPU hours   : 8.5
   Succeeded   : 9
   ```

The example run takes about 1 hour when the step jobs do not wait in the queue. The Classifier job
can wait longer in the GPU queue than all the other steps take to run; in one test run on `kempner`
it waited 1 h 33 min. See "Results" for the output, then delete `WORKDIR`.

## Files

| File | Purpose |
| --- | --- |
| `kempner_run.env.example` | All run settings; copy it to `kempner_run.env` |
| `run_single_plane.sbatch` | Head job: runs the pipeline, then merges the step results into `RESULTS_PATH` |
| `prepare_inputs.sbatch` | Downloads a session and the model files, upgrades a v1 `data_description.json`, creates the Nextflow environment if it is missing |
| `upgrade_data_description.py` | Upgrades a v1 `data_description.json` to v2 (run by `prepare_inputs.sbatch`) |
| `nextflow_slurm.config` | Kempner SLURM configuration (see "Changes from pipeline/") |
| `main.nf`, `images.json`, `process_versions.env`, `nextflow.config` | Unchanged copies from `pipeline/` |
| `slurm_submit.sh`, `preflight.sh`, `run_local.sh`, `nextflow_local.config` | Copies from `pipeline/`; default paths point to the repository root |
| `benchmark/classifier_<gpu>.sbatch` | GPU benchmark job for one GPU type (see "GPU benchmark") |
| `benchmark/run_classifier_benchmark.sh` | Runs the Classifier task again on one GPU and times each phase |
| `benchmark/compare_classification.py` | Compares a benchmark output with the reference run (runs in the classifier image) |
| `benchmark/summarize.py` | Makes `summary.tsv` for one job and the results table for all jobs |
| `benchmark/summarize_pipeline.py` | Compares full pipeline runs: end-to-end time, queue waits, billing |

## Settings

`kempner_run.env` holds all settings. All paths must be absolute.

| Variable | Description | Default in the example file |
| --- | --- | --- |
| `DEFAULT_ACCOUNT` | Cluster account for every step | `kempner_dev` |
| `DEFAULT_QUEUE` | CPU partition for the CPU steps | `kempner_cpu` |
| `GPU_QUEUE` | GPU partition for the Classifier step | `kempner_rtx` |
| `GPU_CLUSTER_OPTIONS` | GPU request for the Classifier step | `--gres=gpu:1` |
| `NEXTFLOW_ENV` | Conda environment with Nextflow 24.10.4 and OpenJDK 17 | Shared `software/nextflow_v24.10.4` |
| `NXF_SINGULARITY_LIBRARYDIR` | Folder with the step images (`.img` files) | Shared `images/` |
| `PIPELINE_PATH` | This folder | Placeholder |
| `PARAMS_FILE` | Pipeline parameter file | Placeholder |
| `DATA_PATH` | Model files, mounted in every step at `/tmp/data` | Shared `data/` |
| `SESSION` | Session name in `s3://aind-open-data` | Example session |
| `SESSIONS_DIR` | Folder that holds the session folder | Shared `sessions/` |
| `ACQUISITION_DATA_TYPE` | `single` or `multiplane` | `single` |
| `RESULTS_PATH` | Output folder | Placeholder |
| `WORKDIR` | Nextflow work folder | Placeholder |
| `BENCHMARK_PATH` | Output folder of the GPU benchmark | Placeholder |
| `BENCHMARK_REPEATS` | Number of timed (warm) runs per GPU benchmark job | `10` |

## Partitions

- CPU partition `kempner_cpu`: the head job, `prepare_inputs.sbatch` and all CPU steps run here. The
  partition rejects GPU requests. Its QOS gives each user at most 32 CPUs and 128 GB in total over
  all running jobs, and at most 4 GB per CPU. The head job holds 4 CPUs and 8 GB, so a step job
  can get at most 28 CPUs and 112 GB. A step that asks for more never starts, and the run waits
  forever. The step requests in `nextflow_slurm.config` follow these limits (see "How the head job
  runs").
- GPU partition `kempner_rtx` (RTX PRO 6000 Blackwell, 96 GB): only the Classifier step runs here.
  In the GPU benchmark, it gave the shortest Classifier job and the lowest billing. `kempner`,
  `kempner_h100` and `kempner_h200` also work (see "GPU benchmark"). The Kempner GPU partitions
  reject jobs that do not request a GPU.
- `DEFAULT_QUEUE` and `GPU_QUEUE` must each name one partition: the cluster rejects a
  comma-separated list.
- To keep a step job off a node, add `--exclude=<node>` to `GPU_CLUSTER_OPTIONS`.

If you use another CPU partition, check its limits with `scontrol show partition <name>` and
`sacctmgr show qos <qos>`, and change the step requests in `nextflow_slurm.config` if necessary.

## Run your own session

1. Set `SESSION` to the session name and `SESSIONS_DIR` to your own folder. `DATA_PATH` can stay on
   the shared copy. Set `ACQUISITION_DATA_TYPE` to match the session.
2. Download the session:

   ```bash
   sbatch prepare_inputs.sbatch
   ```

3. When the job ends, check that `prepare-<jobid>.err` shows `0 differences found` from
   `rclone check`. Then submit `run_single_plane.sbatch`.

Do not run `prepare_inputs.sbatch` with the shared `SESSIONS_DIR`. While the job checks the session,
it puts the v1 `data_description.json` back, and a pipeline run that starts at that time fails in
the Metadata aggregation step.

`prepare_inputs.sbatch` runs on a CPU partition and does four tasks:

1. If `NEXTFLOW_ENV` does not exist, it creates the environment with `conda` (`nextflow=24.10.4`,
   `openjdk=17`). The cluster's own Java (1.8) and the `jdk/25` module are outside the range that
   Nextflow 24.10.4 supports (17 to 23).
2. It downloads the model files (about 273 MB) to `DATA_PATH` and checks them with `SHA256SUMS`.
   It does not download files that already pass the check.
3. It downloads the session from `s3://aind-open-data` with `aria2c` and compares the result with
   the bucket (`rclone check`). It skips files that are already complete, so you can submit the job
   again after a time-out.
4. If the session's `data_description.json` uses aind-data-schema v1 (the example session uses
   1.0.4), it upgrades the file to v2 with `aind-metadata-upgrader` inside the aggregator image and
   keeps the original as `data_description.json.v1`. The Metadata aggregation step reads this file
   with the v2 model only.

Each compute-node connection to S3 gets only about 0.3 MiB/s, and long connections can drop.
`aria2c` downloads 8 files at a time with 16 connections each, in 8 MiB segments, and fetches a
dropped segment again on its own (about 22 MiB/s in total). A plain `rclone copy` reached only
2.4 MiB/s. Do not give the pipeline an S3 URL for `--ophys_mount_url`: Nextflow would copy the
session through one slow connection.

## How the head job runs

`run_single_plane.sbatch` runs `slurm_submit.sh`, which runs `preflight.sh` and then Nextflow with
`nextflow_slurm.config`. The head job always adds `-resume`. After a failure, fix the cause and
submit the same job again from the same run directory with the same `WORKDIR`. Nextflow does not
run the finished steps again.

Each step job runs in node-local `/scratch` and copies its output back to `WORKDIR`. A failed step's
output is `.command.log` in the work folder that the error message names.

After Nextflow ends, the head job merges every finished step's results into `RESULTS_PATH` (see
"Troubleshooting") and moves the NWB file into `nwb/`. Until then, `RESULTS_PATH` holds only
`nextflow/` and, at the end, the Metadata aggregation files.

Step requests in `nextflow_slurm.config`, and run time and peak memory for the example session:

| Step | CPUs | Memory | Time limit | Run time | Peak memory |
| --- | --- | --- | --- | --- | --- |
| Converter | 16 | 64 GB | 1 day | 6 min 42 s | 3.3 GB |
| Motion correction | 16 | 64 GB | 1 day | 16 min 59 s | 32.8 GB |
| Movie QC | 16 | 64 GB | 1 day | 40 s | 16.9 GB |
| Extraction | 16 | 64 GB | 1 day | 10 min 4 s | 26.1 GB |
| dF/F | 8 | 32 GB | 12 h | 5 min 33 s | 24.8 GB |
| Classifier (GPU) | 1 GPU | partition default | 1 day | 53 s | 18.6 GB |
| Event detection | 8 | 32 GB | 12 h | 3 min 27 s | 9.6 GB |
| NWB packaging | 8 | 32 GB | 12 h | 19 s | 0.6 GB |
| Metadata aggregation | 4 | 16 GB | 4 h | 5 s | 82 MB |
| Decrosstalk split (multiplane) | 4 | 16 GB | 4 h | — | — |
| Decrosstalk ROI images (multiplane) | 16 | 64 GB | 1 day | — | — |
| Head job | 4 | 8 GB | 3 days | about 50 min, plus queue waits | — |

The run times and peaks come from the example run on `kempner_cpu` and `kempner` with these
requests (`realtime` and `peak_rss` in `trace.txt`). No step asks for more than 64 GB, about twice
the largest peak. dF/F uses all its CPUs, and its peak memory grows with them: 11.8 GB with 4 CPUs,
24.8 GB with 8 CPUs. If you give dF/F more CPUs, give it more memory too. For a larger session, you
can raise a step up to 28 CPUs and 112 GB.

## Results

```text
RESULTS_PATH/
├── plane_0/
│   ├── plane_0.h5         (converted movie)
│   ├── motion_correction/
│   ├── movie_qc/
│   ├── extraction/
│   ├── dff/
│   ├── classification/
│   └── events/
├── nwb/
│   ├── pophys.nwb.zarr/   (NWB file in Zarr format)
│   └── processing.json
├── pophys.nwb.zarr        (link to nwb/pophys.nwb.zarr)
├── nextflow/              (report.html, timeline.html, trace.txt, dag.html, nextflow.log)
├── processing.json
├── quality_control.json
├── data_description.json
└── session.json, rig.json, subject.json, procedures.json
```

See `docs/source/input_output.rst` for the files in each folder. The NWB step writes
`pophys.nwb.zarr` at the results root, where the run-level `processing.json` points. The head job
moves it into `nwb/`, as the docs describe, and leaves a link at the root.

For the example session the results take 49 GB, mostly `plane_0.h5` and the registered movie.
After you check the results, delete `WORKDIR`: it holds every intermediate file.

## Shared inputs

`/n/holylfs06/LABS/kempner_shared/Everyone/workflow/ophys-roi-extraction-2026` holds the inputs
that `kempner_run.env.example` uses:

| Folder | Contents |
| --- | --- |
| `images/` | The 11 step images for tag 4.0.0, with the file names that Nextflow expects (8.1 GB) |
| `data/` | Model files and `SHA256SUMS` (260 MB) |
| `sessions/single-plane-ophys_869385_2026-11-07_12-33-14/` | Example session (37 GB); `data_description.json` upgraded to v2, original in `data_description.json.v1` |
| `software/nextflow_v24.10.4/` | Conda environment with Nextflow 24.10.4 and OpenJDK 17 |

The pipeline only reads these folders. To pull the images for another tag, use
`environment/pull_all.sbatch`.

## GPU benchmark

`benchmark/` measures the Classifier step on the four Kempner GPU types. The Classifier is the only
step that uses a GPU, and only for the ROInet model. The other steps run on `kempner_cpu` and do not
change with the GPU type. The benchmark does not run the pipeline: it runs the Classifier task
again on the Extraction output of a finished run.

| Job script | Partition | GPU |
| --- | --- | --- |
| `classifier_a100.sbatch` | `kempner` | A100-SXM4 40 GB |
| `classifier_h100.sbatch` | `kempner_h100` | H100 80 GB HBM3 |
| `classifier_h200.sbatch` | `kempner_h200` | H200 |
| `classifier_rtx.sbatch` | `kempner_rtx` | RTX PRO 6000 Blackwell |

To run the benchmark:

1. Finish a pipeline run. `RESULTS_PATH` must hold `plane_0/extraction/` (the input) and
   `plane_0/classification/` (the reference for the output check).
2. In `kempner_run.env`, set `BENCHMARK_PATH`. `BENCHMARK_REPEATS` sets the number of warm runs.
3. From the run directory, copy the job scripts and submit them:

   ```bash
   cp /path/to/aind-pophys-pipeline/pipeline/kempner_cluster/benchmark/*.sbatch .
   sbatch classifier_a100.sbatch
   sbatch classifier_h100.sbatch
   sbatch classifier_h200.sbatch
   sbatch classifier_rtx.sbatch
   ```

4. When the jobs end, make the results table:

   ```bash
   python3 /path/to/aind-pophys-pipeline/pipeline/kempner_cluster/benchmark/summarize.py $BENCHMARK_PATH
   ```

Each job asks for 16 CPUs and 60 GB, the same request as the Classifier step. The job:

1. Copies the inputs and the model files to node-local `/scratch`.
2. Installs the classifier library once and records the time.
3. Runs the Classifier task one time cold and `BENCHMARK_REPEATS` times warm. It uses the
   container options of `nextflow_slurm.config` and the shell functions of `main.nf`.
4. Samples `nvidia-smi` every 0.25 s and compares each output with the reference. The task output
   and the GPU samples stay on node-local disk until each run ends, because write stalls on the
   shared file system delayed the time stamps by up to 21 s.
5. Writes `BENCHMARK_PATH/<partition>-<jobid>/`:
   - `env.txt`: node, CPU, GPU, driver, PyTorch and CUDA versions, billing weight
   - `install.log`, `gpu.csv`
   - `rep-<i>/run.log` (task output with a time stamp on each line), `rep-<i>/compare.json`
   - `summary.tsv`: one row per run

The table columns:

- ROInet pass: from `starting: running data through network` to `completed: running data through
  network`. This is the GPU part of the step.
- Batches/s: from the progress bar of the ROInet pass.
- ROI images: CPU work before the ROInet pass.
- Classification stage: from the library's `stage_start` to `stage_complete`. It includes the ROI
  images, the ROInet pass and the ONNX soma and dendrite models, which run on the CPU.
- Repetition: the full task, from container start to exit, without the library install. Medians
  are over the warm runs; Cold run is run 0.
- Billing per repetition: the job's billing weight multiplied by the repetition time.
- Output check: `pass` when the device is `cuda:0` and every integer and label dataset is the same
  as in the reference. Max float diff is the largest difference in a float dataset.

### Classifier results

Results for the example session (one plane, 32 ROInet batches), measured on 2026-12-04. Values are
medians of 10 warm runs.

| GPU | Host CPU | ROInet pass (s) | Batches/s | ROI images (s) | Classification stage (s) | Repetition (s) | Cold run (s) | Peak GPU memory (GiB) | GPU util. in pass (%) | Billing per repetition (billing-h) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A100-SXM4 40 GB | Intel Xeon Platinum 8358 | 3.17 | 10.1 | 1.82 | 18.7 | 34.8 | 35.5 | 0.78 | 8 | 8.2 |
| H100 80 GB HBM3 | AMD EPYC 9454 | 2.87 | 11.2 | 1.48 | 19.0 | 34.4 | 41.9 | 0.96 | 7 | 25.5 |
| H200 | AMD EPYC 9374F | 2.62 | 12.2 | 1.31 | 16.2 | 30.7 | 37.0 | 0.96 | 1 | 22.8 |
| RTX PRO 6000 Blackwell | AMD EPYC 9555 | 2.36 | 13.6 | 1.08 | 15.8 | 28.5 | 30.5 | 0.96 | 3 | 5.6 |

- All 44 outputs passed the check. The labels are the same as in the reference run (A100).
  `soma/probabilities` and `dendrites/probabilities` differ by at most 1.9e-4 on the H100, H200 and
  RTX PRO 6000.
- The PyTorch build in the classifier image has sm_120 kernels, so the RTX PRO 6000 needs no other
  image.
- The host CPU sets most of the step time. In the ROInet pass, 16 PyTorch DataLoader workers
  (`CO_CPUS`) prepare the ROI images on the CPU. The GPU is busy for less than 15% of the pass. The
  ROInet pass times thus have the same order as the ROI images times, which use only the CPU. H100
  and H200 have the same GPU architecture, but the H200 nodes have a faster CPU and a shorter pass.
  The benchmark cannot measure the GPU speed apart from the CPU speed for this model.
- The Classifier task takes less than 1 min of a pipeline run of about 50 min. The GPU type changes
  the run time by a few seconds. The queue wait and the billing weight have a larger effect: the
  RTX PRO 6000 partition gave the shortest step and the lowest billing, about 70% of the A100
  billing and 25% of the H100 and H200 billing.

### End-to-end runs

To compare full pipeline runs, run the pipeline one time for each GPU partition. Only the
Classifier job changes partition; the other steps stay on `DEFAULT_QUEUE`.

1. Make one run directory for each GPU partition, with its own `kempner_run.env` and a copy of
   `run_single_plane.sbatch`. In each `kempner_run.env`, set `GPU_QUEUE` to the partition, and set
   a new `RESULTS_PATH` and `WORKDIR`. A new run directory and `WORKDIR` give a fresh run, because
   `-resume` finds no earlier tasks.
2. Submit the runs one after the other. Submit the first head job, then add
   `#SBATCH --dependency=afterany:<job ID of the previous head job>` to each next copy before you
   submit it. The `kempner_cpu` QOS (32 CPUs and 128 GB per user) cannot hold the steps of two runs
   at the same time, so runs at the same time wait for each other and the times are not comparable.
3. When the runs end, make the tables:

   ```bash
   python3 /path/to/aind-pophys-pipeline/pipeline/kempner_cluster/benchmark/summarize_pipeline.py \
       /path/to/results-a100 /path/to/results-h100 /path/to/results-h200 /path/to/results-rtx
   ```

The script reads `nextflow/trace.txt` of each run for the step job IDs, and `sacct` for the times
and the billing weight of each job. The table columns:

- End to end: from the submission of the first step job to the end of the last step job. It does
  not include the queue wait of the head job or the merge of the results after the run.
- Classifier queue wait: from the submission to the start of the Classifier job.
- Classifier job: the Slurm run time of the Classifier job, with the library install and the
  container start.
- Classifier slack: from the end of the Classifier job to the end of the last other step before the
  NWB step. The NWB step needs both the Classifier and the event detection outputs. A negative
  value is the time that the NWB step waited for the Classifier.
- CPU steps run time and queue wait: the sums over all step jobs except the Classifier.
- Billing: the billing weight of each job multiplied by its run time. The head job is not included.

### End-to-end results

Four fresh runs of the example session on 2026-12-04, one after the other. The CPU steps ran on
`kempner_cpu` in every run. A run started when the CPU steps of the run before it had ended, so
the CPU steps of two runs never ran at the same time.

| Classifier partition | End to end | Classifier queue wait | Classifier job | Classifier slack | CPU steps run time | CPU steps queue wait | CPU steps billing (billing-h) | Classifier billing (billing-h) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `kempner` (A100) | 2:49:27 | 1:52:48 | 0:01:22 | -1:41:32 | 1:04:31 | 0:03:35 | 19.2 | 19.5 |
| `kempner_h100` (H100) | 0:53:17 | 0:03:59 | 0:01:28 | 0:06:47 | 0:49:00 | 0:04:19 | 14.5 | 65.2 |
| `kempner_h200` (H200) | 1:52:59 | 0:44:46 | 0:01:29 | -0:04:52 | 1:14:54 | 0:32:59 | 22.8 | 66.0 |
| `kempner_rtx` (RTX PRO 6000) | 1:22:16 | 0:00:04 | 0:00:58 | 0:13:08 | 0:55:57 | 0:27:35 | 16.9 | 11.3 |

| Step job run time | `kempner` | `kempner_h100` | `kempner_h200` | `kempner_rtx` |
| --- | --- | --- | --- | --- |
| Converter | 0:09:25 | 0:08:54 | 0:10:41 | 0:09:04 |
| Motion correction | 0:24:43 | 0:14:43 | 0:37:18 | 0:26:08 |
| Movie QC | 0:01:08 | 0:01:14 | 0:01:17 | 0:00:51 |
| Extraction | 0:15:28 | 0:13:04 | 0:12:45 | 0:09:46 |
| dF/F | 0:08:59 | 0:05:43 | 0:08:58 | 0:05:35 |
| Event detection | 0:03:28 | 0:04:04 | 0:02:39 | 0:03:30 |
| Classifier | 0:01:22 | 0:01:28 | 0:01:29 | 0:00:58 |
| NWB packaging | 0:01:09 | 0:01:08 | 0:01:02 | 0:00:44 |
| Metadata aggregation | 0:00:11 | 0:00:10 | 0:00:14 | 0:00:19 |

- All four runs completed all 9 steps.
- The queue waits set the end-to-end time, not the GPU. The Classifier runs at the same time as
  dF/F and event detection, so it delays the run only when its queue wait is longer than those two
  steps. The A100 Classifier waited 1 h 53 min and delayed the NWB step by 1 h 42 min. The H200
  Classifier waited 45 min and delayed it by 5 min. The H100 and RTX PRO 6000 Classifiers finished
  before event detection and did not delay the run.
- The Classifier job took 58 s to 89 s on every GPU type, with the library install. The GPU queue
  wait went from 4 s to 1 h 53 min on the same day. A queue wait depends on the load at the time of
  the run, so one run per partition does not show which partition is faster to start.
- The CPU steps changed more from run to run than the Classifier changed between GPU types. Motion
  correction took 14.7 min to 37.3 min with the same inputs, on different `kempner_cpu` nodes that
  other jobs share. The CPU steps queue wait came from the load on `kempner_cpu` and from other
  jobs of the same user, which count against the same QOS limit.
- The Classifier billing follows the GPU billing weight: the RTX PRO 6000 Classifier cost 11.3
  billing-h, less than all CPU steps of its run. On H100 and H200, the Classifier cost 2.9 to 4.5
  times the billing of all CPU steps of its run.

## Troubleshooting

- A step job stays pending with the reason `QOSMaxMemoryPerUser` or `QOSMaxCpuPerUserLimit`: your
  running jobs on `kempner_cpu`, including the head job, already use the per-user limit (32 CPUs,
  128 GB). The step starts when other jobs end. If no other job of yours runs, the step asks for
  more than 28 CPUs or 112 GB; lower its request in `nextflow_slurm.config`.
- A step fails with `[Errno 39] Directory not empty: 'build/bdist...'` while it installs its
  processing library: setuptools cannot build some libraries (for example the dF/F library) in a
  work folder on NFS. `scratch = '/scratch'` in `nextflow_slurm.config` runs every step on
  node-local disk; keep it.
- The Classifier fails with `CUDA error: CUDA-capable device(s) is/are busy or unavailable`: the GPU
  that SLURM gave the job is faulty. A plain CUDA program on that node fails in the same way
  (`cuDevicePrimaryCtxRetain` returns 999). Find the node with `sacct -j <jobid> -o NodeList`,
  exclude it with `GPU_CLUSTER_OPTIONS="--gres=gpu:1 --exclude=<node>"`, report it to FASRC, and
  submit the head job again. A job on a faulty GPU fails at once and frees the GPU, so new jobs
  keep landing on it.
- The Metadata aggregation step fails with `validation errors for DataDescription` (`modalities`
  field required, `modality`, `platform`, `label` not permitted): the session has a v1
  `data_description.json`. Run `prepare_inputs.sbatch` again; it upgrades the file. All steps run
  again after the upgrade, because every step reads the session JSON files.
- The run stops with `Failed to publish file: .../capsule/results/plane_0` and
  `DirectoryNotEmptyException`, or `RESULTS_PATH/plane_0` holds only one step folder (for example
  `events/`): in `main.nf`, every step publishes its whole plane folder to `RESULTS_PATH`, and each
  publish replaces the previous step's folder. If a step ends while the previous step's copy still
  runs, the delete fails and Nextflow stops the run. This is a `main.nf` issue on SLURM and local
  runs. `nextflow_slurm.config` turns off `publishDir` for all steps except Metadata aggregation.
  After Nextflow ends, `run_single_plane.sbatch` lists the run's tasks with `nextflow log last` and
  merges each task's `capsule/results` into `RESULTS_PATH` with `rsync`. To repair an older run,
  submit the head job again; `-resume` reuses all steps and the merge runs.

## Changes from pipeline/

- `nextflow_slurm.config`:
  - CPU steps on `kempner_cpu` and the Classifier on `kempner_rtx`, with `--account` from
    `DEFAULT_ACCOUNT` (default `kempner_dev`) on every step
  - CPU step requests fit the `kempner_cpu` QOS: 4 GB per CPU, at most 16 CPUs and 64 GB per step
    (`pipeline/` asks for up to 128 GB)
  - Classifier: account plus `GPU_CLUSTER_OPTIONS` (default `--gres=gpu:1`), partition `GPU_QUEUE`
  - `scratch = '/scratch'`: every step runs on node-local disk and copies its outputs back
  - `publishDir` turned off for all steps except Metadata aggregation; the head job merges the step
    results (see "Troubleshooting")
  - `libraryDir` set from `NXF_SINGULARITY_LIBRARYDIR` (default: the shared image folder), so no
    step pulls an image
  - step jobs named `nf-<n>`, because SLURM job names are visible to all users
  - `DATA_PATH` fallback `../../data` (the repository root)
- `slurm_submit.sh`, `preflight.sh`, `run_local.sh`, `nextflow_local.config`: default paths point to
  the repository root (`../../`), because this folder is one level deeper than `pipeline/`.
