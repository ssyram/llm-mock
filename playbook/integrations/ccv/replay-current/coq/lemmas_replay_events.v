Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import alloc_iface lifecycle_core lifecycle_api lifecycle_brs lifecycle_edges.
Require Import lemmas_replay_base_lifecycle_edges lemmas_replay_edges_bridge.
Local Open Scope logic.
Module ReplayBaseEvents := lemmas_replay_base_lifecycle_edges.

Definition replay_event (e : ReplayBaseEvents.Ev) : lifecycle_edges.Ev :=
  lifecycle_edges.mkEv (ReplayBaseEvents.ev_api e) (ReplayBaseEvents.ev_tgt e)
    (ReplayBaseEvents.ev_w e) (ReplayBaseEvents.ev_o e)
    (ReplayBaseEvents.ev_br e) (ReplayBaseEvents.ev_out e).

Lemma replay_realized_events : forall i r,
  ReplayBaseEvents.realized_run i r <->
  lifecycle_edges.realized_run i (map replay_event r).
Proof.
  intros i r. revert i. induction r as [|e r IH]; intros i; [reflexivity |].
  destruct e as [a t w o br out]. simpl. rewrite IH. reflexivity.
Qed.

Lemma replay_event_pre : forall A (HA : AllocAPD A) gv i e,
  lifecycle_edges.ev_pre_sat A gv i (replay_event e) = ReplayBaseEvents.ev_pre_sat A gv i e.
Proof.
  intros. unfold lifecycle_edges.ev_pre_sat, ReplayBaseEvents.ev_pre_sat.
  rewrite (replay_presep_base A HA). reflexivity.
Qed.
Lemma replay_event_post : forall A (HA : AllocAPD A) gv i e,
  lifecycle_edges.ev_post_sat A gv i (replay_event e) = ReplayBaseEvents.ev_post_sat A gv i e.
Proof.
  intros. unfold lifecycle_edges.ev_post_sat, ReplayBaseEvents.ev_post_sat.
  rewrite (replay_postsep_base A HA). reflexivity.
Qed.

Lemma replay_run_sat_events : forall A (HA : AllocAPD A) gv i r,
  lifecycle_edges.run_sat A gv i (map replay_event r) = ReplayBaseEvents.run_sat A gv i r.
Proof.
  intros A HA gv i r. revert i. induction r as [|e r IH]; intros i; [reflexivity |].
  change ((lifecycle_edges.ev_pre_sat A gv i (replay_event e) /\
    lifecycle_edges.ev_post_sat A gv i (replay_event e) /\
    lifecycle_edges.run_sat A gv (lifecycle_edges.ev_out (replay_event e)) (map replay_event r)) =
    (ReplayBaseEvents.ev_pre_sat A gv i e /\ ReplayBaseEvents.ev_post_sat A gv i e /\
     ReplayBaseEvents.run_sat A gv (ReplayBaseEvents.ev_out e) r)).
  rewrite (replay_event_pre A HA), (replay_event_post A HA), IH. reflexivity.
Qed.

Theorem replay_witness_transfer :
  ReplayBaseEvents.witness_spec -> lifecycle_edges.witness_spec.
Proof.
  intros [A [HA Hwitness]]. exists A. split; [exact HA |].
  intros gv Hlayout. destruct (Hwitness gv Hlayout) as [r [Hctor [Hreal [Hcover Hsat]]]].
  exists (map replay_event r). split; [exact Hctor |]. split.
  - apply replay_realized_events. exact Hreal.
  - split.
    + intros a. rewrite map_map. change (In a (map ReplayBaseEvents.ev_api r)). exact (Hcover a).
    + rewrite (replay_run_sat_events A HA). exact Hsat.
Qed.
Print Assumptions replay_witness_transfer.
