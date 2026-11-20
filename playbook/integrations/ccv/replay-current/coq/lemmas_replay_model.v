Set Default Timeout 300.
Require Import VST.veric.address_conflict.
Require Import VST.floyd.proofauto.
Require Import rbtree cs_rbtree rep_rbtree lifecycle_sat lemmas_replay_cells lemmas_replay_layout.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Lemma replay_header_size : sizeof trb = 8.
Proof. unfold trb. simpl. reflexivity. Qed.
Lemma replay_node_size : sizeof tnode = 32.
Proof. unfold tnode. simpl. reflexivity. Qed.

Definition replay_bytes b ofs delta chunk value :=
  M_bytes Tsh rT (b, Ptrofs.unsigned ofs + delta) (size_chunk chunk) (encode_val chunk value).
Definition replay_node_model b ofs k color l r parent :=
  md_union (md_union (md_union (md_union
    (replay_bytes b ofs 0 Mint32 (Vint (Int.repr k)))
    (replay_bytes b ofs 4 Mint32 (Vint (Int.repr color))))
    (replay_bytes b ofs 8 Mptr l))
    (replay_bytes b ofs 16 Mptr r))
    (replay_bytes b ofs 24 Mptr parent).
Definition replay_model c :=
  match c with
  | ReplayHeader (Vptr b ofs) root => replay_bytes b ofs 0 Mptr root
  | ReplayNode (Vptr b ofs) k color l r parent => replay_node_model b ofs k color l r parent
  | _ => M_empty
  end.

Lemma replay_bytes_inside : forall b ofs delta chunk value full location,
  0 <= delta -> delta + size_chunk chunk <= full ->
  md_fp (replay_bytes b ofs delta chunk value) location = true ->
  adr_range (b, Ptrofs.unsigned ofs) full location.
Proof.
  intros b ofs delta chunk value full [bl z] Hdelta Hfull H.
  unfold replay_bytes in H. simpl in H. unfold in_range in H.
  destruct (adr_range_dec _ _ _) as [[E Hz] |]; [| discriminate].
  unfold adr_range in *. simpl in *. split; [exact E | lia].
Qed.

Lemma replay_node_inside : forall b ofs k color l r parent location,
  md_fp (replay_node_model b ofs k color l r parent) location = true ->
  adr_range (b, Ptrofs.unsigned ofs) 32 location.
Proof.
  intros b ofs k color l r parent location H.
  unfold replay_node_model, md_union in H. simpl in H.
  repeat rewrite Bool.orb_true_iff in H.
  destruct H as [[[[H | H] | H] | H] | H].
  - exact (replay_bytes_inside b ofs 0 Mint32 (Vint (Int.repr k)) 32 location ltac:(lia) ltac:(simpl; lia) H).
  - exact (replay_bytes_inside b ofs 4 Mint32 (Vint (Int.repr color)) 32 location ltac:(lia) ltac:(simpl; lia) H).
  - exact (replay_bytes_inside b ofs 8 Mptr l 32 location ltac:(lia) ltac:(simpl; lia) H).
  - exact (replay_bytes_inside b ofs 16 Mptr r 32 location ltac:(lia) ltac:(simpl; lia) H).
  - exact (replay_bytes_inside b ofs 24 Mptr parent 32 location ltac:(lia) ltac:(simpl; lia) H).
Qed.

Lemma replay_model_footprint : forall c location,
  md_fp (replay_model c) location = true ->
  exists b ofs, replay_ptr c = Vptr b ofs /\
    adr_range (b, Ptrofs.unsigned ofs) (replay_size c) location.
Proof.
  intros c location H. destruct c; destruct p; simpl in H; try discriminate.
  - exists b, i. split; [reflexivity |].
    change (adr_range (b, Ptrofs.unsigned i) (sizeof trb) location).
    rewrite replay_header_size.
    exact (replay_bytes_inside b i 0 Mptr root 8 location ltac:(lia) ltac:(simpl; lia) H).
  - exists b, i. split; [reflexivity |].
    change (adr_range (b, Ptrofs.unsigned i) (sizeof tnode) location).
    rewrite replay_node_size.
    exact (replay_node_inside b i key color left right parent location H).
Qed.

Lemma replay_models_disjoint : forall c d,
  replay_disjoint c d -> disjoint (replay_model c) (replay_model d).
Proof.
  intros c d Hnone location Hc.
  destruct (md_fp (replay_model d) location) eqn:Hd; [| reflexivity].
  exfalso. apply Hnone.
  destruct (replay_model_footprint c location Hc) as (b & ofs & Hptr & Hr).
  destruct (replay_model_footprint d location Hd) as (b' & ofs' & Hptr' & Hr').
  exists (b, Ptrofs.unsigned ofs), (b', Ptrofs.unsigned ofs').
  repeat split; try (rewrite Hptr; reflexivity); try (rewrite Hptr'; reflexivity).
  exists location. split; assumption.
Qed.

Lemma replay_model_ghost_nil : forall c, md_gh (replay_model c) = nil.
Proof. intros c. destruct c; destruct p; reflexivity. Qed.

Fixpoint replay_models cs :=
  match cs with nil => M_empty | c :: tail => md_union (replay_model c) (replay_models tail) end.
Definition replay_contents sh cs := fold_right sepcon emp (map (replay_data sh) cs).
Lemma replay_models_ghost_nil : forall cs, md_gh (replay_models cs) = nil.
Proof. intros [|c cs]; [reflexivity | apply replay_model_ghost_nil]. Qed.

Lemma replay_model_tail_disjoint : forall c cs,
  Forall (replay_disjoint c) cs -> disjoint (replay_model c) (replay_models cs).
Proof.
  intros c cs. induction cs as [|d cs IH]; intros H; simpl.
  - apply disjoint_empty_r.
  - inversion H; subst. apply disjoint_union_r.
    + apply replay_models_disjoint. assumption.
    + apply IH. assumption.
Qed.
