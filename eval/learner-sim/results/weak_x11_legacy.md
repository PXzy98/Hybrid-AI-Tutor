# X11: weak evidence with the course model (simulated students, the fictional medical topics of the first E2)

100 students × 40 interactions per topic, seed 2026; a day is 5 interactions. MAE and band accuracy against the true mastery; per-student paired difference against `course` with a 95% interval.

## asthma

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.257 | +0.000 (± 0.000) | 41.6% | 0.523 |
| course+weak, before X11 | 0.241 | -0.016 (± 0.010) | 43.4% | 0.526 |
| course+weak | 0.242 | -0.014 (± 0.010) | 43.0% | 0.523 |
| course+weak+cap | 0.246 | -0.011 (± 0.009) | 42.0% | 0.518 |
| bkt | 0.271 | +0.015 (± 0.005) | 39.9% | 0.523 |
| bkt+weak | 0.253 | -0.004 (± 0.010) | 41.7% | 0.526 |

## high_blood_pressure

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.248 | +0.000 (± 0.000) | 44.2% | 0.531 |
| course+weak, before X11 | 0.233 | -0.016 (± 0.011) | 48.3% | 0.516 |
| course+weak | 0.229 | -0.019 (± 0.010) | 48.8% | 0.502 |
| course+weak+cap | 0.234 | -0.014 (± 0.010) | 48.2% | 0.501 |
| bkt | 0.257 | +0.009 (± 0.004) | 43.7% | 0.526 |
| bkt+weak | 0.234 | -0.015 (± 0.011) | 47.8% | 0.507 |

## migraine

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.254 | +0.000 (± 0.000) | 42.6% | 0.524 |
| course+weak, before X11 | 0.237 | -0.017 (± 0.010) | 44.5% | 0.519 |
| course+weak | 0.239 | -0.015 (± 0.010) | 44.4% | 0.515 |
| course+weak+cap | 0.241 | -0.013 (± 0.009) | 43.9% | 0.510 |
| bkt | 0.270 | +0.017 (± 0.004) | 40.3% | 0.525 |
| bkt+weak | 0.252 | -0.001 (± 0.010) | 42.4% | 0.519 |

## pneumonia

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.253 | +0.000 (± 0.000) | 42.2% | 0.522 |
| course+weak, before X11 | 0.236 | -0.017 (± 0.010) | 44.5% | 0.518 |
| course+weak | 0.238 | -0.015 (± 0.009) | 43.9% | 0.522 |
| course+weak+cap | 0.240 | -0.013 (± 0.009) | 43.7% | 0.517 |
| bkt | 0.269 | +0.016 (± 0.004) | 40.6% | 0.521 |
| bkt+weak | 0.253 | +0.000 (± 0.010) | 41.5% | 0.520 |

## type2_diabetes

| Config | MAE | Δ MAE vs course (95% CI) | Band accuracy | AUC |
|---|---|---|---|---|
| course | 0.257 | +0.000 (± 0.000) | 41.6% | 0.523 |
| course+weak, before X11 | 0.241 | -0.016 (± 0.010) | 43.4% | 0.526 |
| course+weak | 0.242 | -0.014 (± 0.010) | 43.0% | 0.523 |
| course+weak+cap | 0.246 | -0.011 (± 0.009) | 42.0% | 0.518 |
| bkt | 0.271 | +0.015 (± 0.005) | 39.9% | 0.523 |
| bkt+weak | 0.253 | -0.004 (± 0.010) | 41.7% | 0.526 |

