Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import cs_rbtree rep_rbtree alloc_iface lemmas_replay_shares.
Local Open Scope logic.
#[local] Existing Instance CompSpecs.

Inductive ReplayCell :=
| ReplayHeader (p root : val)
| ReplayNode (p : val) (key color : Z) (left right parent : val).

Definition replay_ptr c :=
  match c with ReplayHeader p _ | ReplayNode p _ _ _ _ _ => p end.
Definition replay_size c : Z :=
  match c with ReplayHeader _ _ => sizeof trb | ReplayNode _ _ _ _ _ _ => sizeof tnode end.
Definition replay_data sh c : mpred :=
  match c with
  | ReplayHeader p root => data_at sh trb root p
  | ReplayNode p k color l r parent =>
      data_at sh tnode (Vint (Int.repr k), (Vint (Int.repr color), (l, (r, parent)))) p
  end.
Definition replay_token A c := malloc_token' A Ews (replay_size c) (replay_ptr c).
Definition replay_owns A c := replay_token A c * replay_data Ews c.
Definition replay_heap A cs := fold_right sepcon emp (map (replay_owns A) cs).

Fixpoint replay_tree_cells s dead parent : list ReplayCell :=
  match s with
  | ALeaf => nil
  | ANode p k color l r =>
      (if in_dec eq_dec p dead then nil
       else [ReplayNode p k color (a_addr l) (a_addr r) parent]) ++
      replay_tree_cells l dead p ++ replay_tree_cells r dead p
  end.

Lemma replay_heap_app : forall A xs ys,
  replay_heap A (xs ++ ys) = replay_heap A xs * replay_heap A ys.
Proof.
  intros A xs. induction xs as [|x xs IH]; intros ys.
  - unfold replay_heap. simpl. rewrite emp_sepcon. reflexivity.
  - unfold replay_heap in *. simpl. rewrite IH, sepcon_assoc. reflexivity.
Qed.

Lemma replay_raw_tree : forall A s dead parent,
  raw_nodes_rep_except A s dead parent = replay_heap A (replay_tree_cells s dead parent).
Proof.
  intros A s. induction s as [|p k color l IHl r IHr]; intros dead parent.
  - reflexivity.
  - simpl. rewrite !replay_heap_app, <- IHl, <- IHr.
    destruct (in_dec EqDec_val p dead); simpl.
    + unfold replay_heap. simpl. repeat rewrite emp_sepcon. reflexivity.
    + unfold replay_heap. simpl. repeat rewrite sepcon_emp.
      unfold replay_owns, replay_token, replay_data, replay_size, replay_ptr, raw_node_rep.
      rewrite sepcon_assoc. reflexivity.
Qed.

Lemma replay_live_tree : forall A (HA : AllocAPD A) s parent,
  addr_rep A s parent = replay_heap A (replay_tree_cells s nil parent).
Proof.
  intros. rewrite (addr_rep_raw_nodes_equiv A HA), replay_raw_tree. reflexivity.
Qed.

Lemma replay_data_valid : forall c,
  replay_data (Share.comp Ews) c |-- weak_valid_pointer (replay_ptr c).
Proof.
  intros c. destruct c; simpl.
  all: eapply derives_trans; [apply data_at_valid_ptr | apply valid_pointer_weak].
  all: try (simpl; rep_lia).
  all: apply ReplayShareProof.complement_Ews_nonidentity.
Qed.

Lemma replay_top_split : forall c,
  replay_data Tsh c |-- replay_data Ews c * weak_valid_pointer (replay_ptr c).
Proof.
  intros c.
  eapply derives_trans with (Q := replay_data Ews c * replay_data (Share.comp Ews) c).
  - destruct c; simpl;
      erewrite <- (data_at_share_join Ews (Share.comp Ews) Tsh) by apply comp_join_top;
      apply derives_refl.
  - apply sepcon_derives; [apply derives_refl | exact (replay_data_valid c)].
Qed.
