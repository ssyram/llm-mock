(* 编译预算——【禁止改大或删除】。Rocq 原生 per-command 超时，覆盖到 Qed 内核复查。
   为什么是 300：单条 tactic/Qed 超过 5min = 发散/病态（不是"函数大所以慢"），
   大 Qed 应当拆成独立的小引理，或先将巨大等价项改成语法同一再收口；别靠调大超时硬扛。
   ★ 上限 300：不得改大、不得 Unset、不得删除。你新建的每个 .v 都必须原样带上这行和本注释。 *)
Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Require Import sha2_256 cs_sha2_256 rep_sha2_256.
Require Import lifecycle_core lifecycle_sat.
#[local] Existing Instance cs_sha2_256.CompSpecs.
Local Open Scope logic.

Definition legal_client_pointer : val := Vptr 1%positive (Ptrofs.repr 4).
Definition client_ctx_type : type := Tstruct _CryptSha256Ctx noattr.

Lemma actual_ctx_layout : sizeof client_ctx_type = 116 /\ alignof client_ctx_type = 4.
Proof. split; reflexivity. Qed.

Lemma legal_client_field_compatible :
  field_compatible client_ctx_type nil legal_client_pointer.
Proof.
  apply fc_Tctx_intro; [lia | exists 1; reflexivity |].
  change (120 < 18446744073709551616). lia.
Qed.

Theorem original_client_raw_pre_is_satisfiable :
  lifecycle_core.sat (ctx_raw Ews legal_client_pointer).
Proof.
  unfold ctx_raw, legal_client_pointer.
  eapply sat_at_sat.
  apply (sat_at_data_at_ Ews (writable_readable_share writable_Ews)).
  exact legal_client_field_compatible.
Qed.

Definition archived_raw_configuration_resources : mpred :=
  ctx_raw Ews legal_client_pointer * (emp * emp).

Theorem archived_raw_configuration_is_satisfiable :
  lifecycle_core.sat archived_raw_configuration_resources.
Proof.
  unfold archived_raw_configuration_resources.
  rewrite !sepcon_emp.
  exact original_client_raw_pre_is_satisfiable.
Qed.

Theorem client_pointer_is_never_malloc_compatible : forall size,
  ~ malloc_compatible size legal_client_pointer.
Proof.
  intros size H.
  unfold malloc_compatible, legal_client_pointer in H.
  destruct H as [Halign Hsize].
  change (8 | 4) in Halign.
  destruct Halign as [k Hk]. lia.
Qed.

Theorem client_pointer_has_no_protocol_size : forall size,
  ~ wf_addr (legal_client_pointer, size).
Proof.
  intros size [_ [_ [Hnull | Hmalloc]]].
  - discriminate Hnull.
  - exact (client_pointer_is_never_malloc_compatible size Hmalloc).
Qed.

Theorem no_pointer_preserving_borrow_encoding :
  forall (GS BT ST:Type) (i:LSt GS BT ST) (bw:Borrow BT),
  In bw (borrows_of i) -> bw_ptr bw = legal_client_pointer ->
  ~ Forall wf_addr (all_addrs i).
Proof.
  intros GS BT ST i bw Hin Hptr Hwf.
  rewrite Forall_forall in Hwf.
  assert (Haddr : In (bw_addr bw) (all_addrs i)).
  {
    unfold all_addrs, cells_of.
    apply in_map_iff. exists (C_bw bw). split; [reflexivity |].
    apply in_or_app. left. apply in_map. exact Hin.
  }
  specialize (Hwf _ Haddr).
  unfold bw_addr in Hwf. rewrite Hptr in Hwf.
  exact (client_pointer_has_no_protocol_size (bw_size bw) Hwf).
Qed.

Theorem no_full_domain_borrow_embedding :
  forall (GS BT ST:Type) (encode:val -> LSt GS BT ST),
  (forall p, lifecycle_core.sat (ctx_raw Ews p) ->
    exists bw, In bw (borrows_of (encode p)) /\ bw_ptr bw = p) ->
  (forall p, lifecycle_core.sat (ctx_raw Ews p) ->
    Forall wf_addr (all_addrs (encode p))) -> False.
Proof.
  intros GS BT ST encode Hfaith Hwf.
  destruct (Hfaith legal_client_pointer original_client_raw_pre_is_satisfiable)
    as [bw [Hin Hptr]].
  eapply (no_pointer_preserving_borrow_encoding GS BT ST
    (encode legal_client_pointer) bw Hin Hptr).
  apply Hwf. exact original_client_raw_pre_is_satisfiable.
Qed.

Print Assumptions archived_raw_configuration_is_satisfiable.
Print Assumptions no_pointer_preserving_borrow_encoding.
Print Assumptions no_full_domain_borrow_embedding.
