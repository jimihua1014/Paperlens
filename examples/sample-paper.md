# Attention Is Not Explanation

A. Synthetic, B. Placeholder · Example Conference 2019 · demo excerpt for PaperLens

## Abstract

Attention weights are widely reported as explanations: a high weight is read as evidence that the model used the corresponding input token. We test that reading on three text classification tasks and find that attention distributions are frequently unstable under seed change while predictions remain fixed, which weakens the explanatory claim considerably.

## 1 Introduction

Practitioners increasingly present attention heatmaps alongside model outputs, treating the visualised weights as a justification of the prediction. This habit rests on an assumption that is rarely stated: that the weight assigned to an input token measures the influence of that token on the output.

We argue that this assumption fails on two counts. First, different attention distributions can produce the same prediction, so the observed distribution is not identifiable from behaviour alone. Second, where an explanation does exist, it is often not the distribution the model actually computed.

## 2 Method

We train six models per task with identical hyperparameters but different random seeds, then compare attention distributions pairwise using rank correlation, holding the predictions fixed. Where rank correlation falls below 0.3 while accuracy moves by less than half a point, we label the distribution unstable.

## 3 Results

Across the three tasks, 41% of test examples received unstable attention distributions. The instability was concentrated in longer documents, where average rank correlation dropped to 0.18, and was nearly absent in the shortest quartile.

## 4 Discussion

Our results do not show that attention is uninformative, only that the observed distribution is not a reliable explanation on its own. A defensible claim requires an intervention: freeze the prediction and perturb the weights, then check whether behaviour follows.

## 5 Conclusion

Attention weights should be reported as a diagnostic, not as evidence of influence. We recommend the perturbation check as a minimum standard before any heatmap is offered as an explanation.
