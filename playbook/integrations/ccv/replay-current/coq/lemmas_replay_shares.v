Set Default Timeout 300.
Require Import VST.floyd.proofauto.
Module ReplayShareProof.
Import Share sepalg.

Lemma join_Ews_retainer : join Ews (snd (split Lsh)) Tsh.
Proof.
  unfold Ews, extern_retainer.
  destruct (split Lsh) as [a b] eqn:H. simpl.
  split.
  - rewrite glb_commute, distrib1. rewrite glb_commute.
    destruct (split_join _ _ _ H) as [H0 H1].
    rewrite H0. rewrite lub_commute, lub_bot.
    clear - H1.
    pose proof (lub_upper2 a b).
    rewrite H1 in H.
    pose proof (glb_less_both H (ord_refl Rsh)).
    rewrite glb_Lsh_Rsh in H0.
    apply ord_antisym; auto. apply bot_correct.
  - rewrite (lub_commute a). rewrite lub_assoc.
    destruct (split_join _ _ _ H) as [H0 H1].
    rewrite H1. rewrite lub_commute. apply lub_Lsh_Rsh.
Qed.

Lemma complement_Ews : comp Ews = snd (split Lsh).
Proof. apply join_top_comp, join_Ews_retainer. Qed.

Lemma complement_Ews_nonidentity : nonidentity (comp Ews).
Proof.
  rewrite complement_Ews.
  pose proof (surjective_pairing (split Lsh)) as Hsplit.
  pose proof (split_nontrivial' _ _ _ Hsplit).
  pose proof Lsh_nonidentity.
  unfold nonidentity, not in *. auto.
Qed.
End ReplayShareProof.
