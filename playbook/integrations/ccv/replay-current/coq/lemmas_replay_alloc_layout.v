Set Default Timeout 300.
Require Import VST.veric.address_conflict.
Require Import VST.floyd.proofauto.
Require Import cs_rbtree rep_rbtree alloc_iface.
Require Import lemmas_replay_cells lemmas_replay_layout lemmas_replay_model.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Definition replay_malloc c := malloc_compatible (replay_size c) (replay_ptr c).
Definition replay_shape cs := replay_layout cs /\ Forall replay_malloc cs.
Definition replay_allocations cs := map (fun c => (replay_ptr c, replay_size c)) cs.

Lemma replay_owns_malloc : forall A (HA : AllocAPD A) c,
  replay_owns A c |-- !! replay_malloc c.
Proof.
  intros A HA c. unfold replay_owns, replay_token, replay_malloc.
  sep_apply (token_local_facts A HA Ews (replay_size c) (replay_ptr c)). entailer!.
Qed.

Lemma replay_heap_malloc : forall A (HA : AllocAPD A) cs,
  replay_heap A cs |-- !! Forall replay_malloc cs.
Proof.
  intros A HA cs. induction cs as [|c cs IH].
  - unfold replay_heap. simpl. entailer!.
  - change (replay_owns A c * replay_heap A cs |-- !! Forall replay_malloc (c :: cs)).
    assert_PROP (replay_malloc c) as Hhead by (sep_apply (replay_owns_malloc A HA c); entailer!).
    assert_PROP (Forall replay_malloc cs) as Htail by (sep_apply IH; entailer!). entailer!.
Qed.

Lemma replay_heap_shape_bridge : forall A (HA : AllocAPD A) cs,
  replay_heap A cs = (!! replay_shape cs && replay_heap A cs).
Proof.
  intros A HA cs. apply pred_ext.
  - apply andp_right; [| apply derives_refl].
    assert_PROP (replay_layout cs) as Hlayout by (sep_apply (replay_heap_layout A cs); entailer!).
    assert_PROP (Forall replay_malloc cs) as Hmalloc by (sep_apply (replay_heap_malloc A HA cs); entailer!).
    unfold replay_shape. entailer!.
  - apply andp_left2, derives_refl.
Qed.

Lemma replay_size_positive : forall c, 0 < replay_size c.
Proof.
  intros c. destruct c; unfold replay_size;
    [rewrite replay_header_size | rewrite replay_node_size]; lia.
Qed.

Lemma replay_shape_distinct : forall cs,
  replay_shape cs -> NoDup (map replay_ptr cs).
Proof.
  intros cs. induction cs as [|c cs IH]; intros [[Htyped Hsep] Hmalloc].
  - constructor.
  - inversion Htyped as [|? ? Hc Htyped']; subst. destruct Hsep as [Hhead Hsep].
    inversion Hmalloc as [|? ? Hmc Hmalloc']; subst.
    constructor.
    + intro Hin. apply in_map_iff in Hin. destruct Hin as [d [Heq Hd]].
      rewrite Forall_forall in Hhead. specialize (Hhead d Hd).
      unfold replay_disjoint in Hhead. rewrite Heq in Hhead. apply Hhead.
      apply pointer_range_overlap_refl.
      * unfold replay_malloc, malloc_compatible in Hmc.
        destruct c; destruct p; simpl in *; contradiction || exact I.
      * pose proof (replay_size_positive c). lia.
      * pose proof (replay_size_positive d). lia.
    + apply IH. split; [split |]; assumption.
Qed.

Lemma replay_allocations_distinct : forall cs,
  replay_shape cs -> NoDup (map fst (replay_allocations cs)).
Proof.
  intros cs H. unfold replay_allocations. rewrite map_map.
  apply replay_shape_distinct. exact H.
Qed.
