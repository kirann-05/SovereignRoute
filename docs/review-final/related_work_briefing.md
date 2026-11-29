# Three papers to know before the review

Prepared on 29 November 2026 by an AI assistant. It compared our statements with the relevant passages of each paper's
arXiv HTML text. It did not read the papers in full, and this note does not replace reading them: read at least the
abstract and the result we cite.

## Doula and Mühlhäuser, arXiv:2610.28937
*Auditing Conformal Prediction for Language Models Under Inference-Time Model Shift*
https://arxiv.org/abs/2610.28937

- **What they did:** calibrated conformal prediction under one quantization mode and temperature and used it under
  another, with 8 language models, 4 benchmarks and 12 settings.
- **What they found:** coverage can drop a lot, and the effect differs across models and datasets, with no simple order.
- **What it means for us:** "reusing a calibration breaks in some cases and not others" is not new.
- **How we differ:** their target is how often the prediction set contains the right answer. Ours is the error of the
  answers a small model keeps inside a cascade. We saw no cascade or Learn-then-Test experiment in the text searched.

## Rodriguez Dominguez, Shahzad and Hong, arXiv:2609.31155
*Teacher-Anchored Selection of Post-Training Quantized Models under Domain Shift*
https://arxiv.org/abs/2609.31155

- **What they did:** chose among compressed **image classifiers** (CNNs and Vision Transformers) with few or no labels.
  Their versions of ATC and DoC are calibrated on a teacher model's answers, not on true labels.
- **What they found:** for CNNs whose most compressed versions had collapsed but stayed over-confident, confidence-based
  estimators (including their ATC versions) ranked the models close to backwards. **Their DoC version did not:** it did
  about as well as the teacher-distortion baseline.
- **What it means for us:** don't say we were first to test ATC or DoC on compressed models, and don't say DoC failed
  in their paper.
- **How we differ:** compressed language models, and the labelled-source forms of the two estimators.

## Kotte, arXiv:2606.29054
*When Can Conformal Risk Control Certify LLM Outputs?*
https://arxiv.org/abs/2606.29054

- **What they did:** single models that may abstain, on extraction and question-answering tasks.
- **What we cite:** a fixed threshold moved to a new dataset broke a 10% target in 14 of 16 model-and-dataset runs. In
  all 16 the new data were much harder (base error 40 to 84%).
- **What it means for us:** a fixed threshold failing on different data is already reported.
- **How we differ:** they study abstention by one model; we study which questions a cascade passes to a larger model.

## A safe answer if asked
"These studies already show related effects. We claim no new method and no new general finding. Our limited search did
not find our exact setting, which does not show that nobody has studied it."
