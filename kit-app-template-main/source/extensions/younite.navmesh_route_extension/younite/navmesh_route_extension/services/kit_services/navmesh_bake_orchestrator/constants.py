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

# Wheelchair agent settings — explicit; never inherits from scene defaults.
# Stage units (metres, metersPerUnit=1). Same convention as walking
# navmeshSettings in main_scene.usda. Slope is degrees, unchanged.
# Kit factory carb defaults (35/150/…) are leftover cm-era values; we overwrite them.
WHEELCHAIR_AGENT_SETTINGS: Dict[str, float] = {
    "agentMaxFloorSlope": 45.0,
    "agentMaxRadius": 0.50,
    "agentMaxStepHeight": 0.05,
    "agentMinHeight": 1.5,
    "agentMinIslandRadius": 5.0,
    "agentMinRadius": 0.20,
    "agentSamplingDistance": 0.20,
}
