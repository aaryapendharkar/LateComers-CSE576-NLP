"""The ASU Sol notebook runs the same experiment as the Colab notebook (static checks; no GPU)."""
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLAB = ROOT / "notebooks/p3_variants_gpu.ipynb"
SOL = ROOT / "notebooks/p3_variants_gpu_sol.ipynb"


def code_cells(path):
    nb = json.loads(path.read_text(encoding="utf-8"))
    return ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]


def jobs_colab():
    return [re.sub(r"\s+", " ", m.group(1)).strip()
            for c in code_cells(COLAB) for m in re.finditer(r"!python scripts/p3_variant_gpu\.py run (.+)", c)]


def jobs_sol():
    out = []
    for c in code_cells(SOL):
        for m in re.finditer(r'run\(PY, "scripts/p3_variant_gpu\.py", "run", (.+?)\)\n', c):
            out.append(" ".join(ast.literal_eval(f"[{m.group(1)}]")))
    return out


def local_settings(src):
    """The `local = {...}` dict literal, with the dtype expression kept as source text."""
    m = re.search(r"local = (\{.*?\n\})", src, re.S)
    tree = ast.parse(m.group(1), mode="eval")
    return ast.dump(tree)


def test_sol_cells_are_plain_python_and_colab_free():
    for src in code_cells(SOL):
        compile(src, "cell", "exec")                  # no IPython magics: every cell is plain Python
        assert "google.colab" not in src and "/content" not in src and "drive.mount" not in src
        assert not re.search(r"pip install (-q )?(--user|-r requirements)", src)


def test_same_jobs_in_the_same_order():
    assert jobs_colab() == jobs_sol() == [
        "--kinds v_scores b8_scores", "--kinds v_probe", "--kinds c8_U c8_F b8_U b8_F v_F", "--kinds qi",
        "--kinds v_U_regen --regen auto"]


def test_same_settings_checks_and_output():
    colab, sol = "\n".join(code_cells(COLAB)), "\n".join(code_cells(SOL))
    assert local_settings(colab) == local_settings(sol)
    assert 'PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"' in colab and \
           'PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"' in sol
    for s in (colab, sol):
        assert "MEM_GB >= 30" in s
        assert "tests/test_p3_variants.py" in s and "tests/test_p3_defense_replay.py" in s
        assert 'assert a == b, "plan differs from the shipped plan: stop"' in s
        assert 'assert not bad, f"files differ from the manifest' in s
        assert "p3_merge_variants.py" in s
        assert "results/gap1/gpu_variants results/gap1/variants_8b configs/local.yaml" in s
    assert '"results/gap1/gpu_variants", "results/gap1/variants_8b", "configs/local.yaml"' in sol  # no-zip fallback
    assert "SLURM_JOB_ID" in sol and "login" in sol    # refuses outside a Slurm job / on a login node
    assert "HF_HOME" in sol and "/scratch/" in sol


def test_sol_locks_pin_the_colab_versions():
    pins = {"torch": "2.14.1", "torchvision": "0.29.1", "transformers": "5.27.0", "accelerate": "1.16.0",
            "sentence-transformers": "6.3.0"}
    for cu in ("cu130", "cu126"):
        lock = (ROOT / f"configs/sol/requirements-sol-{cu}.txt").read_text(encoding="utf-8")
        got = dict(re.findall(r"^([A-Za-z0-9_.-]+)==([^\s]+)", lock, re.M))
        for name, ver in pins.items():
            assert got[name].split("+")[0] == ver, (cu, name, got.get(name))
        assert got["torch"].endswith("+" + cu) and f"download.pytorch.org/whl/{cu}" in lock
        norm = {k.lower().replace("_", "-") for k in got}
        for line in (ROOT / "requirements-core.txt").read_text().splitlines():
            req = line.split("#")[0].strip()
            if req:
                assert req.lower().replace("_", "-") in norm, (cu, req)
    sol = "\n".join(code_cells(SOL))
    assert 'CU = "cu130" if DRIVER_MAJOR >= 580 else "cu126"' in sol and "requirements-sol-{CU}.txt" in sol
