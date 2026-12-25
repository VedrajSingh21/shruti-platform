# Shruti Signal v1 — model card

**Purpose:** an original, small learned model for local acoustic triage in Voice
Anatomy. It suggests which short intervals look quiet, periodic or noise-like,
so a researcher can prioritize listening. It is not a foundation LLM, speech
recognizer, speaker classifier, voice clone, naturalness scorer or breath
detector. Do not use its predictions as human listening evidence.

## Training and evaluation

- Model: 3-class softmax regression, 5 signal features, 18 learned parameters
  (including bias), fitted from scratch on CPU.
- Training: 1,200 original artificial non-speech calibration windows. Validation:
  360 independent generated windows. Held-out test: 480 independent generated
  windows. Each split uses a different seeded generator stream, balanced
  by class. All 2,040 PCM windows are SHA-256 unique across splits; there are
  no recordings of people, third-party audio or API calls.
- Labels are the generator regimes: low-level calibration signals (including
  silence), periodic signals with harmonics and low-level noise, colored noise
  with a weak harmonic component. Amplitude, frequency, phase, coloration and
  nuisance component vary; there are deliberately clear differences between
  these regimes. No real-world ground truth is implied.
- 80 ms mono windows at 8 kHz; RMS dBFS, zero-crossing rate, maximum normalized
  autocorrelation at even lags, crest factor and lag-one autocorrelation.
  Features standardized using training data only.
- 220 full-batch gradient steps on cross-entropy with L2 regularization,
  learning rate 0.18. Score threshold selected on validation, with feature
  bounds learned on training data. Scores are not calibrated probabilities.
- All original artifact parameters, training settings, seeds, split confusion
  matrices and counts are in `backend/shruti_backend/model_data/signal_v1.json`.
  The model digest is returned by CLI and API.

## Measured result (synthetic calibration distribution only)

| Split | Correct / total | Unresolved | Incorrect | Coverage |
|---|---:|---:|---:|---:|
| Validation | 357 / 360 | 3 | 0 | 99.17% |
| Held-out | 478 / 480 | 2 | 0 | 99.58% |

Counting abstentions as unsuccessful, held-out accuracy is 99.58% on the
**generated calibration task**, not on actual speech. All 478 accepted
held-out windows were correct under the generator labels. These synthetic
splits share a generator family; they do not establish out-of-distribution
generalization. No inference on organizer beta audio or actual human speech
was used for training or reported as evidence.

## Use and limitations

Open Voice Anatomy and select or upload a recording. The server runs the local
**Signal model** automatically as part of analysis. The summary and exported timestamped windows help direct listening. Export the JSON
report for reproducibility (contains audio and model SHA-256, no raw WAV).
Existing human annotation and deterministic measurements remain separate.
Long clips are sampled at up to 300 evenly spaced full windows, not exhaustively
segmented. Very short clips may contain no full window. Stereo cancellation,
clipping, unusual microphone noise, mixed signals, fricatives, music and
environmental sounds can all produce wrong classifications. Abstention is a
limited extrapolation safeguard, not a guarantee. Do not interpret quiet as
absence of speech, periodic as a person speaking, or noise-like as breathing.

## Reproduce

```sh
python -m pip install -r backend/requirements.txt
cd backend
python train_signal_model.py --output /tmp/signal-v1-retrained.json
python -c "from shruti_backend.acoustic_model import model_info; print(model_info())"
```

On Windows, use a writable output path of your choice. Floating-point
parameters may differ slightly across platforms; evaluation counts and
predictions should be checked, not assumed. The included model uses ordinary
JSON, no executable weight files and no paid dependencies.

Next research step: obtain explicitly consented, independently annotated
speech and non-speech intervals, split by speaker/session rather than adjacent
windows, evaluate the frozen model before any retraining. Establish human
agreement and publish only permitted aggregate results. This release has no
automatic private-data training or claim of validated breath detection.
