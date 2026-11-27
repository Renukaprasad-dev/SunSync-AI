# SunSync AI — Strategic Product & Technology Roadmap

**Planning Horizon:** 2026 – 2028  
**Vision:** The Autonomous Operating System for Clean Industrial Energy Optimization  

---

## Strategic Phases Matrix

```mermaid
flowchart LR
    P1["Phase 1: Production Core (Done)<br/>• Dual MILP Solvers<br/>• Zero-Dep XGBoost<br/>• Degraded Mode Fallback<br/>• 7 Core Modules"] --> P2["Phase 2: IoT Telemetry<br/>• Modbus/RS485 Polling<br/>• Real-Time Smart Meters<br/>• Live Current Inrush Log<br/>• Dynamic Base Loads"]
    P2 --> P3["Phase 3: BESS Storage<br/>• Battery State-of-Charge<br/>• Charge/Discharge MILP<br/>• Solar Spillover Storing<br/>• Inverter Degradation"]
    P3 --> P4["Phase 4: Demand Response<br/>• OpenADR 2.0b Protocol<br/>• Dynamic Grid Pricing<br/>• Auto Load Shedding<br/>• Carbon Intensity Sync"]
    P4 --> P5["Phase 5: Enterprise Fleet<br/>• Multi-Factory Aggregation<br/>• Role-Based Access Control<br/>• ESG Audit Certificates<br/>• Carbon Credit Trading"]
```

---

## 1. Phase 1: Production Core (Status: COMPLETED)
- Mathematical MILP optimizer with SciPy HiGHS and Google OR-Tools CP-SAT.
- Zero-dependency `CompactTreeModel` running 96-slot XGBoost inference in pure Python.
- Resilient degraded memory sandbox eliminating remote database outage dependencies.
- Seven complete application modules: Overview, Dashboard, Optimization History, Utility Bill Reality Check, What-If Simulator, Machine Setup, and Solar Forecast.
- Executive operational directives and energy savings recommendation engine.

---

## 2. Phase 2: Industrial IoT & Telemetry Integration (Q1 2027)
- **Modbus TCP / RS-485 Serial Polling:** Native driver integration to collect real-time current, active power (kW), power factor, and harmonic distortion directly from factory main distribution panels.
- **Automated Base Load Learning:** Moving average and Kalman filter baselining of unmetered plant auxiliary loads.
- **Motor Inrush Detection:** Sub-second sampling to detect concurrent motor startup transients before breaker trips.

---

## 3. Phase 3: Battery Energy Storage System (BESS) Co-Optimization (Q2 2027)
- **Extended MILP Battery Formulation:** Jointly schedule industrial loads and stationary battery systems ($SoC_t$ constraints, C-rate limits, round-trip efficiency $\eta_{\text{rt}} \approx 88\%$).
- **Solar Clipping Absorption:** Store excess rooftop solar exceeding factory load during peak generation slots.
- **Battery Life Preservation:** Degradation-aware cycling constraints to prevent excessive cycle wear during shallow price differentials.

---

## 4. Phase 4: Automated Demand Response & Grid Signals (Q4 2027)
- **OpenADR 2.0b Standard:** Automated participation in utility peak-reduction demand response events.
- **Real-Time Dynamic Pricing:** Integration with Indian Energy Exchange (IEX) Green Day-Ahead Market (G-DAM) price APIs.
- **Carbon-Optimal Scheduling:** Shift heavy thermal and melting operations dynamically to slots with maximum regional wind and solar grid penetration.

---

## 5. Phase 5: Multi-Tenant Enterprise Fleet & ESG Certification (2028)
- **Multi-Factory Fleet Management:** Centralized dashboard for multi-facility industrial conglomerates.
- **Auditable ESG Carbon Certificates:** Cryptographically verifiable proof of avoided emissions based on ISO 14064 standards.
- **Automated SCADA / PLC Dispatch:** Direct relay control via OPC-UA to trigger machine cycles automatically according to optimized schedules.
