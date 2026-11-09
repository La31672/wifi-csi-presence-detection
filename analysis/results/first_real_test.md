# Results: my recordings (data/raw/2026-11-09_*.csv)

6 sessions, 468 windows of 1.5 s (234 empty, 234 person). Leave-one-session-out: every session is tested by a model that never saw it.

## Overall

|                                  |   accuracy |    f1 |   detection_rate |   false_alarm_rate |
|:---------------------------------|-----------:|------:|-----------------:|-------------------:|
| Threshold baseline               |      0.756 | 0.762 |            0.782 |              0.269 |
| Random Forest                    |      0.662 | 0.689 |            0.748 |              0.423 |
| SVM                              |      0.519 | 0.599 |            0.718 |              0.679 |
| Random Forest + 2-of-3 smoothing |      0.660 | 0.683 |            0.731 |              0.410 |

## Accuracy per held-out session

|                      |   Threshold baseline |   Random Forest |   SVM |   Random Forest + 2-of-3 smoothing |
|:---------------------|---------------------:|----------------:|------:|-----------------------------------:|
| 2026-11-09_empty_02  |                0.782 |           0.744 | 0.000 |                              0.756 |
| 2026-11-09_empty_03  |                1.000 |           0.000 | 0.000 |                              0.013 |
| 2026-11-09_empty_04  |                0.410 |           0.987 | 0.962 |                              1.000 |
| 2026-11-09_person_01 |                0.577 |           0.808 | 0.808 |                              0.795 |
| 2026-11-09_person_02 |                0.769 |           1.000 | 1.000 |                              0.987 |
| 2026-11-09_person_03 |                1.000 |           0.436 | 0.346 |                              0.410 |

## Random Forest feature importance

|                                   |   importance |
|:----------------------------------|-------------:|
| 1a:00:00:00:00:00__rssi_std       |        0.264 |
| 1a:00:00:00:00:00__band_power     |        0.252 |
| 1a:00:00:00:00:00__rssi_delta     |        0.146 |
| 1a:00:00:00:00:00__var_ratio_mean |        0.113 |
| 1a:00:00:00:00:00__var_ratio_p90  |        0.070 |
| 1a:00:00:00:00:00__diff_ratio     |        0.062 |
| 1a:00:00:00:00:00__profile_dist   |        0.056 |
| 1a:00:00:00:00:00__var_ratio_max  |        0.037 |
