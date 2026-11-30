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

3. In `kempner_run.env`, set these absolute paths:

   | Variable | Value |
   | --- | --- |
   | `PIPELINE_PATH` | `/path/to/aind-pophys-pipeline/pipeline/kempner_cluster` |
   | `PARAMS_FILE` | `/path/to/aind-pophys-pipeline/pipeline_parameters.json` |
   | `RESULTS_PATH` | Output folder, about 49 GB for the example |
   | `WORKDIR` | Nextflow work folder, about 100 GB for the example |

   Put `RESULTS_PATH` and `WORKDIR` on storage that all nodes can reach, for example your lab's
   netscratch folder. If you do not use the `kempner_dev` account, set `DEFAULT_ACCOUNT` and the
   `#SBATCH --account` line in `run_single_plane.sbatch` to your account.

4. Submit the head job:

   ```bash
   sbatch run_single_plane.sbatch
   ```

5. Monitor the run:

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

The example run takes about 1 hour when the step jobs do not wait in the queue. See "Results" for
the output, then delete `WORKDIR`.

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

## Settings

`kempner_run.env` holds all settings. All paths must be absolute.

| Variable | Description | Default in the example file |
| --- | --- | --- |
| `DEFAULT_ACCOUNT` | SLURM account for every step | `kempner_dev` |
| `DEFAULT_QUEUE` | Partition for the CPU steps | `shared` |
| `GPU_QUEUE` | One partition for the Classifier step | `kempner` |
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

Partitions: all Kempner partitions are GPU nodes, and they reject jobs that do not request a GPU.
The head job and the CPU steps therefore run on `shared`, and only the Classifier step runs on a
Kempner GPU partition. `GPU_QUEUE` must name one partition: the cluster rejects a comma-separated
list. To keep a step job off a node, add `--exclude=<node>` to `GPU_CLUSTER_OPTIONS`.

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
"Troubleshooting") and moves the NWB file into `nwb/`.

Step times and peak memory for the example session:

| Step | Run time | Peak memory |
| --- | --- | --- |
| Converter | 3 min 54 s | 3.3 GB |
| Motion correction | 14 min 13 s | 32.9 GB |
| Movie QC | 1 min 6 s | 16.9 GB |
| Extraction | 14 min 3 s | 26.1 GB |
| dF/F | 16 min 7 s | 11.8 GB |
| Classifier (A100) | 55 s | 18.9 GB |
| Event detection | 2 min 27 s | 5.0 GB |
| NWB packaging | 23 s | 1.0 GB |
| Metadata aggregation | 7 s | 50 MB |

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

## Troubleshooting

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
- `RESULTS_PATH/plane_0` holds only one step folder (for example `events/`): every step also
  outputs its whole plane folder, so Nextflow's `publishDir` drops the nested step files as
  duplicates and each step's plane folder replaces the previous one. This is a `main.nf` issue on
  SLURM and local runs. `run_single_plane.sbatch` fixes the result after Nextflow ends: it lists
  the run's tasks with `nextflow log last` and merges each task's `capsule/results` into
  `RESULTS_PATH` with `rsync`. To repair an older run, submit the head job again; `-resume` reuses
  all steps and the merge runs.

## Changes from pipeline/

- `nextflow_slurm.config`:
  - CPU steps on `shared` and the Classifier on `kempner`, with `--account` from
    `DEFAULT_ACCOUNT` (default `kempner_dev`) on every step
  - Classifier: account plus `GPU_CLUSTER_OPTIONS` (default `--gres=gpu:1`), partition `GPU_QUEUE`
  - `scratch = '/scratch'`: every step runs on node-local disk and copies its outputs back
  - `libraryDir` set from `NXF_SINGULARITY_LIBRARYDIR` (default: the shared image folder), so no
    step pulls an image
  - step jobs named `nf-<n>`, because SLURM job names are visible to all users
  - `DATA_PATH` fallback `../../data` (the repository root)
- `slurm_submit.sh`, `preflight.sh`, `run_local.sh`, `nextflow_local.config`: default paths point to
  the repository root (`../../`), because this folder is one level deeper than `pipeline/`.
