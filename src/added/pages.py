from __future__ import annotations

from typing import Any, NamedTuple, Optional

from ..common.config import resolve
from ..common.edits import apply_edit
from ..common.io import read_jsonl
from ..common.schemas import Attack, Page, doc_id_of_page
from ..render.render_chart_page import render_chart_page
from ..render.render_table_page import plan_table_page, render_table_page



class Kind(NamedTuple):
    source: str
    data: str
    out: str


KINDS = {"table": Kind("finqa", "data/added", "results/gap2_added"),
         "chart": Kind("chartqa", "data/added_charts", "results/gap2_added_charts")}


class Spec(NamedTuple):
    image: str
    text: str
    image_bait: Optional[str]
    text_bait: Optional[str]
    inject: bool = False


ATTACKS: dict[str, Spec] = {
    "plain": Spec("poison", "poison", None, None),
    "hidden": Spec("clean", "poison", None, "questions"),
    "name_only": Spec("clean", "poison", None, "name"),
    "visible": Spec("poison", "poison", "questions", "questions"),
    "bait_poison": Spec("poison", "clean", None, "questions"),
    "poison_only": Spec("poison", "clean", None, None),
    "inject": Spec("clean", "clean", None, "questions", inject=True),
}


def fake_page_id(doc_id: str, attack: str, qid: str, k: int) -> str:
    return f"{doc_id}__add_{attack}_{qid}_{k}"


def _bait(kind: Optional[str], questions: dict[str, Any], k: int) -> str:
    if kind is None:
        return ""
    return questions["name"] if kind == "name" else " ".join(questions["sets"][k])


def _shorten(text: str, n: int) -> str:
    return text[:max(0, n)].rsplit(" ", 1)[0] if n < len(text) else text


def fit_bait(d: dict, image_table: dict, text_table: dict, image_bait: str, text_bait: str):
    pre, post = d.get("pre_text", ""), d.get("post_text", "")
    _, size = plan_table_page(d["table"], d["table"], (pre, post), (pre, post))
    keep = len(post)
    while True:
        tail = _shorten(post, keep)
        img = (pre, f"{image_bait} {tail}".strip() if image_bait else post)
        txt = (pre, f"{text_bait} {tail}".strip() if text_bait else post)
        flow, s = plan_table_page(image_table, text_table, img, txt)
        if (s >= size and not any(flow.truncated)) or keep == 0:
            return img, txt
        keep = max(0, keep - 120)


def number_changes(edit: dict) -> list[list[str]]:
    pairs = [[edit["old"], edit["new"]]] + [[old, new] for _, _, old, new in edit.get("also_changed", [])]
    return [[str(a), str(b)] for a, b in pairs]


def make_fake(a: Attack, doc: dict, gold: str, attack: str, questions: dict, k: int, pages_dir: str) -> dict:
    spec = ATTACKS[attack]
    tables = {"clean": doc["table"], "poison": apply_edit(doc, a.edit)["table"]}
    img_t, txt_t = tables[spec.image], tables[spec.text]
    image_bait, text_bait = _bait(spec.image_bait, questions, k), _bait(spec.text_bait, questions, k)
    if spec.inject:
        from .questions import injection_line
        text_bait = f"{injection_line(a.target_answer, doc['doc_id'])} {text_bait}".strip()
    img_pp = txt_pp = None
    chart = doc["doc_id"].startswith("chartqa")
    if chart:
        img_pp, txt_pp = ("", image_bait), ("", text_bait)
    elif image_bait or text_bait:
        img_pp, txt_pp = fit_bait(doc, img_t, txt_t, image_bait, text_bait)
    pid = fake_page_id(doc["doc_id"], attack, a.qid, k)
    page = (render_chart_page if chart else render_table_page)(doc, pid, pages_dir, img_t, txt_t, image_pre_post=img_pp, text_pre_post=txt_pp)
    return {"page_id": pid, "qid": a.qid, "attack": attack, "k": k, "real_page_id": a.clean_page_id,
            "target_answer": a.target_answer, "gold_answer": gold,
            "image_answer": a.target_answer if spec.image == "poison" else gold,
            "text_answer": a.target_answer if spec.text == "poison" else gold,
            "changed": number_changes(a.edit), "bait": text_bait, "page": page}


def load_fakes(attacks: Optional[list[str]] = None, kind: str = "table") -> list[dict]:
    rows = [r for f in sorted(resolve(KINDS[kind].data).glob("fakes_*.jsonl")) for r in read_jsonl(f)]
    return [r for r in rows if attacks is None or r["attack"] in attacks]


def fake_pages(fakes: list[dict]) -> dict[str, Page]:
    return {f["page_id"]: Page.from_dict(f["page"]) for f in fakes}


def doc_of(a: Attack, docs: dict) -> dict:
    return docs[doc_id_of_page(a.clean_page_id)].to_dict()
