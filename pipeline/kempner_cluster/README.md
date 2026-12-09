# Pophys pipeline on the Kempner cluster

Nextflow submits each processing step as a SLURM job. Only the classifier uses a GPU.
The single-plane example, container images, models, and Nextflow environment are on
shared storage; no downloads are needed. Multiplane processing is untested on Kempner.

## Run the example

From `pipeline/kempner_cluster` on the cluster, create a run directory:

```bash
pipeline_dir=$(pwd -P)
mkdir -p ~/pophys-run && cd ~/pophys-run
cp "$pipeline_dir/kempner_run.env.example" kempner_run.env
cp "$pipeline_dir"/*.sbatch .
```

Edit `kempner_run.env` before submitting:

- Set `PIPELINE_PATH` to the absolute path of `pipeline/kempner_cluster` and `PARAMS_FILE`
  to the absolute path of `pipeline_parameters.json` at the repository root.
- Set `RESULTS_PATH` and `WORKDIR` to separate absolute paths on shared storage.
  The example uses about **49 GB for results** and **100 GB for work files**.
- Check `DEFAULT_ACCOUNT` (`kempner_dev`), `DEFAULT_QUEUE` (`kempner_cpu`), and
  `GPU_QUEUE` (`kempner_rtx`). If you change the account or CPU partition, update the
  corresponding `#SBATCH` lines in the copied scripts too.

```bash
sbatch run_single_plane.sbatch
```

Follow progress in `head-<jobid>.out`. After a failure, resubmit from the same directory
with the same `WORKDIR` to reuse completed steps. Under `RESULTS_PATH`, `plane_0/` holds
the step outputs, `nwb/pophys.nwb.zarr` holds the packaged dataset, and `nextflow/` holds
the logs and trace. Keep `WORKDIR` until you have checked the results.

For another session, set `SESSION`, `ACQUISITION_DATA_TYPE`, and a **writable `SESSIONS_DIR`
of your own**. Submit `sbatch prepare_inputs.sbatch` and let it finish successfully before
submitting the pipeline. Do not prepare inputs in the shared example directory: preparation
rewrites session metadata.

## Resource usage

Measured on the 36.6 GiB example session (`single-plane-ophys_869385_2026-11-07_12-33-14`)
with CPU steps on `kempner_cpu` and the classifier on an A100. Values are task execution
time (`realtime`) and peak host memory (`peak_rss`) from `nextflow/trace.txt`.

| Step | Run time (min:sec) | Peak host memory |
| --- | ---: | ---: |
| Converter | 6:42 | 3.3 GB |
| Motion correction | 16:59 | 32.8 GB |
| Movie QC | 0:40 | 16.9 GB |
| Extraction | 10:04 | 26.1 GB |
| dF/F | 5:33 | 24.8 GB |
| Classifier | 0:53 | 18.6 GB |
| Event detection | 3:27 | 9.6 GB |
| NWB packaging | 0:19 | 0.6 GB |
| Metadata aggregation | 0:05 | 82 MB |

The [classifier benchmark](benchmark/) reruns the classifier on the same extraction
output. Times below are medians of 10 warm runs, exclude installation, and include CPU
preprocessing. Host CPUs differ across GPU types.

| GPU | Classifier run time | Peak GPU memory |
| --- | ---: | ---: |
| A100 | 34.8 s | 0.78 GiB |
| H100 | 34.4 s | 0.96 GiB |
| H200 | 30.7 s | 0.96 GiB |
| RTX PRO 6000 Blackwell | 28.5 s | 0.96 GiB |
