@echo off
REM === RTX Geometry Streaming Configuration (Clean, doc-backed) ===
echo Configuring RTX Geometry Streaming...

REM Pragmatic baseline for city-scale scenes:
REM Instances: how many can be considered for rendering (affects TLAS time).
set RTX_GEOMETRY_INSTANCE_BUDGET=1000000

REM Build flags (keep only documented/safe ones)
set RTX_GEOMETRY_FLAGS=^
 --/rtx/hydra/geometrystreaming/enabled=true^
 --/rtx/hydra/geometrystreaming/instanceBudget=%RTX_GEOMETRY_INSTANCE_BUDGET%

echo RTX Geometry Streaming configured:
echo   instanceBudget: %RTX_GEOMETRY_INSTANCE_BUDGET%