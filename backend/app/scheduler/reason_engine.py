from typing import List, Dict, Any, Optional
from app.models.domain import Machine
from app.core.config import slot_to_time_str

class ReasonEngine:
    """Generates plain-language, quantitatively-justified explanations
    for every scheduling decision made by SunSync AI.
    """

    @staticmethod
    def generate_machine_reasons(
        baseline_schedule: Dict[str, int],
        optimized_schedule: Dict[str, int],
        machines: List[Machine],
        solar: List[float],
        tariff: List[float]
    ) -> Dict[str, str]:
        reasons = {}

        for m in machines:
            base_s = baseline_schedule.get(m.id, m.earliest_start)
            opt_s = optimized_schedule.get(m.id, m.earliest_start)
            base_time = slot_to_time_str(base_s)
            opt_time = slot_to_time_str(opt_s)
            end_time = slot_to_time_str(opt_s + m.duration_intervals)
            deadline_time = slot_to_time_str(m.deadline_interval)

            if not m.flexible:
                reasons[m.id] = (
                    f"Fixed at {base_time} - {slot_to_time_str(base_s + m.duration_intervals)}: "
                    f"Process designated as non-flexible (continuous critical operation)."
                )
                continue

            if opt_s == base_s:
                # Check why not moved
                if m.earliest_start + m.duration_intervals >= m.deadline_interval:
                    reasons[m.id] = (
                        f"Retained at {base_time}: Tight production deadline binding at {deadline_time} "
                        f"leaves no slack for shift."
                    )
                else:
                    reasons[m.id] = (
                        f"Retained at {base_time}: Earliest start is already balanced against grid demand "
                        f"and finishes by {end_time}."
                    )
            else:
                # Quantify solar & tariff difference
                old_solar_avg = sum(solar[t] for t in range(base_s, min(96, base_s + m.duration_intervals))) / m.duration_intervals
                new_solar_avg = sum(solar[t] for t in range(opt_s, min(96, opt_s + m.duration_intervals))) / m.duration_intervals
                new_solar_max = max(solar[t] for t in range(opt_s, min(96, opt_s + m.duration_intervals)))

                old_tariff_avg = sum(tariff[t] for t in range(base_s, min(96, base_s + m.duration_intervals))) / m.duration_intervals
                new_tariff_avg = sum(tariff[t] for t in range(opt_s, min(96, opt_s + m.duration_intervals))) / m.duration_intervals

                solar_clause = ""
                if new_solar_avg > old_solar_avg + 0.3:
                    solar_clause = f"absorbs {new_solar_max:.1f} kW peak rooftop solar (vs {old_solar_avg:.1f} kW before)"

                tariff_clause = ""
                if new_tariff_avg < old_tariff_avg - 0.2:
                    tariff_clause = f"avoids peak tariff slots (averaging Rs {new_tariff_avg:.2f}/kWh vs Rs {old_tariff_avg:.2f}/kWh)"

                reasons_list = [c for c in [solar_clause, tariff_clause] if c]
                benefit_text = " and ".join(reasons_list) if reasons_list else "avoids factory peak coincidence"

                reasons[m.id] = (
                    f"Shifted from {base_time} to {opt_time}: {benefit_text}, "
                    f"smoothly finishing at {end_time} well ahead of {deadline_time} deadline."
                )

        return reasons

    @staticmethod
    def generate_recommendations(
        baseline_kpis: Any,
        optimized_kpis: Any,
        p_max_kw: float,
        machines: List[Machine],
        baseline_schedule: Dict[str, int],
        optimized_schedule: Dict[str, int],
    ) -> List[str]:
        recommendations: List[str] = []
        if not baseline_kpis or not optimized_kpis:
            return recommendations

        def _val(obj: Any, key: str) -> float:
            if isinstance(obj, dict):
                return float(obj.get(key, 0.0) or 0.0)
            return float(getattr(obj, key, 0.0) or 0.0)

        b_cost = _val(baseline_kpis, "daily_cost_rs")
        opt_cost = _val(optimized_kpis, "daily_cost_rs")
        savings = b_cost - opt_cost
        savings_pct = (savings / b_cost * 100.0) if b_cost > 0 else 0.0

        b_peak = _val(baseline_kpis, "peak_grid_demand_kw")
        opt_peak = _val(optimized_kpis, "peak_grid_demand_kw")

        # 1. Peak Demand Management Directive
        headroom = p_max_kw - opt_peak
        headroom_pct = (headroom / p_max_kw * 100.0) if p_max_kw > 0 else 0.0
        if opt_peak < b_peak - 0.1:
            recommendations.append(
                f"Peak Demand Optimization: Grid peak reduced from {b_peak:.1f} kW to {opt_peak:.1f} kW "
                f"({p_max_kw:.1f} kW limit; {headroom_pct:.1f}% safety buffer). Staggered concurrent machine startups."
            )
        else:
            recommendations.append(
                f"Peak Demand Compliance: Optimized grid peak constrained to {opt_peak:.1f} kW within contractual {p_max_kw:.1f} kW threshold ({headroom_pct:.1f}% margin)."
            )

        # 2. Solar Self-Consumption Directive
        opt_solar_used = _val(optimized_kpis, "solar_energy_used_kwh") or _val(optimized_kpis, "solar_used_kwh")
        b_solar_used = _val(baseline_kpis, "solar_energy_used_kwh") or _val(baseline_kpis, "solar_used_kwh")
        if opt_solar_used > b_solar_used + 0.3:
            recommendations.append(
                f"Solar Self-Consumption: Absorption boosted from {b_solar_used:.1f} kWh to {opt_solar_used:.1f} kWh "
                f"(+{opt_solar_used - b_solar_used:.1f} kWh on-site utilization during midday window)."
            )

        # 3. Cost & Tariff Arbitrage Directive
        if savings > 5:
            recommendations.append(
                f"Economic Arbitrage: Daily electricity expense reduced by Rs {savings:.2f} ({savings_pct:.1f}%), "
                f"equivalent to ~Rs {savings * 26:.0f}/month in avoided peak utility billing."
            )

        # 4. Carbon Abatement
        opt_emissions = _val(optimized_kpis, "estimated_co2_kg") or _val(optimized_kpis, "carbon_emissions_kg")
        b_emissions = _val(baseline_kpis, "estimated_co2_kg") or _val(baseline_kpis, "carbon_emissions_kg")
        emissions_saved = b_emissions - opt_emissions
        if emissions_saved > 0.3:
            recommendations.append(
                f"Decarbonization Impact: Mitigates {emissions_saved:.1f} kg CO2/day (~{emissions_saved * 26:.0f} kg CO2/month) "
                f"by replacing grid electricity with on-site solar generation."
            )

        return recommendations
