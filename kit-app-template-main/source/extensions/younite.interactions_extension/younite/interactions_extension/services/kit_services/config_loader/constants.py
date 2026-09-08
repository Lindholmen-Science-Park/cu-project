"""Constants for ``engine.json`` parsing."""

# Kit-only npcConfig keys (paths / collider / spawn tuning) — stripped from web payloads.
NPC_KIT_ONLY_KEYS = frozenset({
    "avatarAsset",
    "avatarPayloadMount",
    "collider",
    "npcSpawnMeters",
    "spawnPointPrimName",
    "skipNpcSpawn",
    "npcSpawnForwardLocalZ",
    "npcSpawnFixedWorldFacing",
    "facePlayerYawOffsetDeg",
    "avatarMountRotateYDeg",
    "modelId",
    "modelScale",
    "modelRotation",
    "chatApiUrl",
})
