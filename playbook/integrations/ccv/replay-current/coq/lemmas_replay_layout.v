Set Default Timeout 300.
Require Import VST.veric.mapsto_memory_block VST.veric.address_conflict.
Require Import VST.floyd.proofauto.
Require Import Stdlib.Logic.Classical_Prop.
Require Import cs_rbtree rep_rbtree alloc_iface lemmas_replay_cells.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Definition replay_welltyped c : Prop :=
  match c with
  | ReplayHeader p root => field_compatible trb nil p /\ value_fits trb root
  | ReplayNode p k color l r parent =>
      field_compatible tnode nil p /\
      value_fits tnode (Vint (Int.repr k), (Vint (Int.repr color), (l, (r, parent))))
  end.
Definition replay_disjoint c d : Prop :=
  ~ pointer_range_overlap (replay_ptr c) (replay_size c) (replay_ptr d) (replay_size d).
Fixpoint replay_separated cs : Prop :=
  match cs with
  | nil => True
  | c :: tail => Forall (replay_disjoint c) tail /\ replay_separated tail
  end.
Definition replay_layout cs := Forall replay_welltyped cs /\ replay_separated cs.

Lemma replay_owns_welltyped : forall A c, replay_owns A c |-- !! replay_welltyped c.
Proof.
  intros A c. destruct c; unfold replay_owns, replay_data, replay_welltyped.
  all: sep_apply data_at_local_facts; entailer!.
Qed.

Lemma replay_overlap_conflict : forall sh p n q m,
  sepalg.nonunit sh -> pointer_range_overlap p n q m ->
  memory_block sh n p * memory_block sh m q |-- FF.
Proof.
  constructor; intros. apply mapsto_memory_block.memory_block_overlap; auto.
Qed.

Lemma replay_blocks_disjoint : forall p n q m,
  memory_block Ews n p * memory_block Ews m q |-- !! (~ pointer_range_overlap p n q m).
Proof.
  intros p n q m.
  destruct (classic (pointer_range_overlap p n q m)) as [Hover | Hnone].
  - eapply derives_trans; [apply replay_overlap_conflict | apply FF_left].
    + apply sepalg.nonidentity_nonunit, readable_nonidentity,
        writable_readable_share, writable_Ews.
    + exact Hover.
  - apply prop_right. exact Hnone.
Qed.

Lemma replay_owns_disjoint : forall A c d,
  replay_owns A c * replay_owns A d |-- !! replay_disjoint c d.
Proof.
  intros A c d. destruct c; destruct d;
    unfold replay_owns, replay_data, replay_disjoint, replay_ptr, replay_size;
    sep_apply data_at_memory_block; sep_apply data_at_memory_block;
    sep_apply replay_blocks_disjoint; entailer!.
  all: apply H, pointer_range_overlap_comm; assumption.
Qed.

Lemma replay_head_separated : forall A c cs,
  replay_owns A c * replay_heap A cs |-- !! Forall (replay_disjoint c) cs.
Proof.
  intros A c cs. induction cs as [|d cs IH].
  - unfold replay_heap. simpl. entailer!.
  - change (replay_owns A c * (replay_owns A d * replay_heap A cs) |--
      !! Forall (replay_disjoint c) (d :: cs)).
    assert_PROP (replay_disjoint c d) as Hpair
      by (sep_apply (replay_owns_disjoint A c d); entailer!).
    assert_PROP (Forall (replay_disjoint c) cs) as Htail
      by (sep_apply IH; entailer!).
    entailer!.
Qed.

Lemma replay_heap_layout : forall A cs, replay_heap A cs |-- !! replay_layout cs.
Proof.
  intros A cs. induction cs as [|c cs IH].
  - unfold replay_heap, replay_layout. simpl. entailer!.
  - change (replay_owns A c * replay_heap A cs |-- !! replay_layout (c :: cs)).
    assert_PROP (replay_welltyped c) as Htype
      by (sep_apply (replay_owns_welltyped A c); entailer!).
    assert_PROP (replay_layout cs) as Htail by (sep_apply IH; entailer!).
    assert_PROP (Forall (replay_disjoint c) cs) as Hhead
      by (sep_apply (replay_head_separated A c cs); entailer!).
    unfold replay_layout in *. destruct Htail as [Htypes Hsep]. simpl. entailer!.
Qed.

Lemma replay_heap_layout_bridge : forall A cs,
  replay_heap A cs = (!! replay_layout cs && replay_heap A cs).
Proof.
  intros. apply pred_ext.
  - apply andp_right; [apply replay_heap_layout | apply derives_refl].
  - apply andp_left2, derives_refl.
Qed.
