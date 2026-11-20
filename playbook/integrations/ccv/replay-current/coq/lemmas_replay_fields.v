Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import compcert.lib.Maps Stdlib.Program.Equality.
Require Import rbtree cs_rbtree rep_rbtree lifecycle_sat.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Lemma struct_pred_one : forall (it : member) (A : member -> Type)
    (P : forall i, A i -> val -> mpred) (v : A it) p,
  VST.floyd.aggregate_pred.struct_pred [it] P v p = P it v p.
Proof. reflexivity. Qed.

Lemma struct_pred_one_inner : forall (it : member) (A : member -> Type)
    (P : forall i, A i -> val -> mpred) (v : A it) p,
  VST.floyd.aggregate_pred.aggregate_pred.struct_pred [it] P v p = P it v p.
Proof. reflexivity. Qed.

Lemma singleton_node_field_view : forall sh (v : reptype tnode) p
    (E : reptype tnode = nested_reptype_structlist tnode nil (co_members (get_co _Node))),
  field_at sh tnode nil v p =
  nested_sfieldlist_at sh tnode nil (co_members (get_co _Node))
    (eq_rect (reptype tnode) (fun T => T) v _ E) p.
Proof.
  intros sh v p E.
  apply (field_at_Tstruct sh tnode nil _Node noattr v
    (eq_rect (reptype tnode) (fun T => T) v _ E) p).
  - reflexivity.
  - exists E. rewrite <- !eq_rect_eq. reflexivity.
Qed.

Lemma singleton_node_view_sep : forall sh p key color left right parent
    (E : reptype tnode = nested_reptype_structlist tnode nil
      (Member_plain _key tint :: Member_plain _color tint ::
       Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) ::
       Member_plain _parent (tptr tnode) :: nil)),
  nested_sfieldlist_at sh tnode nil
    (Member_plain _key tint :: Member_plain _color tint ::
     Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) ::
     Member_plain _parent (tptr tnode) :: nil)
    (eq_rect (reptype tnode) (fun T => T) (key, (color, (left, (right, parent)))) _ E) p =
  field_at sh tnode [StructField _key] key p *
    (field_at sh tnode [StructField _color] color p *
     (field_at sh tnode [StructField _left] left p *
      (field_at sh tnode [StructField _right] right p *
       field_at sh tnode [StructField _parent] parent p))).
Proof.
  intros sh p key color left right parent E.
  rewrite <- !eq_rect_eq. unfold nested_sfieldlist_at.
  rewrite !VST.floyd.field_at.struct_pred_cons2.
  rewrite struct_pred_one.
  cbn [name_member].
  assert (Hoffs :
    field_offset cenv_cs _key
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = 0 /\
    field_offset cenv_cs _color
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = 4 /\
    field_offset cenv_cs _left
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = 8 /\
    field_offset cenv_cs _right
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = 16 /\
    field_offset cenv_cs _parent
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = 24 /\
    field_offset_next cenv_cs _key
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) 32 = 4 /\
    field_offset_next cenv_cs _color
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) 32 = 8 /\
    field_offset_next cenv_cs _left
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) 32 = 16 /\
    field_offset_next cenv_cs _right
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) 32 = 24 /\
    field_offset_next cenv_cs _parent
      (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) 32 = 32).
  { vm_compute; repeat split; reflexivity. }
  destruct Hoffs as [Hk [Hc [Hl [Hr [Hp [Hnk [Hnc [Hnl [Hnr Hnp]]]]]]]]].
  change (sizeof (nested_field_type tnode [])) with (sizeof tnode) in *.
  assert (Hsz : sizeof tnode = 32) by (vm_compute; try reflexivity).
  assert (Hfk : field_type _key (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = tint) by (vm_compute; reflexivity).
  assert (Hfc : field_type _color (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = tint) by (vm_compute; reflexivity).
  assert (Hfl : field_type _left (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = tptr tnode) by (vm_compute; reflexivity).
  assert (Hfr : field_type _right (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = tptr tnode) by (vm_compute; reflexivity).
  assert (Hfp : field_type _parent (Member_plain _key tint :: Member_plain _color tint :: Member_plain _left (tptr tnode) :: Member_plain _right (tptr tnode) :: Member_plain _parent (tptr tnode) :: nil) = tptr tnode) by (vm_compute; reflexivity).
  rewrite Hsz, Hk, Hc, Hl, Hr, Hp, Hnk, Hnc, Hnl, Hnr, Hnp, Hfk, Hfc, Hfl, Hfr, Hfp.
  assert (Hoff0 : nested_field_offset tnode nil = 0) by reflexivity.
  rewrite Hoff0.
  change (sizeof tint) with 4.
  change (sizeof (tptr tnode)) with 8.
  cbn.
  cbv [VST.floyd.mapsto_memory_block.withspacer].
  unfold VST.floyd.aggregate_pred.aggregate_pred.struct_pred.
   cbn [VST.floyd.aggregate_pred.struct_pred].
   repeat rewrite Z.sub_diag.
   cbn [Z.eq_dec].
   reflexivity.
 Qed.

Lemma singleton_node_data_at_view : forall sh p key color left right parent,
  data_at sh tnode (key, (color, (left, (right, parent)))) p =
    (field_at sh tnode [StructField _key] key p *
     (field_at sh tnode [StructField _color] color p *
      (field_at sh tnode [StructField _left] left p *
       (field_at sh tnode [StructField _right] right p *
        field_at sh tnode [StructField _parent] parent p)))).
Proof.
  intros sh p key color left right parent.
  unfold data_at.
  pose proof (nested_reptype_structlist_lemma tnode nil _ _ eq_refl) as E.
  transitivity (nested_sfieldlist_at sh tnode nil (co_members (get_co _Node))
    (eq_rect (reptype tnode) (fun T => T)
      (key, (color, (left, (right, parent)))) _ E) p).
  - apply singleton_node_field_view.
  - apply singleton_node_view_sep.
Qed.

Lemma root_header_field_view : forall sh root p,
  field_compatible trb [StructField _root] p ->
  data_at sh trb root p = field_at sh trb [StructField _root] root p.
Proof.
  intros sh root p Hfc.
  unfold data_at.
  assert (Hmembers : co_members (get_co _RBTree) =
      (Member_plain _root (tptr tnode) :: nil)).
  { vm_compute; try reflexivity. }
  destruct (cenv_cs ! _RBTree) as [co|] eqn:Hlookup.
  2: { unfold get_co in Hmembers. rewrite Hlookup in Hmembers. simpl in Hmembers. discriminate. }
  assert (Hgco : get_co _RBTree = co).
  { unfold get_co. rewrite Hlookup. reflexivity. }
  pose proof (nested_reptype_structlist_lemma trb nil _ _ eq_refl) as E.
  assert (Hview : field_at sh trb nil root p =
      nested_sfieldlist_at sh trb nil (co_members (get_co _RBTree))
        (eq_rect (reptype trb) (fun T => T) root _ E) p).
  { apply (field_at_Tstruct sh trb nil _RBTree noattr root
      (eq_rect (reptype trb) (fun T => T) root _ E) p).
    - reflexivity.
    - exists E. rewrite <- !eq_rect_eq. reflexivity. }
  rewrite Hview.
  remember (co_members (get_co _RBTree)) as members eqn:Hmem in *.
  rewrite Hmembers in Hmem. inversion Hmem; subst members.
  rewrite <- !eq_rect_eq.
  apply struct_pred_one.
Qed.

Lemma sat_data_at_byval_ofs : forall sh (rsh : readable_share sh) t ch v b ofs,
  type_is_by_value t = true -> access_mode t = By_value ch ->
  type_is_volatile t = false -> field_compatible t nil (Vptr b ofs) ->
  tc_val t v -> decode_val ch (encode_val ch v) = v ->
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
  apply sat_at_orp_l. apply sat_at_andp_prop; [exact Htc |].
  replace (Ptrofs.unsigned (Ptrofs.add ofs (Ptrofs.repr 0))) with
    (Ptrofs.unsigned ofs) by (rewrite Ptrofs.add_zero; reflexivity).
  apply sat_at_address_mapsto.
  - destruct Hfc as [_ [_ [_ [Hal _]]]].
    exact (align_compatible_rec_by_value_inv _ t ch _ Hacc Hal).
  - exact Hdec.
Qed.
