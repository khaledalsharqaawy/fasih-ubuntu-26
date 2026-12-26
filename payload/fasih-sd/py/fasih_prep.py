# -*- coding: utf-8 -*-
"""Diacritize Arabic text with Rawi (from the Fasih project, GPL-3.0) using onnxruntime.
prep(text) returns the text with harakat, ready for the RHVoice Arabic voices."""
import os, sys, json, types, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
_PYLIBS = os.path.join(HERE, "pylibs")
_TAG = "cpython-%d%d" % sys.version_info[:2]
def _bundled_ok():
    """True when the bundled numpy/onnxruntime were built for this Python."""
    try:
        return any(_TAG in name for name in os.listdir(os.path.join(_PYLIBS, "numpy", "_core")))
    except OSError:
        return False
if _bundled_ok():
    sys.path.insert(0, _PYLIBS)
pkg = types.ModuleType("fasih"); pkg.__path__ = [os.path.join(HERE, "fasih")]
sys.modules["fasih"] = pkg
import numpy as np
import onnxruntime as ort
from fasih.arabic import ar_tashkeel as T


class _Rawi(T._Rawi):
    def __init__(self, p):
        v = json.load(open(os.path.join(os.path.dirname(p), "vocab.json"), encoding="utf-8"))
        self.char_to_idx = v["char_to_idx"]; self.diac_to_idx = v["diac_to_idx"]
        self.idx_to_diac = {x: k for k, x in self.diac_to_idx.items()}
        self._unk_id = self.char_to_idx.get("<UNK>", 1); self._res_cache = None
        so = ort.SessionOptions(); so.intra_op_num_threads = 2
        self.s = ort.InferenceSession(p, so, providers=["CPUExecutionProvider"])

    def _classes(self, ids):
        return self.s.run(None, {"input": np.array([ids], dtype=np.int64)})[0][0].tolist()


T._Rawi = _Rawi
from fasih import arabic_pipeline as P
P.options = {}
try:
    from fasih.pbt import dictionary_manager as _dm
    _dm.load_default()
except Exception:
    pass


def prep(text):
    return P.process(text)


if __name__ == "__main__":
    data = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    print(prep(data))
