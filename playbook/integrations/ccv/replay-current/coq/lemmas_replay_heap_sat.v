Set Default Timeout 300.
Require Import VST.veric.own VST.veric.ghosts VST.concurrency.ghosts.
Require Import VST.floyd.proofauto.
Require Import alloc_iface alloc_min lifecycle_core lifecycle_sat.
Require Import lemmas_replay_cells lemmas_replay_layout lemmas_replay_alloc_layout
  lemmas_replay_model lemmas_replay_content_sat lemmas_replay_ghost.
Local Open Scope logic.

Definition replay_fragments gamma cs :=
  fold_right sepcon emp
    (map (fun c => alloc_fragment gamma (replay_size c) (replay_ptr c)) cs).

Lemma replay_fragment_token : forall gamma c,
  replay_malloc c ->
  alloc_fragment gamma (replay_size c) (replay_ptr c) * weak_valid_pointer (replay_ptr c)
  |-- replay_token (alloc_min gamma) c.
Proof.
  intros gamma c Hmalloc. unfold replay_token.
  change (malloc_token' (alloc_min gamma) Ews (replay_size c) (replay_ptr c)) with
    (tok_min gamma Ews (replay_size c) (replay_ptr c)).
  unfold tok_min. apply andp_right; [apply prop_right; exact Hmalloc | apply derives_refl].
Qed.

Lemma replay_fragments_contents : forall gamma cs,
  Forall replay_malloc cs ->
  replay_fragments gamma cs * replay_contents Tsh cs |-- replay_heap (alloc_min gamma) cs.
Proof.
  intros gamma cs. induction cs as [|c cs IH]; intros Hmalloc.
  - unfold replay_fragments, replay_contents, replay_heap. simpl.
    rewrite sepcon_emp. apply derives_refl.
  - inversion Hmalloc as [|? ? Hmc Htail]; subst.
    change ((alloc_fragment gamma (replay_size c) (replay_ptr c) * replay_fragments gamma cs) *
      (replay_data Tsh c * replay_contents Tsh cs) |--
      replay_owns (alloc_min gamma) c * replay_heap (alloc_min gamma) cs).
    sep_apply (replay_top_split c).
    sep_apply (replay_fragment_token gamma c Hmc).
    sep_apply (IH Htail). unfold replay_owns. cancel.
Qed.

Lemma replay_heap_sat_at : forall gamma (Hgamma : (4 <= gamma)%nat) gv cs,
  replay_shape cs ->
  sat_at (md_union
    (ReplayGhost.M_ghost gamma Hgamma (replay_allocations cs)) (replay_models cs))
    (mem_mgr (alloc_min gamma) gv * replay_heap (alloc_min gamma) cs).
Proof.
  intros gamma Hgamma gv cs Hshape.
  pose proof (replay_allocations_distinct cs Hshape) as Hdistinct.
  pose proof (ReplayGhost.sat_at_fragments gamma Hgamma gv (replay_allocations cs) Hdistinct) as Hghost.
  unfold replay_allocations in Hghost. rewrite map_map in Hghost.
  change (sat_at (ReplayGhost.M_ghost gamma Hgamma (replay_allocations cs))
    (mem_mgr (alloc_min gamma) gv * replay_fragments gamma cs)) in Hghost.
  eapply sat_at_mono with (P :=
    ((mem_mgr (alloc_min gamma) gv * replay_fragments gamma cs) * replay_contents Tsh cs)%logic).
  - eapply derives_trans with (Q :=
      (mem_mgr (alloc_min gamma) gv * (replay_fragments gamma cs * replay_contents Tsh cs))%logic).
    + cancel.
    + apply sepcon_derives; [apply derives_refl |].
      apply replay_fragments_contents. exact (proj2 Hshape).
  - apply sat_at_sepcon.
    + intros location H. discriminate.
    + apply replay_models_ghost_nil.
    + exact Hghost.
    + apply replay_contents_sat. exact (proj1 Hshape).
Qed.

Theorem replay_shape_satisfiable : forall gv cs,
  replay_shape cs ->
  sat (mem_mgr (alloc_min first_free_gname) gv * replay_heap (alloc_min first_free_gname) cs).
Proof.
  intros gv cs Hshape. eapply sat_at_sat.
  exact (replay_heap_sat_at first_free_gname ltac:(unfold first_free_gname; lia) gv cs Hshape).
Qed.
Print Assumptions replay_shape_satisfiable.
