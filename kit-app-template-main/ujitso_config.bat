@echo off
REM === UJITSO Geometry Streaming Configuration (Documented controls only) ===
REM City-scale intent: generate modest LOD, avoid over-simplifying tiny meshes.

set UJITSO_LOD_AUTOGENERATE=true
set UJITSO_LOD_REDUCTION=0.10        REM Start modest (10%). Raise to 0.15–0.2 only if needed.
set UJITSO_VERTEX_THRESHOLD=8000     REM Skip LODs for small meshes (< 8k verts often not worth it)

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
