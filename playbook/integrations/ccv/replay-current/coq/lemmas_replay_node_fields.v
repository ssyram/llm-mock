Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import rbtree cs_rbtree rep_rbtree lifecycle_sat.
Require Import lemmas_replay_cells lemmas_replay_model lemmas_replay_fields
  lemmas_replay_scalar lemmas_replay_field_sat.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Lemma replay_node_field_compatible : forall p id,
  In id [_key; _color; _left; _right; _parent] -> field_compatible tnode nil p ->
  field_compatible tnode [StructField id] p.
Proof.
  intros p id Hin Hfc. apply field_compatible_cons. simpl. split; assumption.
Qed.

Ltac replay_bytes_disjoint :=
  repeat apply disjoint_union_l;
  unfold replay_bytes; apply disjoint_bytes_ranges; left; simpl; lia.
Ltac replay_finish_field :=
  try reflexivity; try assumption; try lia;
  try (apply replay_node_field_compatible; [simpl; tauto | assumption]);
  try (apply tc_val_tc_val'; simpl; exact I);
  try (apply replay_pointer_decode; assumption);
  try match goal with
  | |- decode_val ?chunk (encode_val ?chunk ?v) = ?v =>
      let H := fresh "Hdecode" in
      pose proof (decode_encode_val_general v chunk chunk) as H; simpl in H; exact H
  end.

Lemma replay_node_fields_sat : forall b ofs k color l r parent,
  field_compatible tnode nil (Vptr b ofs) ->
  tc_val' (tptr tnode) l -> tc_val' (tptr tnode) r -> tc_val' (tptr tnode) parent ->
  sat_at (replay_node_model b ofs k color l r parent)
    ((((field_at Tsh tnode [StructField _key] (Vint (Int.repr k)) (Vptr b ofs) *
        field_at Tsh tnode [StructField _color] (Vint (Int.repr color)) (Vptr b ofs)) *
       field_at Tsh tnode [StructField _left] l (Vptr b ofs)) *
      field_at Tsh tnode [StructField _right] r (Vptr b ofs)) *
     field_at Tsh tnode [StructField _parent] parent (Vptr b ofs)).
Proof.
  intros b ofs k color l r parent Hfc Hl Hr Hp.
  pose proof (replay_node_bound b ofs Hfc) as Hbound.
  unfold replay_node_model.
  eapply sat_at_sepcon.
  - replay_bytes_disjoint.
  - reflexivity.
  - eapply sat_at_sepcon.
    + replay_bytes_disjoint.
    + reflexivity.
    + eapply sat_at_sepcon.
      * replay_bytes_disjoint.
      * reflexivity.
      * eapply sat_at_sepcon.
        -- replay_bytes_disjoint.
        -- reflexivity.
        -- eapply (replay_field_sat b ofs [StructField _key] Mint32 (Vint (Int.repr k)) 0);
             replay_finish_field.
        -- eapply (replay_field_sat b ofs [StructField _color] Mint32 (Vint (Int.repr color)) 4);
             replay_finish_field.
      * eapply (replay_field_sat b ofs [StructField _left] Mptr l 8); replay_finish_field.
    + eapply (replay_field_sat b ofs [StructField _right] Mptr r 16); replay_finish_field.
  - eapply (replay_field_sat b ofs [StructField _parent] Mptr parent 24); replay_finish_field.
Qed.

Lemma replay_node_sat : forall b ofs k color l r parent,
  field_compatible tnode nil (Vptr b ofs) ->
  value_fits tnode (Vint (Int.repr k), (Vint (Int.repr color), (l, (r, parent)))) ->
  sat_at (replay_node_model b ofs k color l r parent)
    (data_at Tsh tnode (Vint (Int.repr k), (Vint (Int.repr color), (l, (r, parent)))) (Vptr b ofs)).
Proof.
  intros b ofs k color l r parent Hfc Hfits.
  destruct (replay_node_values k color l r parent Hfits) as (Hl & Hr & Hp).
  eapply sat_at_mono; [| apply replay_node_fields_sat; assumption].
  rewrite singleton_node_data_at_view.
  repeat rewrite <- sepcon_assoc. apply derives_refl.
Qed.
