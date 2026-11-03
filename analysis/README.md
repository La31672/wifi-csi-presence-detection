# Analysis

Preprocessing, features and models.

## Pipeline

1. Amplitude per subcarrier = sqrt(real² + imaginary²); drop the always-zero guard subcarriers.
2. Divide each packet by its mean amplitude to remove gain jumps.
3. Cut the stream into 1–2 s windows per link (sender).
4. Features: signal variance over time, change between packets, distance from the empty-room profile, RSSI.

## Models

| Model | Role |
| --- | --- |
| Variance threshold | Baseline the AI must beat |
| Random Forest | Main model |
| SVM | Comparison |
| Small 1D CNN | Extension, only if time allows |

Train/test split is **by recording session**, never by random windows.

Requirements: `pip install numpy pandas scipy scikit-learn matplotlib`
