# SunSync AI — Solar & Factory Load Forecasting Architecture

**Model Architecture:** Gradient Boosted Decision Trees (XGBoost Ensembles)  
**Deployment Runtime:** `CompactTreeModel` (Zero-Dependency Pure Python Tree Traversal)  
**Prediction Horizon:** 96 Discrete 15-Minute Intervals (24-Hour Horizon)  
**Weather Data Provider:** Open-Meteo Historical & Forecast API (Peenya, Bengaluru)  

---

## 1. Machine Learning System Overview

Accurate MILP schedule optimization requires reliable forward-looking generation and base-load curves. SunSync AI predicts:
1. **Solar Generation Profile ($S_t$ in kW):** Rooftop PV output modeled against irradiance, cloud cover, and ambient temperature.
2. **Factory Base Load Profile ($B_t$ in kW):** Inflexible baseline consumption (lighting, HVAC, office loads, instrumentation).

```mermaid
graph LR
    OpenMeteo["Open-Meteo API (Live Weather)"] -->|24h Hourly Data| Interp["Linear 96-Slot Interpolation"]
    Interp --> FeaturePipeline["Feature Engineering (Cyclic Time & Weather)"]
    FeaturePipeline --> SolarModel["Solar CompactTreeModel"]
    FeaturePipeline --> LoadModel["Load CompactTreeModel"]
    SolarModel --> SolarFilter["Night-Time Physical Zero Filter"]
    SolarFilter --> ForecastResponse["96-Interval Forecast Response"]
    LoadModel --> ForecastResponse
```

---

## 2. Feature Engineering Pipeline

Each 15-minute slot $t \in [0, 95]$ is mapped to physical and cyclic temporal features:

| Feature Name | Type | Physical Range | Mathematical Representation / Transformation |
| :--- | :--- | :--- | :--- |
| `interval_index` | Continuous | $0 \dots 95$ | Slot identifier across 24-hour day. |
| `hour` | Continuous | $0.0 \dots 23.75$ | $t / 4.0$ |
| `sin_time` | Periodic | $[-1.0, 1.0]$ | $\sin(2\pi \cdot t / 96)$ |
| `cos_time` | Periodic | $[-1.0, 1.0]$ | $\cos(2\pi \cdot t / 96)$ |
| `temperature_c` | Continuous | $18.0 \dots 38.0^\circ\text{C}$ | Interpolated 2m ambient air temperature. |
| `cloud_cover_pct` | Continuous | $0.0 \dots 100.0\%$ | Total cloud area fraction from satellite forecast. |
| `solar_capacity_kw` | Continuous | $0.0 \dots 100.0\text{ kW}$ | Nameplate DC rooftop capacity (Demo: $5.0\text{ kW}$). |

---

## 3. `CompactTreeModel` Zero-Dependency Evaluator

### 3.1 Problem Statement
Deploying standard `xgboost` (138 MB binary) and `pandas` (65 MB) in Vercel Serverless exceeds package size limits ($< 250\text{ MB}$ uncompressed) and introduces severe cold-start latency ($> 8\text{ s}$).

### 3.2 Pure Python Tree Traversal Engine
SunSync AI exports pre-trained XGBoost models into compact JSON structures containing:
- `base_score`: Prior log-odds/margin expectation.
- `left_children`, `right_children`: Binary branching arrays.
- `split_indices`: Targeted feature index at decision node.
- `split_conditions`: Threshold values for continuous features.

```python
class CompactTreeModel:
    def predict_one(self, features: List[float]) -> float:
        score = self.base_score
        for tree in self.trees:
            node = 0
            while tree["left_children"][node] != -1:
                feat_idx = tree["split_indices"][node]
                if features[feat_idx] < tree["split_conditions"][node]:
                    node = tree["left_children"][node]
                else:
                    node = tree["right_children"][node]
            score += tree["split_conditions"][node]
        return score
```

### 3.3 Numeric Parity & Speed Benchmarks
- **Parity Difference:** $\max |y_{\text{xgboost}} - y_{\text{compact}}| < 10^{-7}$ (Exact numerical equivalence).
- **Execution Latency:** $1.4\text{ ms}$ for complete 96-slot inference batch on serverless CPU.
- **Artifact Footprint:** `solar_model.json` ($42\text{ KB}$), `load_model.json` ($38\text{ KB}$).

---

## 4. Physical Constraints & Boundary Enforcement

1. **Night-Time Zero Generation:** Solar generation is physically zero before sunrise ($< 06:00$, slot 24) and after sunset ($> 18:30$, slot 74):
   $$S_t = 0 \quad \forall t < 24 \text{ or } t > 74$$
2. **Non-Negativity:** Load and generation values are strictly bounded from below:
   $$S_t \ge 0, \quad B_t \ge 0 \quad \forall t \in \mathcal{T}$$

---

## 5. Model Evaluation Metrics (Held-Out Test Set)

Evaluated on 20% held-out test split under simulated industrial weather variations:

| Target Model | Mean Absolute Error (MAE) | Root Mean Squared Error (RMSE) | $R^2$ Score |
| :--- | :--- | :--- | :--- |
| **Solar Generation ($S_t$)** | **$0.054\text{ kW}$** | **$0.095\text{ kW}$** | **$0.984$** |
| **Factory Base Load ($B_t$)** | **$0.044\text{ kW}$** | **$0.057\text{ kW}$** | **$0.971$** |
