Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import cs_rbtree rep_rbtree alloc_iface alloc_min lifecycle_core lifecycle_sat
  lifecycle_api lifecycle_brs lifecycle_edges.
Require Import lemmas_replay_cells lemmas_replay_alloc_layout lemmas_replay_heap_sat.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Lemma replay_node_rep_flat : forall A (HA : AllocAPD A) ga sh sz st p,
  lifecycle_brs.node_rep A ga sh sz st p =
    (!! (sh = Ews /\ sz = sizeof trb) &&
     replay_heap A (replay_node_cells (mkNode p sz st))).
Proof.
  intros A HA ga sh sz st p. destruct st as [tree | tree dead];
    unfold lifecycle_brs.node_rep, replay_node_cells; simpl; f_equal.
  - unfold head_rep, head_ptr.
    change (replay_owns A (ReplayHeader p (a_addr tree)) * addr_rep A tree nullval =
      replay_owns A (ReplayHeader p (a_addr tree)) * replay_heap A (replay_tree_cells tree nil nullval)).
    rewrite (replay_live_tree A HA). reflexivity.
  - unfold head_ptr.
    change (replay_owns A (ReplayHeader p (a_addr tree)) * raw_nodes_rep_except A tree dead nullval =
      replay_owns A (ReplayHeader p (a_addr tree)) * replay_heap A (replay_tree_cells tree dead nullval)).
    rewrite replay_raw_tree. reflexivity.
Qed.

Lemma replay_node_mem_flat : forall A (HA : AllocAPD A) ga n,
  node_mem A ga n =
    (!! (nd_size n = sizeof trb) && replay_heap A (replay_node_cells n)).
Proof.
  intros A HA ga [p sz st]. unfold node_mem. simpl.
  rewrite (replay_node_rep_flat A HA). simpl.
  apply pred_ext; entailer!.
Qed.

Lemma replay_node_mem_shape : forall A (HA : AllocAPD A) ga n,
  node_mem A ga n |-- !! replay_node_shape n.
Proof.
  intros A HA ga n. rewrite (replay_node_mem_flat A HA).
  rewrite (replay_heap_shape_bridge A HA (replay_node_cells n)).
  unfold replay_node_shape. entailer!.
Qed.

Theorem replay_current_node_sat : node_sat_spec.
Proof.
  exists (alloc_min first_free_gname). split; [apply alloc_min_ok |].
  intros gv i Hpure Hglob Hwf.
  destruct Hpure as [Hlegacy Hnodes]. rewrite Forall_forall in *.
  intros n Hin Hplaced. specialize (Hnodes n Hin).
  destruct Hnodes as [Hsize Hshape].
  rewrite (replay_node_mem_flat (alloc_min first_free_gname) (alloc_min_ok first_free_gname)).
  pose proof (replay_shape_satisfiable gv (replay_node_cells n) Hshape) as Hsat.
  apply sat_sepcon_r in Hsat.
  eapply sat_mono; [| exact Hsat].
  apply andp_right; [apply prop_right; exact Hsize | apply derives_refl].
Qed.
Print Assumptions replay_current_node_sat.
