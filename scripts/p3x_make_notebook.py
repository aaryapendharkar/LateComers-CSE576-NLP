"""Writes notebooks/p3x_supplemental_sol.ipynb (EXPLORATORY supplemental Sol session)."""
import json
import sys

cells = []


def md(s):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": s.strip("\n")})


def code(s):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})


md(r"""
# P3X: EXPLORATORY supplemental A100 session (post-hoc; not part of the frozen D1/D2 benchmark)

Run inside the SAME Sol Jupyter session (GPU node). Reuses the environment and cached models in
`/scratch/$USER/cse576_p3_final/`; the new code goes to `p3x_supp/`, results to `p3x_out/`, archives to `p3x_exports/`.
The completed benchmark (`p3_variants/`, `p3_gpu_variants_results.zip`) is only read and is hashed before and after.

Run the cells in order. Cell 5 is the only long one: it stops itself 10 minutes before the Slurm deadline,
checkpoints every row and writes `p3x_exports/p3x_course_results.zip` after every stage.
""")
md("## 1. Compute node, GPU, and the actual time left")
code(r'''
import os, sys, re, json, hashlib, zipfile, shutil, subprocess, socket, getpass, time
def sh(cmd, check=True):
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True, executable="/bin/bash")
    if check and r.returncode:
        raise RuntimeError(f"failed: {cmd}\n{r.stdout}{r.stderr}")
    return r.stdout.strip()
def run(*args, env=None):
    print("$", " ".join(map(str, args)), flush=True)
    p = subprocess.Popen([str(a) for a in args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
    for line in p.stdout:
        if "it/s]" not in line and "s/it]" not in line:
            print(line, end="", flush=True)
    if p.wait():
        raise RuntimeError(f"exit {p.returncode}")
HOST, JOB = socket.gethostname(), os.environ.get("SLURM_JOB_ID")
assert JOB and "login" not in HOST.lower(), "run only inside the Slurm GPU session, never on a login node"
name, mem = sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits").splitlines()[0].split(",")[:2]
assert float(mem) * 2**20 / 1e9 >= 30, "needs the A100"
def parse_left(s):
    s = s.strip(); d = 0
    if "-" in s: d, s = s.split("-", 1); d = int(d)
    p = [int(x) for x in s.split(":")]
    while len(p) < 3: p.insert(0, 0)
    return d * 86400 + p[0] * 3600 + p[1] * 60 + p[2]
LEFT = parse_left(sh(f"squeue -h -j {JOB} -o %L"))
DEADLINE = time.time() + LEFT
print(f"{HOST} | job {JOB} | {name.strip()} | time left {LEFT/60:.1f} min (usable {(LEFT-600)/60:.1f} min after the 10-min export reserve)")
assert LEFT > 15 * 60, "less than 15 minutes left: do not start (export what exists with cell 6)"
''')
md("## 2. Reuse the existing environment and cached models (no install, no downloads)")
code(r'''
BASE = f"{os.environ.get('P3_SCRATCH') or '/scratch/' + getpass.getuser()}/cse576_p3_final"
envs = sorted(p for p in os.listdir(BASE) if p.startswith("env-py313-torch2.14.1-"))
assert envs, f"no existing environment in {BASE}"
PY = f"{BASE}/{envs[0]}/bin/python"
for var, sub in [("HF_HOME", "hf_home"), ("XDG_CACHE_HOME", "xdg"), ("TORCH_HOME", "torch"), ("TRITON_CACHE_DIR", "triton")]:
    os.environ[var] = f"{BASE}/cache/{sub}"
os.environ.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
                   "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
                   "OMP_NUM_THREADS": os.environ.get("SLURM_CPUS_ON_NODE", "4")})
os.environ.pop("CSE576_CONFIG", None)
print(sh(f"{PY} -c \"import torch, transformers; print(torch.__version__, transformers.__version__, torch.cuda.get_device_name(0))\""))
DONE_ZIP = f"{BASE}/p3_gpu_variants_results.zip"
DONE_RUN = f"{BASE}/p3_variants/results/gap1/gpu_variants/gpu_variants.jsonl"
def fingerprint():
    out = {}
    for p in (DONE_ZIP, DONE_RUN, f"{BASE}/p3_variants/configs/local.yaml"):
        out[p] = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None
    return out
BEFORE = fingerprint()
print(json.dumps(BEFORE, indent=1))
if BEFORE[DONE_ZIP] != "199bf4d6080268dc0253ed2cb15068d89e51904d065f07672b45b974c3c9d76a":
    print("NOTE: the results zip on scratch is not the copy you downloaded (199bf4d6...); the checks below use the run file")
assert BEFORE[DONE_RUN], "completed run not found (expected the benchmark folder p3_variants/)"
''')
md("## 3. New code in its own folder (upload `p3x_supp.zip` to the same scratch folder first)")
code(r'''
SZIP = f"{BASE}/p3x_supp.zip"
assert os.path.exists(SZIP), f"upload p3x_supp.zip to {BASE}"
print("zip sha256", hashlib.sha256(open(SZIP, "rb").read()).hexdigest())
SUPP = f"{BASE}/p3x_supp"
with zipfile.ZipFile(SZIP) as z:
    zc = json.loads(z.read("DEPLOY_MANIFEST.json"))["commit"]
    if os.path.exists(SUPP) and json.load(open(f"{SUPP}/DEPLOY_MANIFEST.json"))["commit"] != zc:
        os.rename(SUPP, f"{SUPP}.old_{int(time.time())}")
    if not os.path.exists(SUPP):
        z.extractall(SUPP)
os.chdir(SUPP)
man = json.load(open("DEPLOY_MANIFEST.json"))
bad = [p for p, h in man["files"].items() if hashlib.sha256(open(p, "rb").read()).hexdigest() != h]
assert not bad, bad[:5]
shutil.copy(f"{BASE}/p3_variants/configs/local.yaml", "configs/local.yaml")   # the completed run's 8B settings
print("commit", man["commit"], "|", len(man["files"]), "files verified |", open("configs/local.yaml").read().replace("\n", " "))
OUT, EXP = f"{BASE}/p3x_out", f"{BASE}/p3x_exports"
os.makedirs(OUT, exist_ok=True); os.makedirs(EXP, exist_ok=True)
ENV = dict(os.environ, P3X_OUT=OUT, P3X_EXPORT=f"{EXP}/p3x_course_results.zip", P3X_DEADLINE_EPOCH=str(DEADLINE))
''')
md("## 4. Pre-flight (CPU, ~1 min): frozen defense hashes, inputs, mock end-to-end")
code(r'''
r = subprocess.run([PY, "-m", "pytest", "-q", "tests/test_p3x.py"], text=True, capture_output=True, env=dict(ENV, P3X_OUT="", P3X_EXPORT=""))
print("\n".join((r.stdout + r.stderr).strip().splitlines()[-3:]))
assert r.returncode == 0, "pre-flight failed: stop"
''')
md(r"""
## 5. GPU: all stages in priority order, time-aware (the only long cell)
p1_main (D2-withheld variants: A blind adjudication, B_tag oracle tags, B_drop oracle removal) → p1_clean (clean
controls) → p2_build (synthetic QA from documents, then FREEZE) → p2_eval (held-out questions) → p1_rest (originals,
query-independent). Safe to rerun: finished rows are skipped. If the kernel dies, the rows are already on scratch.
""")
code(r'''
run(PY, "scripts/p3x_gpu.py", "auto", env=ENV)
''')
md("## 6. Export (CPU; run this even if cell 5 was interrupted)")
code(r'''
run(PY, "scripts/p3x_gpu.py", "export", env=ENV)
run(PY, "scripts/p3x_gpu.py", "summary", env=ENV)
''')
md("## 7. Verify the completed benchmark was not touched, and copy the archive for download")
code(r'''
AFTER = fingerprint()
assert AFTER == BEFORE, f"completed results changed: {AFTER}"
HOME_OUT = os.path.expanduser("~/cse576_p3_final_results"); os.makedirs(HOME_OUT, exist_ok=True)
src = f"{EXP}/p3x_course_results.zip"
shutil.copy(src, HOME_OUT)
print("completed benchmark unchanged:", True)
print("download:", src, "or", f"{HOME_OUT}/p3x_course_results.zip")
print("sha256", hashlib.sha256(open(src, "rb").read()).hexdigest())
''')

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
for i, c in enumerate(nb["cells"]):
    c["id"] = f"p3x-{i:02d}"
    c["source"] = c["source"].splitlines(keepends=True)
json.dump(nb, open(sys.argv[1], "w"), indent=1)
print(len(cells), "cells")
