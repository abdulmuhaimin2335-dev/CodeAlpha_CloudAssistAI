# How well does CloudAssist route a question?

**NLP v3.1 is frozen. Independent human evaluation is pending.** Lambda version 3 identifies an AWS deployment. It is separate from the model revision.

## Method

The runtime indexes 550 synthetic commercial questions across 22 intents. It combines word and character TF-IDF features, cosine similarity, spelling correction, intent profiles and rules that check the requested action. The selected configuration uses a score floor of 0.24 and a minimum top-two gap of 0.08. These scores are decision signals, not probabilities. The separate 48 negative training examples support comparative experiments. The selected runtime disables that optional negative index.

The [development set](../evaluation/groups.json) contains 272 synthetic questions in 136 paraphrase pairs. Four grouped folds keep each pair together. Each fold has 44 supported and 24 negative cases. The training index stays fixed. For each held fold the score and gap thresholds are selected on the other three folds. The architecture and routing rules were informed by development errors, so estimates may be optimistic. Earlier synthetic test sets were examined in previous cycles and are preserved for overlap checks only.

## Grouped development results

| Metric | Result | Target | Interpretation |
| --- | ---: | ---: | --- |
| Supported intent accuracy | 76.70% | 90% | 135 of 176 matched the intended policy |
| Fallback recall | 90.63% | 90% | 87 of 96 negative cases avoided a policy answer |
| Fallback precision | 74.36% | 85% | 87 of 117 abstentions occurred on negative cases |
| Macro F1 | 81.44% | 90% | Equal weighting across the 22 supported intents |
| Strict decision accuracy | 76.47% | — | 208 of 272 matched the required answer, clarification or fallback |

The two fallback metrics combine clarification and refusal as abstentions. Strict decision accuracy distinguishes the two. Only the fallback recall target was reached.

**Where the model fails.** Among valid requests, 11 were routed to the wrong intent and 30 received an unnecessary abstention. Damaged-item and missing-parcel questions each matched 4 of 8 times. Five of 48 unrelated or unsupported cases received a policy answer. Only 33 of 48 ambiguous or multi-goal cases received the expected clarification. The model does not maintain multi-turn context. Treat each question as self-contained.

## Reproduce the numbers

From the repository root with Python 3.14, run the selected experiment and compare the entire resulting cross-fold record to the frozen study.

```sh
python -B -c "from evaluation.evaluate import verify; from evaluation.datasets import development,read,HERE; from evaluation.tune import experiment; verify(); r=experiment('resolved',list(development()))['crossfold']; assert r==read(HERE/'results/v3_final_study.json')['candidates']['resolved']['crossfold']; print(r['counts'],r['macro_f1'])"
```

- [Frozen study](../evaluation/results/v3_final_study.json) and [matrix](../evaluation/results/v3_matrix.csv) contain the exact predictions and counts by class. The compact v2 data in [archive](../archive/v2/cloudassist/data/) supports reproducibility.
- `python -B -m evaluation.evaluate` verifies the [v3.1 lock](../evaluation/v3_final_lock.json) and applies one final threshold pair across all development cases. That gives **136/176** supported hits. The grouped comparison above is **135/176**. Neither is a human test.
- `python -B -m evaluation.bench` measures the local engine. `python -B -m backend.benchmark` measures the local HTTP service. Network and cold-start performance differ from both.

For independent acceptance, commission fresh questions from writers unfamiliar with the examples or outputs. Keep messages and author information outside version control. Review authorship, label coverage, overlap and the private scoring protocol before opening submissions. The frozen evaluator's optional human-export path still labels its digest using the earlier `v3_lock.json` file. Record the actual `v3_final_lock.json` digest separately before relying on any future human report. No human scores are presented here.
