# WatchOut! Final VLM Evaluation

Last updated: 2026-11-30

## Dataset

- Total videos: 750
- Development set: 500
- Test set: 250
- Total event groups: 317
- Development event groups: 206
- Test event groups: 111
- Final Dev/Test video overlap: 0
- Final Dev/Test event group overlap: 0

## Final Inference Protocol

- Model: Qwen3-VL-8B-Instruct (4-bit)
- Framework: MLX
- Frame sampling: Hybrid 16 frames
- Primary prompt: B5
- Fallback prompt: B4
- Policy: B5 followed by B4 if no concrete event is detected
- No additional fine-tuning

## Final Ground Truth

| Class | Count |
|---|---:|
| Theft | 42 |
| Damage | 38 |
| Smoking | 37 |
| Abandonment | 38 |
| Normal | 95 |
| Total | 250 |

Two previously uncertain review statuses were corrected
to verified. Their normal class labels remained unchanged.

The original GT files and revision history are retained locally.
Existing inference outputs were not modified.

## Final Test250 Results

| Stage | Alert Recall | Alert F1 | Type Micro-F1 | Type Macro-F1 | Strict Accuracy |
|---|---:|---:|---:|---:|---:|
| Single Camera | 26.45% | 41.84% | 35.71% | 33.48% | 52.00% |
| Camera + Legacy | 39.35% | 56.48% | 50.23% | 47.03% | 58.80% |
| Own Observe | 40.65% | 57.80% | 50.68% | 47.99% | 59.20% |
| Final Ensemble | 43.23% | 60.36% | 50.67% | 48.82% | 59.60% |

- Evaluated videos: 250/250
- Abnormal videos: 155
- Normal videos: 95
- Excluded videos: 0
- Normal false alerts: 0/95
- Observe coverage: 54/250
- Primary abstentions: 0/250

Single Camera is the primary evaluation.
Multi-camera and Observe fusion are post-hoc analyses.

## Final Ensemble: Per-Class Results

| Class | Recall | FPR | F1 |
|---|---:|---:|---:|
| Theft | 4.76% | 5.77% | 7.14% |
| Damage | 63.16% | 0.00% | 77.42% |
| Smoking | 62.16% | 0.00% | 76.67% |
| Abandonment | 21.05% | 0.47% | 34.04% |

## Event Group Evaluation

- Total groups: 111
- Abnormal groups: 67
- Normal groups: 44
- Detected abnormal groups: 28/67
- Group Recall: 41.79%
- Group F1: 58.95%
- Normal group false alerts: 0/44
- Mixed-class groups: 2
- Incomplete GT groups: 0
- Video alerts: 67
- Consolidated alert cards: 28
- Alert card reduction: 58.21%

Alert reduction measures the number of alert cards,
not actual operator time or workload reduction.

## Initial B0-Disjoint Subset

- Videos: 89
- Abnormal: 70
- Normal: 19
- Single Camera Alert Recall: 27.14%
- Final Ensemble Alert Recall: 50.00%
- Final Ensemble Alert F1: 66.67%
- Normal false alerts: 0/19

This subset is disjoint from the initial B0-A inference
event groups. It does not establish independence from
all previous team experiments.

## Results

- [Test150 revised results](soobin/results_revised/)
- [Test250 revised results](team250/results_revised/)
- [B0-disjoint subset results](team250/initial_B0_disjoint/)
- [Final report metrics](team250/report_submission/)
- [Final report figures](team250/report_submission/figures_final/)

## Limitations

- Initial inference before the final dataset split
- Limited theft and abandonment recognition
- Potential exposure through original video identifiers
- Non-uniform frame sampling for some videos
- Incomplete verification of historical engine versions
- Partial Observe coverage
- Post-hoc multi-camera fusion
- Frame-based GT review for some videos
- GT review status correction after inference
- Temporal IoU was not evaluated
- No measured primary abstention performance
- No end-to-end Agent performance claim

The results represent offline VLM evaluation,
not the entire WatchOut! Agent pipeline.

Frame ID validity must not be interpreted as
semantic evidence accuracy.


## Reproducibility and Artifact Scope

Source repository: SoobinSim/WatchOut_DATA_VLM
Source commit: 510d77d

These revised aggregate results supersede the previous
Test148/Test248 evaluation summaries.

The archived scripts retain their original execution
environment and path assumptions. Running them in this
team repository requires adapting the input paths and
providing the corresponding local evaluation inputs.

The revised video-level GT, detailed prediction records,
raw videos, extracted frames, and review logs are not
included in this import.

This directory is an evaluation artifact archive,
not a standalone reproducible evaluation package.
