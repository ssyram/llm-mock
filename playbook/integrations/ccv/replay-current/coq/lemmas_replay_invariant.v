Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import cs_rbtree rep_rbtree alloc_iface lifecycle_core lifecycle_api lifecycle_brs lifecycle_edges.
Require Import lemmas_replay_node_bridge.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Definition replay_base_Iassert A gv i : mpred :=
  !! lib_pure_legacy i &&
  (lib_rep gv (gs_of i) *
   fold_right sepcon emp (map (cell_mem A (gaddr_of gv)) (cells_of i))).
Definition replay_node_fold A ga ns := fold_right sepcon emp (map (node_mem A ga) ns).

Lemma replay_node_fold_shapes : forall A (HA : AllocAPD A) ga ns,
  replay_node_fold A ga ns |-- !! Forall replay_node_shape ns.
Proof.
  intros A HA ga ns. induction ns as [|n ns IH].
  - unfold replay_node_fold. simpl. entailer!.
  - change (node_mem A ga n * replay_node_fold A ga ns |-- !! Forall replay_node_shape (n :: ns)).
    assert_PROP (replay_node_shape n) as Hn
      by (sep_apply (replay_node_mem_shape A HA ga n); entailer!).
    assert_PROP (Forall replay_node_shape ns) as Hns by (sep_apply IH; entailer!).
    entailer!.
Qed.

Lemma replay_base_shapes : forall A (HA : AllocAPD A) gv i,
  replay_base_Iassert A gv i |-- !! Forall replay_node_shape (nodes_of i).
Proof.
  intros A HA gv i. unfold replay_base_Iassert. Intros.
  match goal with H : lib_pure_legacy i |- _ => destruct H as [Hborrow Hstates] end.
  unfold lib_rep. simpl. rewrite emp_sepcon.
  unfold cells_of. rewrite Hborrow. simpl. rewrite map_map.
  change (replay_node_fold A (gaddr_of gv) (nodes_of i) |--
    !! Forall replay_node_shape (nodes_of i)).
  apply replay_node_fold_shapes. exact HA.
Qed.

Theorem replay_current_Iassert_equiv : forall A (HA : AllocAPD A) gv i,
  Iassert A gv i = replay_base_Iassert A gv i.
Proof.
  intros A HA gv i. apply pred_ext.
  - unfold Iassert, replay_base_Iassert, lib_pure.
    apply andp_derives; [apply prop_derives; tauto | apply derives_refl].
  - assert_PROP (Forall replay_node_shape (nodes_of i)) as Hshapes
      by (sep_apply (replay_base_shapes A HA gv i); entailer!).
    unfold Iassert, replay_base_Iassert, lib_pure. entailer!.
Qed.
Print Assumptions replay_current_Iassert_equiv.
