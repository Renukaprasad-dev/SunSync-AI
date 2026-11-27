# SunSync AI — MILP Mathematical Formulation & Verification Proof

**Mathematical Model:** Discrete-Time Mixed-Integer Linear Programming (MILP)  
**Time Horizon:** $\mathcal{T} = \{0, 1, \dots, 95\}$ (96 intervals of $\Delta t = 0.25\text{ h} = 15\text{ min}$)  
**Solvers:** SciPy HiGHS (`scipy.optimize.milp`) & Google OR-Tools CP-SAT (`ortools.sat`)  

---

## 1. Sets and Indices

- $t \in \mathcal{T} = \{0, 1, \dots, T-1\}$: Discrete 15-minute time intervals ($T = 96$).
- $m \in \mathcal{M}$: Set of industrial manufacturing machines/loads.
- $\mathcal{M}_{\text{flex}} \subseteq \mathcal{M}$: Set of shiftable/flexible machines.
- $\mathcal{M}_{\text{fixed}} = \mathcal{M} \setminus \mathcal{M}_{\text{flex}}$: Set of non-shiftable/fixed machines.

---

## 2. Input Parameters

- $P_m$: Electrical power rating of machine $m$ ($\text{kW}$).
- $D_m$: Required processing duration of machine $m$ in intervals ($D_m \in \mathbb{Z}^+$).
- $E_m$: Earliest permissible start interval ($0 \le E_m < T$).
- $L_m$: Latest permissible start interval ($E_m \le L_m \le T - D_m$).
- $DL_m$: Strict deadline interval by which machine $m$ must finish ($E_m + D_m \le DL_m \le T$).
- $S_t$: Forecast rooftop solar power available at interval $t$ ($\text{kW}$).
- $B_t$: Inflexible factory base load at interval $t$ ($\text{kW}$).
- $C_t$: Time-of-Use (TOU) electricity tariff at interval $t$ ($\text{INR/kWh}$).
- $C_{\text{demand}}$: Monthly billing demand charge rate ($\text{INR/kW}$).
- $P_{\max}$: Contractual maximum grid demand limit ($\text{kW}$).
- $\kappa$: Grid carbon intensity factor ($0.82\text{ kg CO}_2/\text{kWh}$).

---

## 3. Decision Variables

### 3.1 Binary Scheduling Variables
- $u_{m,t} \in \{0, 1\}$: Equals 1 if machine $m$ **starts** at interval $t$, 0 otherwise.
- $x_{m,t} \in \{0, 1\}$: Equals 1 if machine $m$ is **active/operating** at interval $t$, 0 otherwise.

### 3.2 Continuous Power & Demand Variables
- $p_{m,t}^{\text{load}} \ge 0$: Active electrical demand of machine $m$ at interval $t$ ($\text{kW}$).
- $P_t^{\text{total}} \ge 0$: Total industrial facility load at interval $t$ ($\text{kW}$).
- $P_t^{\text{grid}} \ge 0$: Power imported from utility grid at interval $t$ ($\text{kW}$).
- $P_t^{\text{solar\_used}} \ge 0$: Solar power consumed on-site at interval $t$ ($\text{kW}$).
- $P^{\text{peak}} \ge 0$: Peak grid demand over the entire daily horizon ($\text{kW}$).

---

## 4. Mathematical Constraints

### 4.1 Exactly-Once Execution
Every machine must start exactly once within its permissible start window:
$$\sum_{t = E_m}^{L_m} u_{m,t} = 1 \quad \forall m \in \mathcal{M}$$
$$u_{m,t} = 0 \quad \forall t < E_m \text{ and } \forall t > L_m$$

### 4.2 Non-Preemptive Processing Continuity
Once started, machine $m$ must run continuously without interruption for exactly $D_m$ intervals:
$$x_{m,t} = \sum_{\tau = \max(0, t - D_m + 1)}^{t} u_{m,\tau} \quad \forall m \in \mathcal{M}, \forall t \in \mathcal{T}$$

### 4.3 Strict Production Deadline Bound
The completion interval $t_{\text{end}} = t_{\text{start}} + D_m$ must not exceed the deadline:
$$u_{m,t} = 0 \quad \forall t > DL_m - D_m$$
$$\sum_{t = 0}^{DL_m - 1} x_{m,t} = D_m \quad \forall m \in \mathcal{M}$$

### 4.4 Machine Power Consumption
$$p_{m,t}^{\text{load}} = P_m \cdot x_{m,t} \quad \forall m \in \mathcal{M}, \forall t \in \mathcal{T}$$

### 4.5 Total Facility Load & Power Balance
$$P_t^{\text{total}} = B_t + \sum_{m \in \mathcal{M}} p_{m,t}^{\text{load}} \quad \forall t \in \mathcal{T}$$
$$P_t^{\text{grid}} + P_t^{\text{solar\_used}} = P_t^{\text{total}} \quad \forall t \in \mathcal{T}$$
$$0 \le P_t^{\text{solar\_used}} \le S_t \quad \forall t \in \mathcal{T}$$
$$P_t^{\text{grid}} \ge P_t^{\text{total}} - S_t \quad \forall t \in \mathcal{T}$$

### 4.6 Maximum Contract Demand & Peak Envelope
$$P_t^{\text{grid}} \le P^{\text{peak}} \quad \forall t \in \mathcal{T}$$
$$P^{\text{peak}} \le P_{\max}$$

---

## 5. Multi-Strategy Objective Formulations

### Strategy 1: Baseline (Unmanaged As-Early-As-Possible)
$$\min \sum_{m \in \mathcal{M}} \sum_{t \in \mathcal{T}} t \cdot u_{m,t}$$
Forces machines to start at $E_m$, simulating current uncoordinated factory practice.

### Strategy 2: Solar-Aware Maximization
$$\min \sum_{t \in \mathcal{T}} \left( P_t^{\text{grid}} \cdot \Delta t - w_{\text{solar}} \cdot P_t^{\text{solar\_used}} \cdot \Delta t \right) + w_{\text{peak}} \cdot P^{\text{peak}}$$
Maximizes direct self-consumption of rooftop generation during peak daylight hours.

### Strategy 3: Cost Optimized (TOU Tariff + Peak Demand Arbitrage)
$$\min \sum_{t \in \mathcal{T}} \left( C_t \cdot P_t^{\text{grid}} \cdot \Delta t \right) + C_{\text{demand}} \cdot P^{\text{peak}}$$
Jointly optimizes energy consumption against fluctuating BESCOM TOU tariff rates while minimizing punitive monthly maximum demand penalties.

---

## 6. Independent Verifier Proof (`ScheduleVerifier`)

The verification engine guarantees mathematical validity through direct physical simulation:
1. Reconstructs machine schedules: $t_{\text{start}} = \arg\max_t u_{m,t}$.
2. Validates bounds: $E_m \le t_{\text{start}} \le L_m$ and $t_{\text{start}} + D_m \le DL_m$.
3. Independent energy integration:
   $$E_{\text{grid}} = \sum_{t=0}^{95} P_t^{\text{grid}} \cdot 0.25$$
   $$\text{Cost} = \sum_{t=0}^{95} \left( P_t^{\text{grid}} \cdot C_t \cdot 0.25 \right) + C_{\text{demand}} \cdot \max_t P_t^{\text{grid}}$$
4. Verifies zero deadline violations before certifying any optimization run.
