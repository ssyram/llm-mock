Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import alloc_iface alloc_min lifecycle_core lifecycle_roof lifecycle_sat lifecycle_api lifecycle_brs lifecycle_edges.
Require Import lemmas_replay_node_bridge lemmas_replay_edges_bridge lemmas_replay_events.
Require lemmas_replay_base_lifecycle.
Local Open Scope logic.
Module ReplayLifecycle := lemmas_replay_base_lifecycle.
Module ReplayWitness := lemmas_replay_base_lemmas_lifecycle_witness.

Theorem transient_sat : lifecycle_edges.transient_sat_spec.
Proof. exact ReplayLifecycle.transient_sat. Qed.

Theorem cell_ident : lifecycle_edges.cell_ident_spec.
Proof. intros A HA ga. exact (ReplayLifecycle.cell_ident A HA). Qed.

Theorem gs_sat : lifecycle_edges.gs_sat_spec.
Proof.
  intros gv i [Hlegacy Hshapes] Hlayout.
  exact (ReplayLifecycle.gs_sat gv i Hlegacy Hlayout).
Qed.

Theorem node_sat : lifecycle_edges.node_sat_spec.
Proof. exact replay_current_node_sat. Qed.

Theorem exit_ok : lifecycle_edges.exit_ok_spec.
Proof. exact ReplayLifecycle.exit_ok. Qed.

Lemma replay_initial_Iassert_base : forall A gv,
  lifecycle_edges.Iassert A gv lifecycle_brs.init_state =
  ReplayBaseEdges.Iassert A gv lifecycle_brs.init_state.
Proof.
  intros A gv. unfold lifecycle_edges.Iassert, ReplayBaseEdges.Iassert,
    lifecycle_brs.lib_pure, lifecycle_brs.lib_pure_legacy, lifecycle_brs.init_state.
  simpl. rewrite !prop_true_andp by (repeat split; constructor). reflexivity.
Qed.

Theorem init_grounded : lifecycle_edges.init_grounded_spec.
Proof.
  intros A gv Hlayout. unfold lifecycle_edges.init_target.
  rewrite replay_initial_Iassert_base.
  exact (ReplayLifecycle.init_grounded A gv Hlayout).
Qed.

Theorem automaton_wf : lifecycle_edges.automaton_wf_spec.
Proof.
  intros A HA x i Hstep. rewrite (replay_obligation_base A HA).
  apply (ReplayLifecycle.automaton_wf A HA x i). exact Hstep.
Qed.

Theorem lifecycle_safe : lifecycle_edges.lifecycle_safe_spec.
Proof.
  intros A HA. exact (run_safe lifecycle_edges.step_r (lifecycle_edges.oblig_r A) (automaton_wf A HA)).
Qed.

(* <<<CCV-CERT:witness BEGIN>>> *)
Definition witness_events : list lifecycle_edges.Ev :=
  map replay_event ReplayLifecycle.witness_events.
Theorem lifecycle_witness : lifecycle_edges.witness_spec.
Proof.
  exists (alloc_min first_free_gname). split; [apply alloc_min_ok |].
  intros gv Hlayout.
  pose proof ReplayWitness.concrete_six_event_witness_premises as Hprem.
  destruct Hprem as
    (Hbn & Hb2 & Hmct & Hmcn & Hmct2 & Hfct & Hfck & Hfcc & Hfcl & Hfcr & Hfcp &
     Hfct2 & Htc & Hdec & Hnulltc & Hnulldec).
  exists witness_events. split.
  - exact ReplayWitness.lifecycle_init_wf_ctor.
  - split.
    + unfold witness_events. apply replay_realized_events. exact ReplayLifecycle.witness_events_realized.
    + split.
      * intros a. unfold witness_events. rewrite map_map.
        change (In a (map ReplayBaseEvents.ev_api ReplayLifecycle.witness_events)).
        destruct a; simpl; tauto.
      * unfold witness_events. rewrite (replay_run_sat_events _ (alloc_min_ok first_free_gname)).
        eapply ReplayWitness.tree_new_insert_search_poison_second_tree_free_six_event_run_sat; eauto.
Qed.
(* <<<CCV-CERT:witness END>>> *)
Print Assumptions lifecycle_safe.
Print Assumptions node_sat.
