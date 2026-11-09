# Results: IALR recordings (data/external/csi-motion-detection)

10 sessions, 3402 windows of 1.5 s (1641 empty, 1761 person). Leave-one-session-out: every session is tested by a model that never saw it.

## Overall

|                                  |   accuracy |    f1 |   detection_rate |   false_alarm_rate |
|:---------------------------------|-----------:|------:|-----------------:|-------------------:|
| Threshold baseline               |      0.695 | 0.695 |            0.672 |              0.280 |
| Random Forest                    |      0.922 | 0.925 |            0.933 |              0.091 |
| SVM                              |      0.919 | 0.921 |            0.910 |              0.071 |
| Random Forest + 2-of-3 smoothing |      0.924 | 0.927 |            0.940 |              0.094 |

## Share of windows called 'person', per behaviour

For `empty` this is the false-alarm rate; for every other behaviour the detection rate.

|        |   windows |   Threshold baseline |   Random Forest |   SVM |   Random Forest + 2-of-3 smoothing |
|:-------|----------:|---------------------:|----------------:|------:|-----------------------------------:|
| empty  |  1641.000 |                0.280 |           0.091 | 0.071 |                              0.094 |
| person |  1761.000 |                0.672 |           0.933 | 0.910 |                              0.940 |

## Accuracy per held-out session

|                   |   Threshold baseline |   Random Forest |   SVM |   Random Forest + 2-of-3 smoothing |
|:------------------|---------------------:|----------------:|------:|-----------------------------------:|
| part_1_data       |                0.837 |           0.939 | 0.939 |                              0.939 |
| part_2_data       |                0.782 |           0.951 | 0.899 |                              0.977 |
| part_3_data       |                0.717 |           0.854 | 0.815 |                              0.866 |
| part_4_data       |                0.801 |           0.941 | 0.954 |                              0.961 |
| part_5_data       |                0.744 |           0.961 | 0.964 |                              0.958 |
| part_6_data       |                0.724 |           0.906 | 0.922 |                              0.903 |
| part_7_data       |                0.593 |           0.915 | 0.883 |                              0.919 |
| part_8_data       |                0.560 |           0.964 | 0.961 |                              0.964 |
| room2_part_1_data |                0.673 |           0.924 | 0.903 |                              0.914 |
| room2_part_2_data |                0.645 |           0.887 | 0.959 |                              0.878 |

## Random Forest feature importance

|                         |   importance |
|:------------------------|-------------:|
| link0__rssi_std         |        0.763 |
| link0__motion_ratio_p90 |        0.130 |
| link0__motion_ratio     |        0.082 |
| link0__band_power       |        0.025 |
