# Abstract

Retrieval-augmented generation (RAG) is widely deployed on the assumption that grounding an answer in retrieved documents makes it less likely to be wrong. We test that assumption on long-form question answering, where answers span several paragraphs and draw on multiple sources. Across 4,218 questions and three open-weight generators, retrieval reduces unsupported claims by more than half — from 18.4% to 7.9% of sentences — but it simultaneously introduces a failure mode that lexical overlap metrics cannot see: answers that cite a real document for a claim that document does not make. Citation error rises from 2.1% to 11.6%. We argue that RAG relocates hallucination rather than removing it, and that evaluation suites which score faithfulness without scoring attribution will systematically overstate its benefit.

# 1 Introduction

Long-form answering is the setting where retrieval was expected to matter most. A model that must produce six paragraphs about, say, the safety profile of a drug cannot memorise its way through the task; it has to assemble claims from sources it did not see during training. Practitioners therefore treat retrieval as a correctness mechanism: if the passage is in the context window, the reasoning goes, the model has less room to invent. This intuition is rarely stated as a hypothesis, and almost never tested against an alternative explanation — that retrieval changes what a model attends to, without changing how willing it is to assert.

We argue that retrieval does not make a model more truthful; it makes a model more anchored. Under anchoring, the model's claims are pulled toward whatever text is nearby, and the resulting errors are not random but structured: they cluster around entities that appear in the retrieved passage but are not the subject of the claim. This predicts a specific signature — fewer unsupported assertions, more misattributed ones — which is what we observe.

Our contributions are threefold. First, we separate faithfulness from attribution and show that they move in opposite directions under retrieval. Second, we release a 4,218-question long-form benchmark with sentence-level citation labels. Third, we identify a retrieval-specific error pattern that current automatic metrics are structurally unable to detect, and we quantify how much of RAG's reported advantage is an artefact of that blind spot.

# 2 Related Work

Prior work measures faithfulness as the fraction of answer sentences entailed by the retrieved context. This metric is useful and cheap, and it is the reason retrieval looks so effective: a sentence that paraphrases its source scores well, and a sentence that invents a source scores badly. What the metric does not have is a slot for the case in between, where the sentence is supported by some retrieved document but attributed to the wrong one. Attribution studies in summarisation have documented this failure for news articles, but to our knowledge it has not been measured at long-form QA scale, and never jointly with faithfulness.

# 3 Method

We evaluate three instruction-tuned generators (7B, 13B, 70B) under two conditions: closed-book, and retrieval-augmented with the top-5 passages from a BM25 index over a 21M-passage corpus. Prompts, decoding parameters and answer length are held fixed across conditions; only the presence of retrieved context varies. Each generated sentence is annotated for unsupported content and for citation correctness by two trained annotators, with disagreements resolved by a third; agreement is substantial (Cohen's kappa = 0.71 for unsupported, 0.68 for citation).

Long-form answers make automatic scoring unreliable, so we compute all headline numbers from the human annotation and use an LLM judge only as a secondary check. The judge agrees with human labels on 89% of sentences; we report its numbers in Appendix C and do not use them in any claim. Questions were sampled to cover four domains (biomedical, legal, technical, and general knowledge) in proportion to their frequency in the corpus, with a floor of 400 questions per domain.

# 4 Results

Retrieval roughly halves unsupported claims in every model and every domain: 18.4% of closed-book sentences contain at least one unsupported claim, against 7.9% with retrieval. The improvement is largest in biomedical questions (14.2 points) and smallest in legal questions (6.1). Attribution moves the other way. Citation error rises from 2.1% to 11.6%, and the increase is concentrated in answers longer than four paragraphs, where 26% of cited sentences point to a document that does not contain the claim. Aggregate faithfulness — the number most commonly reported — improves by 9.4 points; aggregate correctness, judged by domain experts, improves by only 2.8.

# 5 Discussion

A natural objection is that citation errors are cosmetic: the answer is still supported by the retrieved set, just labelled with the wrong identifier. We tested this directly. When we removed the citation and asked experts to verify the claim against the full retrieved set, 61% of the misattributed sentences were still judged unsupported. The error is not a label error; the model has fused two documents into a claim neither of them makes. A second objection concerns scale: our corpus is English-only and our generators are open-weight. We accept both limits, and we note that the direction of the effect — attribution degrading while faithfulness improves — does not depend on model size in our data.

# 6 Conclusion

Retrieval is a tool for anchoring, not a substitute for verification. Systems that pair retrieval with citation-level checks will inherit most of its benefit; systems that report faithfulness alone will keep shipping answers whose sources do not say what the answer claims. The practical recommendation is narrow and testable: score attribution whenever you score faithfulness, and treat a rising citation-error rate as a stop signal rather than a rounding error.
