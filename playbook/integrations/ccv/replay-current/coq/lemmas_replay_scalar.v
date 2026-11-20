Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import rbtree cs_rbtree rep_rbtree lifecycle_sat.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Lemma replay_scalar_sat : forall sh (rsh : readable_share sh) t ch v b ofs,
  type_is_by_value t = true -> access_mode t = By_value ch ->
  type_is_volatile t = false -> field_compatible t nil (Vptr b ofs) ->
  tc_val' t v -> decode_val ch (encode_val ch v) = v ->
  sat_at (M_bytes sh rsh (b, Ptrofs.unsigned ofs) (size_chunk ch) (encode_val ch v))
    (data_at sh t (valinject t v) (Vptr b ofs)).
Proof.
  intros sh rsh t ch v b ofs Hbv Hacc Hvol Hfc Htc Hdec.
  unfold data_at, field_at, at_offset.
  apply sat_at_andp_prop; [exact Hfc |].
  rewrite by_value_data_at_rec_nonvolatile by assumption.
  rewrite repinject_valinject by assumption.
  change (nested_field_type t []) with t. change (nested_field_offset t []) with 0.
  unfold SeparationLogic.mapsto; rewrite Hacc, Hvol; simpl.
  rewrite if_true by auto.
  destruct (eq_dec v Vundef) as [Hv | Hv].
  - subst v. apply sat_at_orp_r. apply sat_at_andp_prop; [reflexivity |].
    apply sat_at_exp with (x := Vundef).
    rewrite Ptrofs.add_zero.
    apply sat_at_address_mapsto.
    + destruct Hfc as [_ [_ [_ [Hal _]]]].
      exact (align_compatible_rec_by_value_inv _ t ch _ Hacc Hal).
    + exact Hdec.
  - apply sat_at_orp_l. apply sat_at_andp_prop; [apply Htc; exact Hv |].
    rewrite Ptrofs.add_zero.
    apply sat_at_address_mapsto.
    + destruct Hfc as [_ [_ [_ [Hal _]]]].
      exact (align_compatible_rec_by_value_inv _ t ch _ Hacc Hal).
    + exact Hdec.
Qed.

Lemma replay_pointer_decode : forall v,
  tc_val' (tptr tnode) v -> decode_val Mptr (encode_val Mptr v) = v.
Proof.
  intros v Htc. pose proof (decode_encode_val_general v Mptr Mptr) as H.
  destruct v; simpl in H |- *; try exact H;
    specialize (Htc ltac:(discriminate)); contradiction.
Qed.

Lemma replay_pointer_sat : forall sh (rsh : readable_share sh) v b ofs,
  field_compatible (tptr tnode) nil (Vptr b ofs) -> tc_val' (tptr tnode) v ->
  sat_at (M_bytes sh rsh (b, Ptrofs.unsigned ofs) 8 (encode_val Mptr v))
    (data_at sh (tptr tnode) v (Vptr b ofs)).
Proof.
  intros. apply (replay_scalar_sat sh rsh (tptr tnode) Mptr v b ofs);
    try reflexivity; try assumption.
  apply replay_pointer_decode. assumption.
Qed.

Lemma replay_offset_unsigned : forall ofs delta size,
  0 <= delta <= size -> Ptrofs.unsigned ofs + size < Ptrofs.modulus ->
  Ptrofs.unsigned (Ptrofs.add ofs (Ptrofs.repr delta)) = Ptrofs.unsigned ofs + delta.
Proof.
  intros ofs delta size Hd Hsize.
  pose proof (Ptrofs.unsigned_range ofs).
  rewrite Ptrofs.add_unsigned.
  rewrite (Ptrofs.unsigned_repr delta) by (unfold Ptrofs.max_unsigned; lia).
  rewrite Ptrofs.unsigned_repr by (unfold Ptrofs.max_unsigned; lia). reflexivity.
Qed.
