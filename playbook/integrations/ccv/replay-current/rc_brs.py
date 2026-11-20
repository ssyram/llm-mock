"""Current GA interface with explicit, heap-implied R20 layout invariants."""
import hashlib
import json

from rc_lane import R20

NODE_SHAPE = """
Definition replay_node_cells (n : Node ST) :=
  match nd_st n with
  | ST_Live tree =>
      ReplayHeader (nd_ptr n) (a_addr tree) :: replay_tree_cells tree nil nullval
  | ST_Poison tree dead =>
      ReplayHeader (nd_ptr n) (a_addr tree) :: replay_tree_cells tree dead nullval
  end.
Definition replay_node_shape (n : Node ST) :=
  nd_size n = sizeof trb /\\ replay_shape (replay_node_cells n).
Definition lib_pure_legacy (i : LS) : Prop :=
  borrows_of i = nil /\\ Forall (fun n => st_meta (nd_st n)) (nodes_of i).
Definition lib_pure (i : LS) : Prop :=
  lib_pure_legacy i /\\ Forall replay_node_shape (nodes_of i).
"""


def prepare(lane):
    source = R20 / "proof/vst/lifecycle_brs.v"
    text = source.read_text()
    old = "Definition node_rep (A:AllocatorModel) (sh:share)"
    assert text.count(old) == 1
    text = text.replace(old, "Definition node_rep (A:AllocatorModel) (_ga:GA) (sh:share)")
    marker = "(* ★ 库自有全局："
    assert text.count(marker) == 1
    text = text.replace(marker, "Definition legacy_node_rep A sh sz st p := node_rep A mkGA sh sz st p.\n\n" + marker)
    old = "Definition lib_pure (i:LS) : Prop :=\n  borrows_of i = nil /\\ Forall (fun n => st_meta (nd_st n)) (nodes_of i)."
    assert text.count(old) == 1
    text = text.replace(old, NODE_SHAPE.strip())
    text = text.replace("Set Default Timeout 300.",
                        "Set Default Timeout 300.\nRequire Import lemmas_replay_cells lemmas_replay_alloc_layout.", 1)
    target = lane.workspace / "proof/vst/lifecycle_brs.v"
    previous = target.read_text() if target.exists() else None
    if previous != text:
        target.write_text(text)
    receipt = lane.out / "compat/brs-adaptation.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    if receipt.exists():
        receipt.read_text()
    receipt.write_text(json.dumps({"source": str(source), "target": str(target),
                                   "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                                   "target_sha256": hashlib.sha256(text.encode()).hexdigest(),
                                   "change": "Unused GA argument; heap-implied explicit layout invariant; original pre_props/funspecs untouched"},
                                  ensure_ascii=False, indent=2) + "\n")
