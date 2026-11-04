# Results: IALR recordings (data/external/csi-motion-detection)

10 sessions, 3402 windows of 1.5 s (1635 empty, 1767 person). Leave-one-session-out: every session is tested by a model that never saw it.

## Overall

|                                  |   accuracy |    f1 |   detection_rate |   false_alarm_rate |
|:---------------------------------|-----------:|------:|-----------------:|-------------------:|
| Threshold baseline               |      0.815 | 0.825 |            0.839 |              0.211 |
| Random Forest                    |      0.926 | 0.932 |            0.972 |              0.123 |
| SVM                              |      0.890 | 0.900 |            0.952 |              0.177 |
| Random Forest + 2-of-3 smoothing |      0.924 | 0.929 |            0.968 |              0.125 |

## Accuracy per held-out session

|                   |   Threshold baseline |   Random Forest |   SVM |   Random Forest + 2-of-3 smoothing |
|:------------------|---------------------:|----------------:|------:|-----------------------------------:|
| part_1_data       |                0.986 |           0.959 | 0.972 |                              0.959 |
| part_2_data       |                0.889 |           0.984 | 0.984 |                              0.980 |
| part_3_data       |                0.920 |           0.981 | 0.927 |                              0.975 |
| part_4_data       |                0.922 |           0.981 | 0.964 |                              0.984 |
| part_5_data       |                0.938 |           0.928 | 0.831 |                              0.938 |
| part_6_data       |                0.912 |           0.919 | 0.928 |                              0.902 |
| part_7_data       |                0.664 |           0.932 | 0.941 |                              0.935 |
| part_8_data       |                0.844 |           0.925 | 0.909 |                              0.935 |
| room2_part_1_data |                0.739 |           0.943 | 0.928 |                              0.932 |
| room2_part_2_data |                0.609 |           0.785 | 0.649 |                              0.781 |

## Random Forest feature importance

|                       |   importance |
|:----------------------|-------------:|
| link0__rssi_std       |        0.418 |
| link0__var_ratio_max  |        0.184 |
| link0__var_ratio_p90  |        0.117 |
| link0__var_ratio_mean |        0.096 |
| link0__rssi_delta     |        0.063 |
| link0__profile_dist   |        0.056 |
| link0__diff_ratio     |        0.046 |
| link0__band_power     |        0.020 |
