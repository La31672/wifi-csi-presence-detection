# Results: my recordings (data/raw/2026-11-09_*.csv)

9 sessions, 585 windows of 1.5 s (195 empty, 390 person). Leave-one-session-out: every session is tested by a model that never saw it.

## Overall

|                                  |   accuracy |    f1 |   detection_rate |   false_alarm_rate |
|:---------------------------------|-----------:|------:|-----------------:|-------------------:|
| Threshold baseline               |      0.735 | 0.782 |            0.713 |              0.221 |
| Random Forest                    |      0.853 | 0.899 |            0.985 |              0.410 |
| SVM                              |      0.829 | 0.878 |            0.926 |              0.364 |
| Random Forest + 2-of-3 smoothing |      0.853 | 0.899 |            0.979 |              0.400 |

## Share of windows called 'person', per behaviour

For `empty` this is the false-alarm rate; for every other behaviour the detection rate.

|        |   windows |   Threshold baseline |   Random Forest |   SVM |   Random Forest + 2-of-3 smoothing |
|:-------|----------:|---------------------:|----------------:|------:|-----------------------------------:|
| empty  |   195.000 |                0.221 |           0.410 | 0.364 |                              0.400 |
| fidget |   195.000 |                0.462 |           0.969 | 0.851 |                              0.974 |
| person |   195.000 |                0.964 |           1.000 | 1.000 |                              0.985 |

## Accuracy per held-out session

|                      |   Threshold baseline |   Random Forest |   SVM |   Random Forest + 2-of-3 smoothing |
|:---------------------|---------------------:|----------------:|------:|-----------------------------------:|
| 2026-11-09_empty_02  |                0.954 |           0.769 | 0.908 |                              0.785 |
| 2026-11-09_empty_03  |                1.000 |           0.000 | 0.000 |                              0.015 |
| 2026-11-09_empty_04  |                0.385 |           1.000 | 1.000 |                              1.000 |
| 2026-11-09_fidget_02 |                0.215 |           0.938 | 0.769 |                              0.954 |
| 2026-11-09_fidget_03 |                0.262 |           0.969 | 0.800 |                              0.985 |
| 2026-11-09_fidget_04 |                0.908 |           1.000 | 0.985 |                              0.985 |
| 2026-11-09_person_01 |                0.892 |           1.000 | 1.000 |                              0.985 |
| 2026-11-09_person_02 |                1.000 |           1.000 | 1.000 |                              0.985 |
| 2026-11-09_person_03 |                1.000 |           1.000 | 1.000 |                              0.985 |

## Random Forest feature importance

|                               |   importance |
|:------------------------------|-------------:|
| 1a:00:00:00:00:00__rssi_std   |        0.360 |
| 1a:00:00:00:00:00__band_power |        0.243 |
| 1a:00:00:00:00:00__std_mean   |        0.140 |
| 1a:00:00:00:00:00__std_p90    |        0.127 |
| 1a:00:00:00:00:00__std_max    |        0.075 |
| 1a:00:00:00:00:00__diff_mean  |        0.055 |
