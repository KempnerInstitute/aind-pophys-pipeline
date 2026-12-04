"""Compare classifier HDF5 outputs with the same files of a reference run; print one JSON line."""
import glob
import json
import os
import sys

import h5py
import numpy as np


def read_datasets(path):
    found = {}
    with h5py.File(path, "r") as h5:
        h5.visititems(lambda name, obj: found.__setitem__(name, obj[()]) if isinstance(obj, h5py.Dataset) else None)
    return found


def main(new_root, ref_root):
    result = {"planes": 0, "datasets": 0, "exact": 0, "float_differs": [], "mismatched": [], "max_float_diff": 0.0}
    for new_path in sorted(glob.glob(os.path.join(new_root, "*", "classification", "*classification.h5"))):
        rel = os.path.relpath(new_path, new_root)
        ref_sets = read_datasets(os.path.join(ref_root, rel))
        new_sets = read_datasets(new_path)
        result["planes"] += 1
        for name in sorted(ref_sets):
            result["datasets"] += 1
            ref = np.asarray(ref_sets[name])
            new = np.asarray(new_sets[name]) if name in new_sets else None
            if new is None or new.shape != ref.shape:
                result["mismatched"].append(f"{rel}:{name}")
            elif ref.dtype.kind == "f":
                if np.array_equal(ref, new, equal_nan=True):
                    result["exact"] += 1
                else:
                    result["float_differs"].append(f"{rel}:{name}")
                    diff = float(np.nanmax(np.abs(ref.astype(np.float64) - new.astype(np.float64))))
                    result["max_float_diff"] = max(result["max_float_diff"], diff)
            elif np.array_equal(ref, new):
                result["exact"] += 1
            else:
                result["mismatched"].append(f"{rel}:{name}")
    print(json.dumps(result))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
