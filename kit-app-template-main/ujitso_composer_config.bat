@echo off
REM UJITSO Geometry Streaming Configuration for Composer
REM Composer-optimized settings for authoring environment

REM LOD Settings - COMPOSER (Balanced for Authoring)
REM LOD Reduction: How much geometry to remove per LOD level (0.02 = 2% reduction, 0.5 = 50% reduction)
set UJITSO_LOD_REDUCTION=0.02
REM Vertex Threshold: Stop generating LODs when model has fewer than this many vertices
set UJITSO_VERTEX_THRESHOLD=15000
REM Min Distance: Start applying LODs at this distance from camera (in units)
set UJITSO_MIN_DISTANCE=75.0
REM Max Distance: Maximum distance for LOD system (beyond this, use lowest quality)
set UJITSO_MAX_DISTANCE=300.0
REM GPU Budget: Maximum GPU memory (MB) allocated for geometry streaming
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
