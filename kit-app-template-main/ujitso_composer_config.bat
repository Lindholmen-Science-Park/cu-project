@echo off
REM UJITSO Geometry Streaming Configuration for Composer
REM Composer-optimized settings for authoring environment

REM LOD Settings - COMPOSER (Balanced for Authoring)
set UJITSO_LOD_REDUCTION=0.02
set UJITSO_VERTEX_THRESHOLD=15000
set UJITSO_MIN_DISTANCE=75.0
set UJITSO_MAX_DISTANCE=300.0
set UJITSO_GPU_BUDGET=1536

REM Build the UJITSO flags
set UJITSO_FLAGS=--/UJITSO/enabled=true --/persistent/UJITSO/geometry=true --/UJITSO/geometrystreaming/LODAutogenerate=true --/UJITSO/geometrystreaming/LODReductionPerLevel=%UJITSO_LOD_REDUCTION% --/UJITSO/geometrystreaming/LODStopAtVertexCount=%UJITSO_VERTEX_THRESHOLD% --/UJITSO/geometrystreaming/forceLODGeneration=true --/UJITSO/geometrystreaming/minLODDistance=%UJITSO_MIN_DISTANCE% --/UJITSO/geometrystreaming/maxLODDistance=%UJITSO_MAX_DISTANCE% --/rtx/hydra/geometrystreaming/gpuBudgetMB=%UJITSO_GPU_BUDGET%

echo UJITSO Composer Configuration:
echo   LOD Reduction: %UJITSO_LOD_REDUCTION%
echo   Vertex Threshold: %UJITSO_VERTEX_THRESHOLD%
echo   Min Distance: %UJITSO_MIN_DISTANCE%
echo   Max Distance: %UJITSO_MAX_DISTANCE%
echo   GPU Budget: %UJITSO_GPU_BUDGET%MB
echo.
