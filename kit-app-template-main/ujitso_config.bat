@echo off
REM === UJITSO Geometry Streaming Configuration (Documented controls only) ===
REM City-scale intent: generate modest LOD, avoid over-simplifying tiny meshes.

set UJITSO_LOD_AUTOGENERATE=true
set UJITSO_LOD_REDUCTION=0.05        REM Use documented default (1%) for consistency with kit file
set UJITSO_VERTEX_THRESHOLD=10000   REM Use documented default (10k) for consistency with kit file

REM Build flags (only documented keys)
set UJITSO_FLAGS=^
 --/UJITSO/enabled=true^
 --/persistent/UJITSO/geometry=true^
 --/UJITSO/geometrystreaming/LODAutogenerate=%UJITSO_LOD_AUTOGENERATE%^
 --/UJITSO/geometrystreaming/LODReductionPerLevel=%UJITSO_LOD_REDUCTION%^
 --/UJITSO/geometrystreaming/LODStopAtVertexCount=%UJITSO_VERTEX_THRESHOLD%

echo UJITSO Configuration:
echo   enabled: %UJITSO_LOD_AUTOGENERATE%
echo   LODReductionPerLevel: %UJITSO_LOD_REDUCTION%
echo   LODStopAtVertexCount: %UJITSO_VERTEX_THRESHOLD%
