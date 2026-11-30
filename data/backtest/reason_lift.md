# Context reasons against the props model on unseen lines

*vs model* = the log loss with the feature minus without it, per line side (below 0 = the feature helped), with the range from resampling whole nights (99% in the evaluation, else 95%); *beta* = its weight fitted on the earlier lines (positive = more of it, more Over). See backtest/reason_lift.py.

## Superbet: evaluation (fit up to 2026-11-30, scored after it, 99%) decides

| feature | lines | nights |
|---|---|---|
| hits_l10 | 0 | 0 |
| minutes | 0 | 0 |
| venue | 0 | 0 |
| rest | 0 | 0 |
| vs_opp | 0 | 0 |
| volume | 0 | 0 |
| line_record | 0 | 0 |
| role | 0 | 0 |
| blowout | 0 | 0 |

## Superbet: recognition (nights up to 2026-11-30, 95%) describes

| feature | lines | nights | beta | vs model | range low | range high |
|---|---|---|---|---|---|---|
| hits_l10 | 16813 | 12 | 0.1081 | 0.0004 | -0.0000 | 0.0008 |
| minutes | 16692 | 12 | -0.1216 | -0.0005 | -0.0011 | 0.0003 |
| venue | 16702 | 12 | -0.0468 | -0.0000 | -0.0002 | 0.0002 |
| rest | 16813 | 12 | 0.0164 | -0.0000 | -0.0002 | 0.0001 |
| vs_opp | 1573 | 7 | 0.0370 | -0.0001 | -0.0007 | 0.0004 |
| volume | 4804 | 12 | -0.2371 | -0.0005 | -0.0020 | 0.0010 |
| line_record | 15977 | 12 | -0.0325 | -0.0001 | -0.0002 | 0.0001 |
| role | 16781 | 12 | -0.1068 | 0.0001 | -0.0005 | 0.0005 |
| blowout | 16781 | 12 | 0.0121 | 0.0008 | 0.0001 | 0.0015 |

## Unibet 2022/23 (95%): information only

| feature | lines | nights | beta | vs model | range low | range high |
|---|---|---|---|---|---|---|
| hits_l10 | 13763 | 77 | -0.0838 | 0.0000 | -0.0002 | 0.0003 |
| minutes | 13392 | 77 | -0.0744 | -0.0003 | -0.0006 | -0.0000 |
| venue | 13763 | 77 | 0.0320 | -0.0000 | -0.0000 | 0.0000 |
| rest | 13763 | 77 | -0.0231 | 0.0002 | 0.0000 | 0.0005 |
| vs_opp | 7003 | 75 | -0.0061 | 0.0000 | -0.0000 | 0.0001 |
| volume | 8213 | 77 | -0.1654 | 0.0001 | -0.0003 | 0.0004 |
| line_record | 13354 | 77 | -0.0429 | 0.0000 | -0.0001 | 0.0002 |
| role | 0 | 0 | – | – | – | – |
| blowout | 0 | 0 | – | – | – | – |

## Verdicts (what the panel shows)

| feature | status | why |
|---|---|---|
| hits_l10 | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
| minutes | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
| venue | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
| rest | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
| vs_opp | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
| volume | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
| line_record | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
| role | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
| blowout | wait | 0 of the 10 Superbet nights after 2026-11-30 a verdict needs |
