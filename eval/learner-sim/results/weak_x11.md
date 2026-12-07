# X11: weak evidence with the course model (simulated students, modules of the open course packs, content drafted by the local model)

200 students × 40 interactions per topic, seed 2026; a day is 5 interactions. MAE and band accuracy against the true mastery; per-student paired difference against `course` with a 95% interval.

## harvard_cs50x/1 (computer_science, 9 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.226 | +0.000 (± 0.000) | 51.2% | 0.530 |
| course+weak, before X11 | 0.209 | -0.016 (± 0.005) | 54.4% | 0.524 |
| course+weak | 0.209 | -0.017 (± 0.005) | 54.2% | 0.528 |
| course+weak+cap | 0.213 | -0.013 (± 0.006) | 53.7% | 0.528 |
| bkt | 0.230 | +0.004 (± 0.004) | 48.4% | 0.519 |
| bkt+weak | 0.211 | -0.015 (± 0.006) | 52.8% | 0.517 |

## harvard_cs50x/2 (computer_science, 2 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.256 | +0.000 (± 0.000) | 47.4% | 0.558 |
| course+weak, before X11 | 0.247 | -0.008 (± 0.007) | 48.1% | 0.568 |
| course+weak | 0.247 | -0.009 (± 0.007) | 48.4% | 0.568 |
| course+weak+cap | 0.245 | -0.011 (± 0.007) | 48.7% | 0.569 |
| bkt | 0.270 | +0.014 (± 0.003) | 45.9% | 0.560 |
| bkt+weak | 0.258 | +0.002 (± 0.007) | 47.2% | 0.568 |

## mit_6_002_circuits/1 (ece, 6 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.268 | +0.000 (± 0.000) | 38.5% | 0.529 |
| course+weak, before X11 | 0.248 | -0.020 (± 0.007) | 42.2% | 0.531 |
| course+weak | 0.248 | -0.020 (± 0.007) | 41.9% | 0.531 |
| course+weak+cap | 0.253 | -0.015 (± 0.007) | 41.0% | 0.524 |
| bkt | 0.271 | +0.004 (± 0.004) | 37.4% | 0.521 |
| bkt+weak | 0.254 | -0.013 (± 0.007) | 39.9% | 0.516 |

## mit_6_002_circuits/2 (ece, 4 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.274 | +0.000 (± 0.000) | 36.6% | 0.539 |
| course+weak, before X11 | 0.253 | -0.021 (± 0.008) | 39.1% | 0.537 |
| course+weak | 0.254 | -0.020 (± 0.008) | 39.0% | 0.542 |
| course+weak+cap | 0.257 | -0.017 (± 0.008) | 38.3% | 0.538 |
| bkt | 0.285 | +0.011 (± 0.004) | 34.5% | 0.539 |
| bkt+weak | 0.268 | -0.006 (± 0.008) | 36.7% | 0.538 |

## mit_6_006_algorithms/1 (computer_science, 2 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.256 | +0.000 (± 0.000) | 47.4% | 0.558 |
| course+weak, before X11 | 0.247 | -0.008 (± 0.007) | 48.1% | 0.568 |
| course+weak | 0.247 | -0.009 (± 0.007) | 48.4% | 0.568 |
| course+weak+cap | 0.245 | -0.011 (± 0.007) | 48.7% | 0.569 |
| bkt | 0.270 | +0.014 (± 0.003) | 45.9% | 0.560 |
| bkt+weak | 0.258 | +0.002 (± 0.007) | 47.2% | 0.568 |

## mit_6_006_algorithms/2 (computer_science, 4 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.283 | +0.000 (± 0.000) | 34.4% | 0.537 |
| course+weak, before X11 | 0.268 | -0.015 (± 0.008) | 36.5% | 0.540 |
| course+weak | 0.265 | -0.018 (± 0.009) | 37.0% | 0.542 |
| course+weak+cap | 0.267 | -0.016 (± 0.008) | 36.3% | 0.533 |
| bkt | 0.290 | +0.007 (± 0.004) | 33.6% | 0.540 |
| bkt+weak | 0.274 | -0.008 (± 0.009) | 35.0% | 0.536 |

## mit_7_016_intro_biology/1 (life_science, 7 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.247 | +0.000 (± 0.000) | 46.9% | 0.527 |
| course+weak, before X11 | 0.229 | -0.017 (± 0.007) | 50.1% | 0.534 |
| course+weak | 0.229 | -0.017 (± 0.007) | 50.1% | 0.531 |
| course+weak+cap | 0.232 | -0.015 (± 0.007) | 49.7% | 0.534 |
| bkt | 0.248 | +0.001 (± 0.004) | 46.5% | 0.531 |
| bkt+weak | 0.229 | -0.018 (± 0.007) | 49.9% | 0.529 |

## mit_7_016_intro_biology/2 (life_science, 9 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.231 | +0.000 (± 0.000) | 49.4% | 0.528 |
| course+weak, before X11 | 0.214 | -0.017 (± 0.005) | 52.1% | 0.526 |
| course+weak | 0.215 | -0.016 (± 0.005) | 52.1% | 0.529 |
| course+weak+cap | 0.216 | -0.015 (± 0.005) | 51.8% | 0.527 |
| bkt | 0.231 | +0.001 (± 0.004) | 46.2% | 0.525 |
| bkt+weak | 0.218 | -0.013 (± 0.006) | 48.8% | 0.518 |

## mit_7_03_genetics/1 (life_science, 7 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.249 | +0.000 (± 0.000) | 46.6% | 0.536 |
| course+weak, before X11 | 0.231 | -0.019 (± 0.007) | 50.1% | 0.535 |
| course+weak | 0.231 | -0.018 (± 0.007) | 50.4% | 0.531 |
| course+weak+cap | 0.235 | -0.014 (± 0.007) | 49.2% | 0.533 |
| bkt | 0.251 | +0.001 (± 0.004) | 45.5% | 0.523 |
| bkt+weak | 0.234 | -0.015 (± 0.007) | 48.6% | 0.524 |

## mit_7_03_genetics/2 (life_science, 7 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.252 | +0.000 (± 0.000) | 42.3% | 0.529 |
| course+weak, before X11 | 0.238 | -0.014 (± 0.006) | 44.5% | 0.523 |
| course+weak | 0.238 | -0.014 (± 0.006) | 44.6% | 0.521 |
| course+weak+cap | 0.241 | -0.011 (± 0.006) | 43.7% | 0.515 |
| bkt | 0.255 | +0.003 (± 0.004) | 39.8% | 0.524 |
| bkt+weak | 0.238 | -0.014 (± 0.006) | 43.3% | 0.513 |

## mit_hst035_pathology/1 (medical_science, 3 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.271 | +0.000 (± 0.000) | 37.1% | 0.547 |
| course+weak, before X11 | 0.252 | -0.019 (± 0.008) | 39.5% | 0.543 |
| course+weak | 0.251 | -0.020 (± 0.008) | 39.7% | 0.540 |
| course+weak+cap | 0.253 | -0.018 (± 0.007) | 39.7% | 0.543 |
| bkt | 0.293 | +0.022 (± 0.003) | 34.4% | 0.545 |
| bkt+weak | 0.272 | +0.001 (± 0.008) | 36.9% | 0.538 |

## mit_hst035_pathology/2 (medical_science, 3 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.270 | +0.000 (± 0.000) | 37.7% | 0.547 |
| course+weak, before X11 | 0.250 | -0.019 (± 0.008) | 40.3% | 0.544 |
| course+weak | 0.250 | -0.020 (± 0.008) | 40.5% | 0.541 |
| course+weak+cap | 0.252 | -0.018 (± 0.007) | 40.4% | 0.545 |
| bkt | 0.292 | +0.022 (± 0.003) | 34.7% | 0.545 |
| bkt+weak | 0.270 | +0.001 (± 0.008) | 37.5% | 0.539 |

## mit_hst151_pharmacology/1 (medical_science, 11 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.212 | +0.000 (± 0.000) | 57.0% | 0.533 |
| course+weak, before X11 | 0.199 | -0.012 (± 0.005) | 59.1% | 0.536 |
| course+weak | 0.198 | -0.014 (± 0.005) | 59.2% | 0.530 |
| course+weak+cap | 0.201 | -0.011 (± 0.005) | 58.5% | 0.535 |
| bkt | 0.213 | +0.001 (± 0.004) | 53.6% | 0.511 |
| bkt+weak | 0.197 | -0.015 (± 0.005) | 57.0% | 0.529 |

## mit_hst151_pharmacology/2 (medical_science, 3 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.285 | +0.000 (± 0.000) | 33.8% | 0.544 |
| course+weak, before X11 | 0.265 | -0.020 (± 0.007) | 37.2% | 0.532 |
| course+weak | 0.267 | -0.018 (± 0.008) | 37.5% | 0.530 |
| course+weak+cap | 0.268 | -0.017 (± 0.008) | 37.0% | 0.532 |
| bkt | 0.292 | +0.008 (± 0.003) | 32.8% | 0.538 |
| bkt+weak | 0.276 | -0.008 (± 0.008) | 35.6% | 0.533 |

## mit_res_6_007_signals/1 (ece, 7 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.244 | +0.000 (± 0.000) | 46.4% | 0.529 |
| course+weak, before X11 | 0.230 | -0.014 (± 0.007) | 48.4% | 0.527 |
| course+weak | 0.233 | -0.012 (± 0.007) | 48.0% | 0.527 |
| course+weak+cap | 0.236 | -0.009 (± 0.007) | 47.7% | 0.524 |
| bkt | 0.251 | +0.006 (± 0.004) | 43.4% | 0.526 |
| bkt+weak | 0.237 | -0.008 (± 0.007) | 46.3% | 0.522 |

## mit_res_6_007_signals/2 (ece, 6 KCs)

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.258 | +0.000 (± 0.000) | 42.8% | 0.521 |
| course+weak, before X11 | 0.238 | -0.019 (± 0.007) | 46.2% | 0.520 |
| course+weak | 0.237 | -0.021 (± 0.007) | 46.6% | 0.518 |
| course+weak+cap | 0.240 | -0.018 (± 0.007) | 45.7% | 0.518 |
| bkt | 0.268 | +0.010 (± 0.004) | 40.3% | 0.526 |
| bkt+weak | 0.246 | -0.012 (± 0.007) | 44.5% | 0.521 |

