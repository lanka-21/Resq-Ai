"""
Resource estimation service — Phase F.
Reuses the Phase E impact assessment; applies configurable resource formulas.
Does NOT assign hospitals or shelters.
"""

import math

from backend.app.ai_featured_routing.impact_service import assess_disaster_impact
from backend.app.ai_featured_routing.schemas import ResourceEstimateResponse


# ============================================================
# CONFIGURABLE ASSUMPTIONS
# Change these in one place to adjust every estimate.
# ============================================================
ASSUMPTIONS = {
    # What fraction of affected people need medical attention?
    "medical_attention_pct": 15.0,

    # Of those needing medical attention, what fraction need ICU?
    "icu_pct_of_medical_cases": 20.0,

    # One ambulance for every N affected people.
    # 1 ambulance per 50 people => 0.02 ambulances per person.
    "ambulance_per_affected": 0.02,

    # Medical staff per general bed (doctors + nurses combined).
    "medical_staff_per_bed": 2.0,

    # What fraction of affected people require shelter accommodation?
    "shelter_pct_of_affected": 30.0,
}


def estimate_resources(disaster_id: int) -> dict:
    """
    Compute resource estimates for a disaster.

    Steps:
      1. Run the Phase E impact assessment → get affected population.
      2. Apply the resource formulas to the affected population.
      3. Round up (math.ceil) every demand figure.
      4. Return the full response with inputs, outputs and assumptions.
    """
    # ----- 1. Get affected counts from Phase E -----
    impact = assess_disaster_impact(disaster_id)

    affected_people = impact["total_estimated_affected_population"]
    affected_houses = impact["total_estimated_affected_houses"]

    # ----- 2. Apply formulas -----
    medical_cases = affected_people * (ASSUMPTIONS["medical_attention_pct"] / 100.0)

    general_beds_needed = math.ceil(medical_cases)

    icu_beds_needed = math.ceil(
        medical_cases * (ASSUMPTIONS["icu_pct_of_medical_cases"] / 100.0)
    )

    ambulances_needed = math.ceil(
        affected_people * ASSUMPTIONS["ambulance_per_affected"]
    )

    medical_staff_needed = math.ceil(
        general_beds_needed * ASSUMPTIONS["medical_staff_per_bed"]
    )

    shelter_capacity_needed = math.ceil(
        affected_people * (ASSUMPTIONS["shelter_pct_of_affected"] / 100.0)
    )

    # ----- 3. Build response -----
    response = ResourceEstimateResponse(
        disaster_id=impact["disaster_id"],
        incident_name=impact["incident_name"],
        disaster_type=impact["disaster_type"],
        affected_population=affected_people,
        affected_houses=affected_houses,
        general_beds_needed=general_beds_needed,
        icu_beds_needed=icu_beds_needed,
        ambulances_needed=ambulances_needed,
        medical_staff_needed=medical_staff_needed,
        shelter_capacity_needed=shelter_capacity_needed,
        assumptions=ASSUMPTIONS,
        methodology_note=(
            "Affected population is taken from the AI Impact Assessment "
            "(total estimated affected population across all intersecting areas). "
            "General beds = affected population × medical_attention_pct. "
            "ICU beds = medical cases × icu_pct_of_medical_cases. "
            "Ambulances = affected population × ambulance_per_affected. "
            "Medical staff = general beds × medical_staff_per_bed. "
            "Shelter capacity = affected population × shelter_pct_of_affected. "
            "All demand figures are rounded UP using math.ceil."
        ),
        assumptions_note=(
            "These are ESTIMATES based on configurable assumptions. "
            "Actual resource requirements depend on injury severity, "
            "local conditions and clinical assessment by the authority. "
            "No hospitals or shelters are assigned in this phase."
        ),
    )

    return response.model_dump()