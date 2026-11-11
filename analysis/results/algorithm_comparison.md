# Results: my recordings (data/raw/2026-11-09_*.csv)

9 sessions, 585 windows of 1.5 s (195 empty, 390 person). Leave-one-session-out: every session is tested by a model that never saw it.

## Overall

|                                  |   accuracy |    f1 |   detection_rate |   false_alarm_rate |     auc |   detection_at_10%_false_alarms |
|:---------------------------------|-----------:|------:|-----------------:|-------------------:|--------:|--------------------------------:|
| Threshold baseline               |      0.838 | 0.870 |            0.815 |              0.118 |   0.954 |                           0.859 |
| Random Forest                    |      0.909 | 0.933 |            0.944 |              0.159 |   0.958 |                           0.821 |
| SVM                              |      0.909 | 0.930 |            0.905 |              0.082 |   0.955 |                           0.913 |
| Logistic Regression              |      0.908 | 0.928 |            0.890 |              0.056 |   0.966 |                           0.918 |
| Gradient Boosting                |      0.913 | 0.936 |            0.949 |              0.159 |   0.958 |                           0.841 |
| Random Forest + 2-of-3 smoothing |      0.909 | 0.933 |            0.944 |              0.159 | nan     |                         nan     |

## Share of windows called 'person', per behaviour

For `empty` this is the false-alarm rate; for every other behaviour the detection rate.

|        |   windows |   Threshold baseline |   Random Forest |   SVM |   Logistic Regression |   Gradient Boosting |   Random Forest + 2-of-3 smoothing |
|:-------|----------:|---------------------:|----------------:|------:|----------------------:|--------------------:|-----------------------------------:|
| empty  |   195.000 |                0.118 |           0.159 | 0.082 |                 0.056 |               0.159 |                              0.159 |
| fidget |   195.000 |                0.636 |           0.887 | 0.815 |                 0.785 |               0.897 |                              0.903 |
| person |   195.000 |                0.995 |           1.000 | 0.995 |                 0.995 |               1.000 |                              0.985 |

## Accuracy per held-out session

|                      |   Threshold baseline |   Random Forest |   SVM |   Logistic Regression |   Gradient Boosting |   Random Forest + 2-of-3 smoothing |
|:---------------------|---------------------:|----------------:|------:|----------------------:|--------------------:|-----------------------------------:|
| 2026-11-09_empty_02  |                0.938 |           0.785 | 0.908 |                 0.908 |               0.800 |                              0.785 |
| 2026-11-09_empty_03  |                0.708 |           0.754 | 0.846 |                 0.923 |               0.754 |                              0.738 |
| 2026-11-09_empty_04  |                1.000 |           0.985 | 1.000 |                 1.000 |               0.969 |                              1.000 |
| 2026-11-09_fidget_02 |                0.338 |           0.769 | 0.692 |                 0.631 |               0.846 |                              0.815 |
| 2026-11-09_fidget_03 |                0.585 |           0.892 | 0.754 |                 0.754 |               0.862 |                              0.908 |
| 2026-11-09_fidget_04 |                0.985 |           1.000 | 1.000 |                 0.969 |               0.985 |                              0.985 |
| 2026-11-09_person_01 |                0.985 |           1.000 | 0.985 |                 0.985 |               1.000 |                              0.985 |
| 2026-11-09_person_02 |                1.000 |           1.000 | 1.000 |                 1.000 |               1.000 |                              0.985 |
| 2026-11-09_person_03 |                1.000 |           1.000 | 1.000 |                 1.000 |               1.000 |                              0.985 |

## Random Forest feature importance

|                                     |   importance |
|:------------------------------------|-------------:|
| 1a:00:00:00:00:00__rssi_std         |        0.485 |
| 1a:00:00:00:00:00__motion_ratio_p90 |        0.308 |
| 1a:00:00:00:00:00__band_power       |        0.167 |
| 1a:00:00:00:00:00__motion_ratio     |        0.040 |
