Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import alloc_iface lifecycle_core lifecycle_api lifecycle_brs lifecycle_edges.
Require Import lemmas_replay_invariant lemmas_replay_base_lifecycle_edges.
Local Open Scope logic.
Module ReplayBaseEdges := lemmas_replay_base_lifecycle_edges.

Lemma replay_Iassert_base : forall A (HA : AllocAPD A) gv i,
  lifecycle_edges.Iassert A gv i = ReplayBaseEdges.Iassert A gv i.
Proof.
  intros A HA gv i. rewrite (replay_current_Iassert_equiv A HA).
  unfold replay_base_Iassert, ReplayBaseEdges.Iassert,
    lifecycle_edges.lib_rep, ReplayBaseEdges.lib_rep,
    lifecycle_edges.cell_mem, ReplayBaseEdges.cell_mem,
    lifecycle_edges.node_mem, ReplayBaseEdges.node_mem,
    lifecycle_edges.borrow_mem, ReplayBaseEdges.borrow_mem,
    lifecycle_brs.legacy_node_rep, lifecycle_edges.gaddr_of.
  reflexivity.
Qed.

Lemma replay_presep_base : forall A (HA : AllocAPD A) gv a w i,
  lifecycle_edges.edge_pre_sep A gv a w i = ReplayBaseEdges.edge_pre_sep A gv a w i.
Proof.
  intros. unfold lifecycle_edges.edge_pre_sep, ReplayBaseEdges.edge_pre_sep.
  rewrite (replay_Iassert_base A HA). reflexivity.
Qed.
Lemma replay_postsep_base : forall A (HA : AllocAPD A) gv a w t i br,
  lifecycle_edges.edge_post_sep A gv a w t i br = ReplayBaseEdges.edge_post_sep A gv a w t i br.
Proof.
  intros. unfold lifecycle_edges.edge_post_sep, ReplayBaseEdges.edge_post_sep.
  rewrite (replay_Iassert_base A HA). reflexivity.
Qed.

Lemma replay_presep_function_base : forall A (HA : AllocAPD A),
  lifecycle_edges.edge_pre_sep A = ReplayBaseEdges.edge_pre_sep A.
Proof.
  intros A HA. extensionality gv. extensionality a. extensionality w. extensionality i.
  apply replay_presep_base. exact HA.
Qed.
Lemma replay_postsep_function_base : forall A (HA : AllocAPD A),
  lifecycle_edges.edge_post_sep A = ReplayBaseEdges.edge_post_sep A.
Proof.
  intros A HA. extensionality gv. extensionality a. extensionality w.
  extensionality t. extensionality i. extensionality br.
  apply replay_postsep_base. exact HA.
Qed.

Lemma replay_edge_base : forall A (HA : AllocAPD A) a t i,
  lifecycle_edges.edge_of A a t i = ReplayBaseEdges.edge_of A a t i.
Proof.
  intros A HA a t i. destruct a;
    unfold lifecycle_edges.edge_of, ReplayBaseEdges.edge_of,
      lifecycle_edges.edge_tree_new, ReplayBaseEdges.edge_tree_new,
      lifecycle_edges.edge_rb_insert, ReplayBaseEdges.edge_rb_insert,
      lifecycle_edges.edge_rb_search, ReplayBaseEdges.edge_rb_search,
      lifecycle_edges.edge_rb_free, ReplayBaseEdges.edge_rb_free,
      lifecycle_edges.edge_tree_free, ReplayBaseEdges.edge_tree_free;
    rewrite (replay_presep_function_base A HA), (replay_postsep_function_base A HA);
    reflexivity.
Qed.

Lemma replay_obligation_base : forall A (HA : AllocAPD A) i x,
  lifecycle_edges.oblig_r A i x = ReplayBaseEdges.oblig_r A i x.
Proof.
  intros. unfold lifecycle_edges.oblig_r, ReplayBaseEdges.oblig_r,
    lifecycle_edges.obligation, ReplayBaseEdges.obligation.
  rewrite (replay_edge_base A HA). reflexivity.
Qed.

Lemma replay_step_base : lifecycle_edges.step_r = ReplayBaseEdges.step_r.
Proof. reflexivity. Qed.
Print Assumptions replay_edge_base.
