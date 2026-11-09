# Results: IALR recordings (data/external/csi-motion-detection)

10 sessions, 3402 windows of 1.5 s (1641 empty, 1761 person). Leave-one-session-out: every session is tested by a model that never saw it.

## Overall

|                                  |   accuracy |    f1 |   detection_rate |   false_alarm_rate |
|:---------------------------------|-----------:|------:|-----------------:|-------------------:|
| Threshold baseline               |      0.735 | 0.672 |            0.526 |              0.041 |
| Random Forest                    |      0.929 | 0.933 |            0.949 |              0.093 |
| SVM                              |      0.909 | 0.911 |            0.902 |              0.083 |
| Random Forest + 2-of-3 smoothing |      0.931 | 0.934 |            0.953 |              0.093 |

## Accuracy per held-out session

|                   |   Threshold baseline |   Random Forest |   SVM |   Random Forest + 2-of-3 smoothing |
|:------------------|---------------------:|----------------:|------:|-----------------------------------:|
| part_1_data       |                0.694 |           0.966 | 0.925 |                              0.966 |
| part_2_data       |                0.505 |           0.958 | 0.889 |                              0.974 |
| part_3_data       |                0.500 |           0.879 | 0.828 |                              0.892 |
| part_4_data       |                0.614 |           0.993 | 0.958 |                              0.990 |
| part_5_data       |                0.925 |           0.877 | 0.968 |                              0.890 |
| part_6_data       |                0.906 |           0.906 | 0.929 |                              0.906 |
| part_7_data       |                0.635 |           0.928 | 0.896 |                              0.928 |
| part_8_data       |                0.697 |           0.971 | 0.919 |                              0.977 |
| room2_part_1_data |                0.790 |           0.927 | 0.857 |                              0.916 |
| room2_part_2_data |                0.910 |           0.917 | 0.962 |                              0.912 |

## Random Forest feature importance

|                   |   importance |
|:------------------|-------------:|
| link0__rssi_std   |        0.557 |
| link0__std_max    |        0.145 |
| link0__std_p90    |        0.130 |
| link0__std_mean   |        0.092 |
| link0__diff_mean  |        0.052 |
| link0__band_power |        0.025 |
