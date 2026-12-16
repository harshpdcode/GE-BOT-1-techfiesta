# KhetRaksha Phase 1 Model Evaluation Report

- **Generated:** 2026-12-16T13:09:08.617742+00:00
- **Architecture:** `mobilenetv3_large_100` (30 classes across 8 trained crops + `not_a_leaf_or_unclear`)
- **Trained crops:** `chilli`, `cotton`, `grape`, `groundnut`, `maize`, `potato`, `sugarcane`, `tomato`
- **Temperature Scaling:** `T = 0.906`

## 1. Lab-Style vs External Field Accuracy (Honest Domain Gap)

| Split | Samples | Top-1 Acc | Crop-Aware Top-1 | Top-3 Acc | Macro F1 | ECE (Before -> After) | Accepted Acc @ Threshold | Abstain Rate |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Lab-style test (PlantVillage held-out) | 746 | 87.5% | 88.7% | 97.2% | 0.7506 | 0.0565 -> 0.0394 | 94.5% | 29.6% |
| External field test (PlantDoc test + Cotton/Groundnut/Sugarcane field) | 926 | 78.3% | 83.4% | 92.9% | 0.6527 | 0.0290 -> 0.0378 | 94.7% | 34.3% |

- **Lab-vs-Field Top-1 Gap:** `9.2%`
- **Own Field Phone Set (`ml/data/own_field/`):** `pending_team_collection` (0 images). Follow `scripts/collect_field_data.md` to drop 200–300+ local Maharashtra/Gujarat farm photos and re-run `python ml/eval.py`.

## 2. CPU Inference Latency & Model Size

- **FP32 ONNX (`classifier.onnx`):** 16.95 MB | mean 15.73 ms | p50 15.69 ms | p95 21.13 ms
- **INT8 ONNX (`classifier_int8.onnx`):** 4.45 MB | mean 80.04 ms | p50 79.6 ms | p95 87.31 ms

## 3. Severity Lesion-Area Proxy Audit

- Evaluated on **36** held-out images: healthy-vs-lesion directional agreement = **86.1%** (see `ml/reports/severity_audit.json`). Labelled in UI as *"estimate from this photo"*.

## 4. Most Confused Pairs (External Field Test)

| True Class | Predicted Class | Count | Agronomic Explanation |
| --- | --- | ---: | --- |
| `tomato__septoria_leaf_spot` | `tomato__bacterial_spot` | 10 | Visual lesion colour/background overlap in field conditions. |
| `maize__gray_leaf_spot` | `maize__northern_leaf_blight` | 9 | Both produce elongated tan-grey leaf lesions between veins; width and margin straightness separate them. |
| `cotton__bacterial_blight` | `cotton__wilt` | 8 | Visual lesion colour/background overlap in field conditions. |
| `tomato__bacterial_spot` | `tomato__septoria_leaf_spot` | 8 | Visual lesion colour/background overlap in field conditions. |
| `tomato__early_blight` | `tomato__bacterial_spot` | 7 | Visual lesion colour/background overlap in field conditions. |
| `potato__early_blight` | `potato__late_blight` | 6 | Co-occurring foliar blights; field lighting/shadows can obscure concentric rings vs water-soaked borders. |
| `potato__late_blight` | `tomato__late_blight` | 6 | Visual lesion colour/background overlap in field conditions. |
| `groundnut__tikka_leaf_spot` | `groundnut__healthy` | 5 | Visual lesion colour/background overlap in field conditions. |
| `maize__northern_leaf_blight` | `maize__common_rust` | 5 | Visual lesion colour/background overlap in field conditions. |
| `maize__northern_leaf_blight` | `maize__gray_leaf_spot` | 5 | Both produce elongated tan-grey leaf lesions between veins; width and margin straightness separate them. |

## 5. Known Failure Cases (Field Test Sample)

| Image | True | Predicted | Confidence | Source |
| --- | --- | --- | ---: | --- |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\159_71.jpg` | `chilli__bacterial_spot` | `tomato__bacterial_spot` | 0.257 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\233_109.jpg` | `chilli__bacterial_spot` | `tomato__septoria_leaf_spot` | 0.957 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\28_21.jpg` | `chilli__bacterial_spot` | `tomato__early_blight` | 0.488 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\298_142.jpg` | `chilli__bacterial_spot` | `chilli__healthy` | 0.222 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\32_23.jpg` | `chilli__bacterial_spot` | `tomato__septoria_leaf_spot` | 0.388 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\58_35.jpg` | `chilli__bacterial_spot` | `tomato__bacterial_spot` | 0.370 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf spot\71_41.jpg` | `chilli__bacterial_spot` | `tomato__bacterial_spot` | 0.426 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf\237_113.jpg` | `chilli__healthy` | `cotton__wilt` | 0.221 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf\319_154.jpg` | `chilli__healthy` | `grape__healthy` | 0.174 | plantdoc |
| `ml\data\raw\plantdoc\test\Bell_pepper leaf\407_205.jpg` | `chilli__healthy` | `groundnut__healthy` | 0.485 | plantdoc |

## 6. 20-Image Sample Predictions

| Split | Image | True | Predicted | Conf | Correct |
| --- | --- | --- | --- | ---: | :---: |
| field_test | `ml\data\raw\plantdoc\test\Corn leaf blight\355_170.jpg` | `maize__northern_leaf_blight` | `maize__northern_leaf_blight` | 0.499 | YES |
| field_test | `ml\data\raw\groundnut_agml\LEAF SPOT\001372.jpg` | `groundnut__tikka_leaf_spot` | `groundnut__tikka_leaf_spot` | 0.999 | YES |
| field_test | `ml\data\raw\plantdoc\train\Corn Gray leaf spot\374_97.jpg` | `maize__gray_leaf_spot` | `sugarcane__rust` | 0.376 | NO |
| field_test | `ml\data\raw\sugarcane_mendeley\Diseases\BrownRust\image45.JPG` | `sugarcane__rust` | `sugarcane__rust` | 1.000 | YES |
| field_test | `ml\data\raw\plantdoc\train\Tomato Early blight leaf\2548_668.jpg` | `tomato__early_blight` | `potato__early_blight` | 0.676 | NO |
| field_test | `ml\data\raw\plantdoc\train\Tomato leaf bacterial spot\8167_2256.jpg` | `tomato__bacterial_spot` | `potato__late_blight` | 0.462 | NO |
| field_test | `ml\data\raw\plantdoc\train\grape leaf black rot\2106_560.jpg` | `grape__black_rot` | `grape__black_rot` | 0.997 | YES |
| field_test | `ml\data\raw\cotton_cosev\CoSev\healthy\healthy (61).png` | `cotton__healthy` | `cotton__healthy` | 0.960 | YES |
| field_test | `ml\data\raw\cotton_original\Cotton_Original_Dataset\Healthy Leaf\healthy_(86).png` | `cotton__healthy` | `cotton__healthy` | 0.996 | YES |
| field_test | `ml\data\raw\sugarcane_mendeley\Healthy Leaves\image417.JPG` | `sugarcane__healthy` | `sugarcane__healthy` | 0.495 | YES |
| lab_test | `ml\data\raw\plantvillage\Tomato___Tomato_Yellow_Leaf_Curl_Virus\037842.jpg` | `tomato__yellow_leaf_curl_virus` | `tomato__yellow_leaf_curl_virus` | 0.996 | YES |
| lab_test | `ml\data\raw\plantvillage\Tomato___Bacterial_spot\029005.jpg` | `tomato__bacterial_spot` | `tomato__bacterial_spot` | 0.294 | YES |
| lab_test | `ml\data\raw\plantvillage\Potato___healthy\021815.jpg` | `potato__healthy` | `potato__healthy` | 0.974 | YES |
| lab_test | `ml\data\raw\plantvillage\Grape___Leaf_blight_(Isariopsis_Leaf_Spot)\010561.jpg` | `grape__leaf_blight` | `grape__leaf_blight` | 0.999 | YES |
| lab_test | `ml\data\raw\plantvillage\Tomato___Septoria_leaf_spot\033804.jpg` | `tomato__septoria_leaf_spot` | `tomato__septoria_leaf_spot` | 0.944 | YES |
| lab_test | `ml\data\raw\plantvillage\Corn_(maize)___Northern_Leaf_Blight\006802.jpg` | `maize__northern_leaf_blight` | `maize__gray_leaf_spot` | 0.888 | NO |
| lab_test | `ml\data\raw\plantvillage\Potato___Late_blight\021015.jpg` | `potato__late_blight` | `potato__late_blight` | 0.923 | YES |
| lab_test | `ml\data\raw\plantvillage\Potato___Early_blight\020196.jpg` | `potato__early_blight` | `tomato__bacterial_spot` | 0.390 | NO |
| lab_test | `ml\data\raw\plantvillage\Pepper,_bell___Bacterial_spot\018251.jpg` | `chilli__bacterial_spot` | `chilli__bacterial_spot` | 0.996 | YES |
| lab_test | `ml\data\raw\plantvillage\Pepper,_bell___Bacterial_spot\018142.jpg` | `chilli__bacterial_spot` | `chilli__bacterial_spot` | 0.998 | YES |

## 7. Artifacts Generated
- `ml/reports/metrics.json`
- `ml/reports/thresholds.json`
- `ml/reports/confusion_matrix_lab.png`
- `ml/reports/confusion_matrix_field.png`
- `ml/reports/reliability_diagram.png`
- `ml/reports/selective_prediction.png`
- `ml/reports/severity_audit.json`
- `ml/reports/sample_predictions.json`
