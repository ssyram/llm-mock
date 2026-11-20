Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import rbtree cs_rbtree rep_rbtree lifecycle_sat.
Require Import lemmas_replay_cells lemmas_replay_layout lemmas_replay_model lemmas_replay_scalar.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Lemma replay_node_values : forall k color l r parent,
  value_fits tnode (Vint (Int.repr k), (Vint (Int.repr color), (l, (r, parent)))) ->
  tc_val' (tptr tnode) l /\ tc_val' (tptr tnode) r /\ tc_val' (tptr tnode) parent.
Proof.
  intros k color l r parent H. unfold tnode in H.
  rewrite value_fits_eq in H. simpl in H. tauto.
Qed.

Lemma replay_header_value : forall root,
  value_fits trb root -> tc_val' (tptr tnode) root.
Proof.
  intros root H. unfold trb in H. rewrite value_fits_eq in H. simpl in H. exact H.
Qed.

Lemma replay_node_bound : forall b ofs,
  field_compatible tnode nil (Vptr b ofs) -> Ptrofs.unsigned ofs + 32 < Ptrofs.modulus.
Proof.
  intros b ofs [_ [_ [Hsize _]]].
  unfold size_compatible in Hsize. rewrite replay_node_size in Hsize. exact Hsize.
Qed.

Lemma replay_field_sat : forall b ofs gfs chunk value delta,
  field_compatible tnode gfs (Vptr b ofs) ->
  nested_field_offset tnode gfs = delta ->
  type_is_by_value (nested_field_type tnode gfs) = true ->
  access_mode (nested_field_type tnode gfs) = By_value chunk ->
  type_is_volatile (nested_field_type tnode gfs) = false ->
  tc_val' (nested_field_type tnode gfs) value ->
  decode_val chunk (encode_val chunk value) = value ->
  0 <= delta <= 32 -> Ptrofs.unsigned ofs + 32 < Ptrofs.modulus ->
  sat_at (replay_bytes b ofs delta chunk value)
    (field_at Tsh tnode gfs (valinject (nested_field_type tnode gfs) value) (Vptr b ofs)).
Proof.
  intros b ofs gfs chunk value delta Hfc Hoff Hbv Hacc Hvol Htc Hdec Hdelta Hbound.
  pose proof (field_compatible_nested_field tnode gfs (Vptr b ofs) Hfc) as Hnested.
  rewrite field_at_data_at, field_address_offset by exact Hfc.
  rewrite Hoff in *. simpl in *.
  unfold replay_bytes.
  rewrite <- (replay_offset_unsigned ofs delta 32 Hdelta Hbound).
  apply replay_scalar_sat; assumption.
Qed.
