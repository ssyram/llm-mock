Set Default Timeout 300.
Require Import VST.msl.msl_standard.
Require Import VST.veric.own VST.veric.ghosts VST.concurrency.ghosts.
Require Import VST.veric.compcert_rmaps VST.veric.rmaps_lemmas VST.veric.res_predicates.
Require Import VST.floyd.proofauto.
Require Import lifecycle_core lifecycle_sat alloc_iface alloc_min.
Local Open Scope logic.
Module ReplayGhost.
Section Fragments.
Variable gamma : gname.
Hypothesis gamma_free : (4 <= gamma)%nat.
Definition obj := (val * Z)%type.
Definition optr (o : obj) := fst o.
Fixpoint amap (os : list obj) : alloc_map :=
  match os with
  | nil => @psepalg.empty_fpm val alloc_size
  | o :: os' => @psepalg.insert_fpm val EqDec_val alloc_size (optr o) (snd o) (amap os')
  end.

Lemma amap_none : forall p os, ~ In p (map fst os) ->
  psepalg.lookup_fpm (amap os) p = None.
Proof.
  intros p os. induction os as [|o os IH]; intros Hn; simpl.
  - reflexivity.
  - simpl in Hn. rewrite psepalg.fpm_gso.
    + apply IH. tauto.
    + unfold optr. intro E. apply Hn. left. congruence.
Qed.

Lemma amap_join : forall o os, ~ In (fst o) (map fst os) ->
  @join _ (@Join_G alloc_map_Ghost) (alloc_singleton (optr o) (snd o)) (amap os) (amap (o :: os)).
Proof.
  intros o os Hn. unfold alloc_singleton. cbn [amap].
  apply psepalg.insert_fpm_join.
  - apply amap_none. exact Hn.
  - apply psepalg.empty_fpm_join.
Qed.

Definition aelem (os : list obj) : @G (ref_PCM alloc_map_Ghost) :=
  match os with
  | nil => (None, Some (amap nil))
  | _ :: _ => (Some (Tsh, amap os), Some (amap os))
  end.
Lemma aelem_valid : forall os, valid (aelem os).
Proof.
  intros [|o os].
  - simpl. split; [exact I |]. exists (Some (Tsh, amap nil)). constructor.
  - cbn [aelem]. apply (part_ref_valid (P := alloc_map_Ghost)).
Qed.
Definition agx os : {g : Ghost & {a : G | valid a}} :=
  existT _ (ref_PCM alloc_map_Ghost) (exist _ (aelem os) (aelem_valid os)).
Definition agh os : ghost := VST.veric.own.singleton gamma (agx os, NoneP).
Lemma agh_st : forall os, gh_stable (agh os).
Proof. intros os n. unfold agh. rewrite ghost_fmap_singleton. reflexivity. Qed.
Lemma agh_gres : forall os, lifecycle_core.reserved_free (agh os).
Proof.
  intros os i Hi. unfold agh, VST.veric.own.singleton.
  rewrite app_nth1 by (rewrite repeat_length; lia). apply nth_repeat_None.
Qed.
Definition M_ghost os : Model :=
  mkModel (fun _ => false) (fun _ => NOb) (agh os) 1%positive (fun _ => 0) (fun _ => 0)
    empty_out empty_val empty_bnd empty_st (agh_st os) (agh_gres os).

Lemma sat_at_own : forall os, sat_at (M_ghost os) (own gamma (aelem os) NoneP).
Proof.
  intros os n. unfold own. exists (aelem_valid os). split.
  - intro l. simpl. rewrite md_res_eq. apply NO_identity.
  - simpl. rewrite md_lev, md_gh_eq.
    exact (eq_rect_r (fun x => join_sub x (agh os)) (join_sub_refl (agh os)) (agh_st os n)).
Qed.

Lemma parts_split : forall os sh, sh <> Share.bot -> os <> nil -> NoDup (map fst os) ->
  ghost_part (P := alloc_map_Ghost) sh (amap os) gamma |--
  fold_right sepcon emp (map (fun o => alloc_fragment gamma (snd o) (optr o)) os).
Proof.
  induction os as [|o os IH]; intros sh Hsh Hne Hnd; [contradiction |].
  inversion Hnd as [| ? ? Hn Hnd']; subst.
  destruct os as [|o' os'].
  - simpl. rewrite sepcon_emp. unfold alloc_fragment.
    apply exp_right with (x := sh). apply derives_refl.
  - destruct (Share.split sh) as [sh1 sh2] eqn:Hs.
    pose proof (split_join _ _ _ Hs) as Hj.
    assert (H1 : sh1 <> Share.bot)
      by (intro E; apply Hsh; eapply Share.split_nontrivial; eauto).
    assert (H2 : sh2 <> Share.bot)
      by (intro E; apply Hsh; eapply Share.split_nontrivial; eauto).
    rewrite <- (ghost_part_join (P := alloc_map_Ghost) sh1 sh2 sh
      (alloc_singleton (optr o) (snd o)) (amap (o' :: os')) (amap (o :: o' :: os')) gamma Hj
      (amap_join o (o' :: os') Hn) H1 H2).
    simpl fold_right. apply sepcon_derives.
    + unfold alloc_fragment. apply exp_right with (x := sh1). apply derives_refl.
    + apply IH; auto. discriminate.
Qed.

Lemma sat_at_fragments : forall gv os, NoDup (map fst os) ->
  sat_at (M_ghost os)
    (mem_mgr (alloc_min gamma) gv *
     fold_right sepcon emp (map (fun o => alloc_fragment gamma (snd o) (optr o)) os)).
Proof.
  intros gv os Hnd. eapply sat_at_mono; [| apply sat_at_own].
  change (mem_mgr (alloc_min gamma) gv) with (mgr_min gamma gv). unfold mgr_min.
  destruct os as [|o os].
  - change (own gamma (aelem nil) NoneP) with
      (ghost_reference (P := alloc_map_Ghost) (amap nil) gamma).
    Exists (amap nil). simpl. cancel.
  - change (own gamma (aelem (o :: os)) NoneP) with
      (ghost_part_ref (P := alloc_map_Ghost) Tsh (amap (o :: os)) (amap (o :: os)) gamma).
    rewrite <- ghost_part_ref_join. Exists (amap (o :: os)).
    eapply derives_trans with (Q :=
      (ghost_reference (P := alloc_map_Ghost) (amap (o :: os)) gamma *
       ghost_part (P := alloc_map_Ghost) Tsh (amap (o :: os)) gamma)%logic).
    + cancel.
    + apply sepcon_derives; [apply derives_refl |].
      apply parts_split; [apply Share.nontrivial | discriminate | exact Hnd].
Qed.
End Fragments.
End ReplayGhost.
