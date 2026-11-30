# Extra calibration terms, held out

Each variant fitted on the fit part and scored on unseen nights (see backtest/calibration_terms.py). Δ = log loss minus the base's (negative is better); ranges are 95% from resampling whole nights. 4★ is approximate and small: read its won − price range, not just the mean.

## Superbet 2026/27

fit 2026-10-20…2026-11-16 (38105 lines), held out 2026-11-17…2026-11-29 (17210 lines); market log loss 0.6849

| variant | coefficients | held-out log loss | Δ vs base | Δ low | Δ high | 4★ lines | 4★ won % | 4★ price % | 4★ won − price | won − price low | won − price high | 4★ after tax % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base a,b | a=+1.214 b=+0.194 | 0.6843 | 0 | 0 | 0 | 91 | 61.54 | 58.14 | 3.401 | -7.005 | 13.08 | -14.36 |
| +over | a=+1.194 b=+0.150 over=-0.070 | 0.6843 | 0.0001 | -0.0006 | 0.0008 | 90 | 64.44 | 58.1 | 6.347 | -2.412 | 13.63 | -10.11 |
| +small | a=+1.216 b=+0.186 small=-0.048 | 0.6841 | -0.0002 | -0.0004 | 0.0001 | 91 | 64.84 | 59.21 | 5.621 | -2.892 | 13.04 | -11.18 |
| +over+small | a=+1.191 b=+0.151 over=-0.076 small=+0.026 | 0.6844 | 0.0001 | -0.0005 | 0.0009 | 89 | 59.55 | 56.02 | 3.526 | -5.54 | 12.04 | -14.27 |
| +b_main | a=+1.211 b=+0.258 b_main=-0.221 | 0.6843 | 0.0001 | -0.0001 | 0.0003 | 91 | 60.44 | 56.75 | 3.69 | -5.766 | 13.18 | -13.69 |
| +all | a=+1.187 b=+0.219 over=-0.078 small=+0.032 b_main=-0.236 | 0.6845 | 0.0002 | -0.0006 | 0.0012 | 91 | 61.54 | 55.26 | 6.278 | -4.31 | 17.79 | -9.505 |

## Unibet 2022/23

fit 2022-11-09…2023-01-31 (15568 lines), held out 2023-02-01…2023-05-08 (13763 lines); market log loss 0.6895

| variant | coefficients | held-out log loss | Δ vs base | Δ low | Δ high | 4★ lines | 4★ won % | 4★ price % | 4★ won − price | won − price low | won − price high | 4★ after tax % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base a,b | a=+1.130 b=+0.072 | 0.6893 | 0 | 0 | 0 | 269 | 59.48 | 55.9 | 3.579 | -1.569 | 8.681 | -12.24 |
| +over | a=+1.121 b=+0.057 over=-0.016 | 0.6889 | -0.0003 | -0.0005 | -0.0002 | 277 | 60.29 | 56.61 | 3.68 | -1.932 | 8.831 | -11.85 |
| +small | a=+1.128 b=+0.076 small=+0.082 | 0.6896 | 0.0003 | 0.0002 | 0.0005 | 303 | 48.84 | 55.47 | -6.627 | -11.16 | -2.167 | -27.62 |
| +over+small | a=+1.112 b=+0.053 over=-0.025 small=+0.106 | 0.6892 | -0.0001 | -0.0004 | 0.0001 | 307 | 50.49 | 56.03 | -5.541 | -10.33 | -0.6959 | -25.54 |
| +b_main | a=+1.127 b=+0.196 b_main=-0.235 | 0.6894 | 0.0002 | -0.0001 | 0.0005 | 302 | 54.64 | 51.54 | 3.092 | -1.984 | 8.325 | -12.41 |
| +all | a=+1.106 b=+0.187 over=-0.029 small=+0.117 b_main=-0.259 | 0.6894 | 0.0001 | -0.0004 | 0.0006 | 292 | 51.71 | 51 | 0.7114 | -4.792 | 5.987 | -14.99 |

## Verdict (Superbet held-out nights)

| variant | (a) log loss | (b) 4★ won − price | adopt |
|---|---|---|---|
| +over | fail | pass | no |
| +small | fail | pass | no |
| +over+small | fail | pass | no |
| +b_main | fail | pass | no |
| +all | fail | pass | no |

The live calibration is changed by hand only (calibrate.FITTED and features), never by this report.
