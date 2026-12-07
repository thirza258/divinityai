# Phase 2: Claim Verification and Contradiction Detection

This page covers two checks that run after the answer is generated:

- **Claim verification** checks each claim in the draft answer against the retrieved passages (`backend/qa/claim_verifier.py`).
- **Contradiction detection** finds retrieved passages that may differ on the question (`backend/qa/contradiction_detector.py`).

Both checks are automated and look only at the passages retrieved for the question. They do not certify that an answer is religiously correct. They never rank passages, resolve a disagreement, or claim consensus.

## Response contract

Every pipeline answer that reaches generation carries a top-level `verification` key. The out-of-scope and error responses do not have it, and neither do messages saved before this change.

```json
{
  "checked": true,
  "claims": [
    {
      "text": "Exact sentence from the draft. [Q 1:1]",
      "status": "supported",
      "citations": ["Q 1:1"],
      "supporting_sources": ["Q 1:1"],
      "reason": "Short explanation from the verifier."
    }
  ],
  "summary": {
    "supported": 1, "partially_supported": 0, "contradicted": 0,
    "unsupported": 0, "interpretation": 0, "requires_scholarly_review": 0
  },
  "contradictions": [
    {
      "group_id": "g1",
      "sources": ["Q 1:1", "C Example/2"],
      "summary": "One neutral sentence on how the passages differ.",
      "kind": "genuine_disagreement",
      "notes": ""
    }
  ],
  "contradictions_checked": true
}
```

- `checked: false` means verification did not run or failed. It never means the answer passed. When `checked` is false, `claims` is empty and every `summary` count is 0.
- `summary` always contains all six statuses.
- `citations` are taken from the claim text. `supporting_sources` lists only tags that are in the retrieved context.
- `contradictions_checked: false` with an empty list means the check did not run or failed. It does not mean the passages agree.

The response serializer validates the key (`VerificationSerializer` in `backend/qa/serializers.py`). The key is saved in `Message.response` and comes back when a conversation is reopened.

## Claim statuses

| Status | Meaning | Effect on the answer |
|---|---|---|
| `supported` | A retrieved passage states what the claim says, and the passage is one the claim cites. | Kept. |
| `partially_supported` | A passage supports part of the claim, or the support comes from a passage the claim does not cite. | Kept. The answer becomes `partial`. |
| `contradicted` | A retrieved passage states something incompatible with the claim. | Removed. |
| `unsupported` | No retrieved passage states this. Also used for any claim of consensus. | Removed. |
| `interpretation` | A reasonable reading of the passages that goes beyond their literal wording. | Kept. |
| `requires_scholarly_review` | A ruling or a disputed matter that the passages alone cannot settle. | Kept. The answer becomes `partial`. |

## Flow

1. **Citation allowlist.** This check was already in the pipeline. If the draft has no citation, or cites a tag outside the retrieved context, the answer falls back to the retrieved passages (`context_only`). The judge is not called.
2. **Segmentation.** The draft is split into sentences. A citation written right after a sentence's final punctuation belongs to that sentence. Bullets and numbering are removed. Markdown headings and lines that hold only citations are skipped. Each claim's `text` is an exact substring of the draft.
3. **Deterministic pre-checks**, in this order:
   - A claim that cites a tag outside the context is `unsupported`.
   - An uncited sentence that is framing is not treated as a claim. Framing means a section label (`**Evidence:**`, a line ending in `:`), a scholar disclaimer, or a gap statement about the retrieved material ("the passages do not mention ..."). The detection covers English, Arabic and Indonesian. A gap statement must name the passages, sources or context. Sweeping statements such as "the scripture does not mention X" or "no narration forbids X" are claims.
   - Consensus wording ("all scholars agree", "consensus", "ijma", "إجماع", "konsensus") makes the claim `unsupported`, cited or not. Publishing it would have the answer claim consensus.
   - Some claims go to the judge: a claim with a citation, an uncited sentence with interpretive wording ("suggests", "this means", "يدل", "menunjukkan"), or an uncited sentence that refers to the passages ("Together, these passages ..."). Uncited claims are sent marked as interpretive.
   - Any other uncited sentence is a factual claim without a citation, so it is `unsupported`.
4. **LLM judge.** One call covers all remaining claims. It uses the `OPENROUTER_HALLUCINATION_MODEL` setting and both languages of every passage. The reply must be strict JSON with exactly one valid verdict per claim. Code fences and text around the JSON are tolerated. Anything else (a provider error, invalid JSON, a missing or duplicate id, an unknown status) gives `checked: false`. After the judge replies:
   - A `supported` or `partially_supported` claim with no supporting tag inside the context becomes `unsupported`. A citation existing never proves a claim.
   - A `supported` claim whose support comes only from a passage it does not cite becomes `partially_supported`.
   - An uncited claim can be at most `interpretation`. If the judge marks it `supported` or `partially_supported` with a supporting tag, it becomes `interpretation`. If the judge marks it `requires_scholarly_review` or `unsupported`, it becomes `unsupported`.
5. **Remediation.** `apply_verification(answer, result)` removes `unsupported` and `contradicted` claims. It then drops lines left with only a bullet and collapses extra blank lines. No qualifier text is inserted, because inserted English would be wrong in Arabic and Indonesian answers. Instead, the pipeline adds the localized "limited" notice when it publishes a `partial` answer.
6. **Re-validation.** The pipeline runs the citation allowlist again on the rewritten answer.
7. **Answer mode:**
   - `grounded`: every claim is `supported` or `interpretation`, and the evidence was sufficient.
   - `partial`: verified, cited content remains, and some claim was removed, partially supported, or needs scholarly review. The limited-evidence notice is added at the top.
   - `context_only`: verification is unavailable, no cited `supported`, `partially_supported` or `interpretation` claim remains, or the rewritten answer fails the allowlist. The retrieved passages are shown instead.
8. **Safety.** `safety.hallucination_detected` is true when any claim is `unsupported` or `contradicted`. `safety.flagged_spans` holds `"<claim> — <reason>"` strings.
9. **Contradiction detection.** This runs on the final sources when there are at least two distinct source tags, whatever the answer mode. One LLM call groups passages that may differ and labels each group:
   - `genuine_disagreement`: the passages state incompatible things on the same point.
   - `complementary`: the passages explain different aspects of the point.
   - `context_difference`: the passages apply to different situations.

   A group is dropped if it names a tag outside the context, has fewer than two sources, or has an unknown kind. A summary or note that ranks or resolves the passages (for example "correct", "stronger", "abrogates", "consensus") is replaced with a fixed neutral sentence. Any failure returns `[]` with `contradictions_checked: false`.

`pipeline_meta.llm_calls` counts one call for each claim-verification attempt and one for each contradiction check that runs.

## Feature flags

Both flags are read from the environment on every request.

| Variable | Default | When off |
|---|---|---|
| `CLAIM_VERIFICATION_ENABLED` | `true` | The legacy whole-answer check (`detect_hallucinations`) runs instead, and `verification.checked` is `false`. |
| `CONTRADICTION_DETECTION_ENABLED` | `true` | The check does not run, and `contradictions_checked` is `false`. |

## User interface

Each assistant message that has `verification` shows two collapsible sections under **Sources**:

- **Verification** shows the count for each status and every claim with its status badge and reason. It also shows a fixed note: this is an automated check of the retrieved passages, not a certification of religious correctness. When `checked` is false, the section says the claims could not be checked.
- **Retrieved passages differ** appears only when there are groups. It lists each group's source tags, its kind, and a neutral summary. A note says the check does not decide between the passages.

Messages without `verification` (older saved messages, out-of-scope replies and errors) show neither section.

## Limitations

- **Segmentation is sentence-based.** A sentence that holds two claims is judged as one claim. Abbreviations such as "e.g." can split a sentence early.
- **Uncited sentences are removed.** The generation prompt asks for citations on references, not on every sentence. Its "Explanation" and "Closing" sections are mostly uncited synthesis. Such a sentence is removed unless it is framing, uses interpretive wording, or refers to the passages and the judge accepts it as an interpretation.
  - Test: a synthetic draft in the prompt's Direct answer / Evidence / Explanation / Closing structure, with 8 claims. 2 of them were removed deterministically ("Rest and sharing appear as linked practices.", "In summary, ..."). Up to 2 more were removed when the judge named no supporting passage.
  - Effect: expect many real answers to be `partial`, with `safety.hallucination_detected` true.
  - Recommended follow-up, outside this change: in `GENERATION_SYSTEM_PROMPT`, ask for a citation on every sentence that states what a passage says.
- **Framing and interpretive detection uses fixed phrase lists** in English, Arabic and Indonesian. Phrasings not on the lists are treated as factual claims.
- **The judge is a model.** It can be wrong in either direction. The deterministic rules only make it stricter: they never upgrade a claim the judge rejected.
- **Removed claims still appear in the Verification panel** with their status, so the user can see what was taken out.
- **Neutral wording is enforced by a word list.** The list can replace a neutral summary that happens to use a listed word, for example "correct".
- **The call count can be one too high.** `llm_calls` counts the verification attempt even when every claim was decided without the judge. This happens, for example, when every cited claim uses consensus wording.
- **Out-of-scope early returns have no `verification` key.**
