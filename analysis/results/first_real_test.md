# Results: my recordings (data/raw/2026-11-09_*.csv)

6 sessions, 390 windows of 1.5 s (195 empty, 195 person). Leave-one-session-out: every session is tested by a model that never saw it.

## Overall

|                                  |   accuracy |    f1 |   detection_rate |   false_alarm_rate |
|:---------------------------------|-----------:|------:|-----------------:|-------------------:|
| Threshold baseline               |      0.877 | 0.886 |            0.954 |              0.200 |
| Random Forest                    |      0.931 | 0.932 |            0.954 |              0.092 |
| SVM                              |      0.921 | 0.924 |            0.964 |              0.123 |
| Random Forest + 2-of-3 smoothing |      0.926 | 0.927 |            0.938 |              0.087 |

## Accuracy per held-out session

|                      |   Threshold baseline |   Random Forest |   SVM |   Random Forest + 2-of-3 smoothing |
|:---------------------|---------------------:|----------------:|------:|-----------------------------------:|
| 2026-11-09_empty_02  |                0.954 |           0.831 | 0.923 |                              0.831 |
| 2026-11-09_empty_03  |                1.000 |           0.892 | 0.708 |                              0.908 |
| 2026-11-09_empty_04  |                0.446 |           1.000 | 1.000 |                              1.000 |
| 2026-11-09_person_01 |                0.862 |           0.862 | 0.892 |                              0.846 |
| 2026-11-09_person_02 |                1.000 |           1.000 | 1.000 |                              0.985 |
| 2026-11-09_person_03 |                1.000 |           1.000 | 1.000 |                              0.985 |

## Random Forest feature importance

|                               |   importance |
|:------------------------------|-------------:|
| 1a:00:00:00:00:00__band_power |        0.337 |
| 1a:00:00:00:00:00__rssi_std   |        0.210 |
| 1a:00:00:00:00:00__std_mean   |        0.201 |
| 1a:00:00:00:00:00__std_p90    |        0.180 |
| 1a:00:00:00:00:00__std_max    |        0.054 |
| 1a:00:00:00:00:00__diff_mean  |        0.018 |
