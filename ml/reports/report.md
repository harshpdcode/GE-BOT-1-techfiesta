# GE-BOT-1 Phase 1 Model Evaluation Report

- **Generated:** 2026-12-27T15:14:22.390166+00:00
- **Architecture:** `mobilenetv3_large_100` (30 classes across 8 trained crops + `not_a_leaf_or_unclear`)
- **Trained crops:** `chilli`, `cotton`, `grape`, `groundnut`, `maize`, `potato`, `sugarcane`, `tomato`
- **Temperature Scaling:** `T = 0.8978`

## 1. Lab-Style vs External Field Accuracy (Honest Domain Gap)

| Split | Samples | Top-1 Acc | Crop-Aware Top-1 | Top-3 Acc | Macro F1 | ECE (Before -> After) | Accepted Acc @ Threshold | Abstain Rate |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Lab-style test (PlantVillage held-out) | 746 | 90.6% | 91.3% | 96.2% | 0.7069 | 0.0460 -> 0.0264 | 96.7% | 18.0% |
| External field test (PlantDoc test + Cotton/Groundnut/Sugarcane field) | 1030 | 77.4% | 80.9% | 89.3% | 0.6106 | 0.0437 -> 0.0412 | 94.8% | 39.0% |

- **Lab-vs-Field Top-1 Gap:** `13.2%`
- **Own Field Phone Set (`ml/data/own_field/`):** `pending_team_collection` (0 images). Follow `scripts/collect_field_data.md` to drop 200–300+ local Maharashtra/Gujarat farm photos and re-run `python ml/eval.py`.

## 2. CPU Inference Latency & Model Size

- **FP32 ONNX (`classifier.onnx`):** 16.95 MB | mean 19.43 ms | p50 19.05 ms | p95 25.94 ms
- **INT8 ONNX (`classifier_int8.onnx`):** 4.45 MB | mean 113.89 ms | p50 112.75 ms | p95 146.74 ms

## 3. Severity Lesion-Area Proxy Audit

- Evaluated on **36** held-out images: healthy-vs-lesion directional agreement = **86.1%** (see `ml/reports/severity_audit.json`). Labelled in UI as *"estimate from this photo"*.

## 4. Most Confused Pairs (External Field Test)

| True Class | Predicted Class | Count | Agronomic Explanation |
| --- | --- | ---: | --- |
| `not_a_leaf_or_unclear` | `tomato__healthy` | 12 | Visual lesion colour/background overlap in field conditions. |
| `tomato__bacterial_spot` | `tomato__septoria_leaf_spot` | 12 | Visual lesion colour/background overlap in field conditions. |
| `tomato__late_blight` | `potato__late_blight` | 12 | Visual lesion colour/background overlap in field conditions. |
| `maize__gray_leaf_spot` | `maize__northern_leaf_blight` | 7 | Both produce elongated tan-grey leaf lesions between veins; width and margin straightness separate them. |
| `maize__northern_leaf_blight` | `maize__gray_leaf_spot` | 7 | Both produce elongated tan-grey leaf lesions between veins; width and margin straightness separate them. |
| `not_a_leaf_or_unclear` | `tomato__septoria_leaf_spot` | 7 | Visual lesion colour/background overlap in field conditions. |
| `tomato__septoria_leaf_spot` | `tomato__bacterial_spot` | 7 | Visual lesion colour/background overlap in field conditions. |
| `not_a_leaf_or_unclear` | `potato__early_blight` | 6 | Visual lesion colour/background overlap in field conditions. |
| `not_a_leaf_or_unclear` | `tomato__late_blight` | 6 | Visual lesion colour/background overlap in field conditions. |
| `tomato__early_blight` | `potato__early_blight` | 6 | Visual lesion colour/background overlap in field conditions. |

## 5. Known Failure Cases (Field Test Sample)

| Image | True | Predicted | Confidence | Source |
| --- | --- | --- | ---: | --- |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\159_71.jpg` | `chilli__bacterial_spot` | `tomato__early_blight` | 0.467 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\233_109.jpg` | `chilli__bacterial_spot` | `tomato__septoria_leaf_spot` | 0.487 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\32_23.jpg` | `chilli__bacterial_spot` | `tomato__septoria_leaf_spot` | 0.648 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\58_35.jpg` | `chilli__bacterial_spot` | `tomato__septoria_leaf_spot` | 0.471 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\71_41.jpg` | `chilli__bacterial_spot` | `tomato__septoria_leaf_spot` | 0.488 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf\237_113.jpg` | `chilli__healthy` | `not_a_leaf_or_unclear` | 0.413 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf\254_124.jpg` | `chilli__healthy` | `not_a_leaf_or_unclear` | 0.618 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf\319_154.jpg` | `chilli__healthy` | `chilli__bacterial_spot` | 0.421 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf\407_205.jpg` | `chilli__healthy` | `groundnut__healthy` | 0.251 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf\85_44.jpg` | `chilli__healthy` | `chilli__bacterial_spot` | 0.969 | plantdoc |

## 6. 20-Image Sample Predictions

| Split | Image | True | Predicted | Conf | Correct |
| --- | --- | --- | --- | ---: | :---: |
| field_test | `ml\data\raw\sugarcane_mendeley\Diseases\YellowLeaf\image124.JPG` | `sugarcane__yellow_leaf` | `sugarcane__yellow_leaf` | 0.989 | YES |
| field_test | `ml\data\raw\cotton_original\Cotton_Original_Dataset\Verticillium Wilt\verticillium_(208).png` | `cotton__wilt` | `cotton__wilt` | 0.852 | YES |
| field_test | `ml\data\raw\plantdoc\test\Strawberry leaf\109_52.jpg` | `not_a_leaf_or_unclear` | `not_a_leaf_or_unclear` | 0.528 | YES |
| field_test | `ml\data\raw\groundnut_agml\HEALTHY\000587.jpg` | `groundnut__healthy` | `groundnut__healthy` | 0.970 | YES |
| field_test | `ml\data\raw\groundnut_agml\RUST\001115.jpg` | `groundnut__rust` | `groundnut__rust` | 0.916 | YES |
| field_test | `ml\data\raw\plantdoc\train\Corn leaf blight\6308_1746.jpg` | `maize__northern_leaf_blight` | `maize__northern_leaf_blight` | 0.977 | YES |
| field_test | `ml\data\raw\sugarcane_mendeley\Diseases\BrownRust\image388.JPG` | `sugarcane__rust` | `sugarcane__rust` | 0.980 | YES |
| field_test | `ml\data\raw\plantdoc\test\Squash Powdery mildew leaf\10_10.jpg` | `not_a_leaf_or_unclear` | `not_a_leaf_or_unclear` | 0.976 | YES |
| field_test | `ml\data\raw\sugarcane_mendeley\Diseases\BrownRust\image227.JPG` | `sugarcane__rust` | `sugarcane__rust` | 0.833 | YES |
| field_test | `ml\data\raw\plantdoc\test\Soyabean leaf\152_69.jpg` | `not_a_leaf_or_unclear` | `not_a_leaf_or_unclear` | 0.999 | YES |
| lab_test | `ml\data\raw\plantvillage\Tomato___Tomato_Yellow_Leaf_Curl_Virus\037842.jpg` | `tomato__yellow_leaf_curl_virus` | `tomato__yellow_leaf_curl_virus` | 0.986 | YES |
| lab_test | `ml\data\raw\plantvillage\Tomato___Bacterial_spot\029005.jpg` | `tomato__bacterial_spot` | `tomato__bacterial_spot` | 0.523 | YES |
| lab_test | `ml\data\raw\plantvillage\Potato___healthy\021815.jpg` | `potato__healthy` | `potato__healthy` | 0.964 | YES |
| lab_test | `ml\data\raw\plantvillage\Grape___Leaf_blight_(Isariopsis_Leaf_Spot)\010561.jpg` | `grape__leaf_blight` | `grape__leaf_blight` | 0.999 | YES |
| lab_test | `ml\data\raw\plantvillage\Tomato___Septoria_leaf_spot\033804.jpg` | `tomato__septoria_leaf_spot` | `tomato__septoria_leaf_spot` | 0.964 | YES |
| lab_test | `ml\data\raw\plantvillage\Corn_(maize)___Northern_Leaf_Blight\006802.jpg` | `maize__northern_leaf_blight` | `maize__gray_leaf_spot` | 0.989 | NO |
| lab_test | `ml\data\raw\plantvillage\Potato___Late_blight\021015.jpg` | `potato__late_blight` | `potato__late_blight` | 0.983 | YES |
| lab_test | `ml\data\raw\plantvillage\Potato___Early_blight\020196.jpg` | `potato__early_blight` | `potato__early_blight` | 0.854 | YES |
| lab_test | `ml\data\raw\plantvillage\Pepper,_bell___Bacterial_spot\018251.jpg` | `chilli__bacterial_spot` | `chilli__bacterial_spot` | 0.996 | YES |
| lab_test | `ml\data\raw\plantvillage\Pepper,_bell___Bacterial_spot\018142.jpg` | `chilli__bacterial_spot` | `chilli__bacterial_spot` | 0.978 | YES |

## 7. Artifacts Generated
- `ml/reports/metrics.json`
- `ml/reports/thresholds.json`
- `ml/reports/confusion_matrix_lab.png`
- `ml/reports/confusion_matrix_field.png`
- `ml/reports/reliability_diagram.png`
- `ml/reports/selective_prediction.png`
- `ml/reports/severity_audit.json`
- `ml/reports/sample_predictions.json`
