"""Walking agent keys and wheelchair preset — NavMesh bake orchestrator."""

from __future__ import annotations

from typing import Dict

# Keys read from customLayerData.navmeshSettings
AGENT_SETTING_KEYS = (
    "agentMaxFloorSlope",
    "agentMaxRadius",
    "agentMaxStepHeight",
    "agentMinHeight",
    "agentMinIslandRadius",
    "agentMinRadius",
    "agentSamplingDistance",
)

# Shared Recast keys. Python/USD are metres; apply_agent_settings writes
# centimetres into Kit carb.
KIT_METRE_SHARED_CONFIG: Dict[str, float] = {
    "voxelCeiling": 4.0,
    "agentHeight": 1.5,
    "agentRadius": 0.15,
}

# Stage units (metres) in USD / this dict. apply_agent_settings writes ×100 to carb.
# Slope is degrees, unchanged.
WHEELCHAIR_AGENT_SETTINGS: Dict[str, float] = {
    "agentMaxFloorSlope": 45.0,
    "agentMaxRadius": 0.50,
    "agentMaxStepHeight": 0.05,
    "agentMinHeight": 1.5,
    "agentMinIslandRadius": 5.0,
    "agentMinRadius": 0.20,
    "agentSamplingDistance": 0.20,
}
