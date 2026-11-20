Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import rbtree cs_rbtree rep_rbtree lifecycle_sat.
Require Import lemmas_replay_cells lemmas_replay_layout lemmas_replay_model
  lemmas_replay_fields lemmas_replay_scalar lemmas_replay_field_sat lemmas_replay_node_fields.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Lemma replay_header_sat : forall b ofs root,
  field_compatible trb nil (Vptr b ofs) -> value_fits trb root ->
  sat_at (replay_bytes b ofs 0 Mptr root) (data_at Tsh trb root (Vptr b ofs)).
Proof.
  intros b ofs root Hfc Hfits.
  assert (Hfield : field_compatible trb [StructField _root] (Vptr b ofs)).
  { apply field_compatible_cons.
    change (In _root [_root] /\ field_compatible trb nil (Vptr b ofs)).
    split; [left; reflexivity | exact Hfc]. }
  rewrite root_header_field_view by exact Hfield.
  rewrite field_at_data_at, field_address_offset by exact Hfield.
  simpl. rewrite Ptrofs.add_zero.
  unfold replay_bytes. rewrite Z.add_0_r.
  apply replay_pointer_sat.
  - pose proof (field_compatible_nested_field trb [StructField _root] (Vptr b ofs) Hfield) as H.
    simpl in H. rewrite Ptrofs.add_zero in H. exact H.
  - apply replay_header_value. exact Hfits.
Qed.

Lemma replay_cell_sat : forall c,
  replay_welltyped c -> sat_at (replay_model c) (replay_data Tsh c).
Proof.
  intros c H. destruct c; destruct H as [Hfc Hfits].
  - assert (Hp : isptr p) by (destruct Hfc as [Hp _]; exact Hp).
    destruct p; try contradiction. simpl. apply replay_header_sat; assumption.
  - assert (Hp : isptr p) by (destruct Hfc as [Hp _]; exact Hp).
    destruct p; try contradiction. simpl. apply replay_node_sat; assumption.
Qed.

Lemma replay_contents_sat : forall cs,
  replay_layout cs -> sat_at (replay_models cs) (replay_contents Tsh cs).
Proof.
  intros cs. induction cs as [|c cs IH]; intros [Htyped Hseparate].
  - apply sat_at_emp.
  - inversion Htyped as [|? ? Hc Htail]; subst.
    destruct Hseparate as [Hhead Hseparate].
    change (sat_at (md_union (replay_model c) (replay_models cs))
      (replay_data Tsh c * replay_contents Tsh cs)).
    apply sat_at_sepcon.
    + apply replay_model_tail_disjoint. exact Hhead.
    + apply replay_models_ghost_nil.
    + apply replay_cell_sat. exact Hc.
    + apply IH. split; assumption.
Qed.
