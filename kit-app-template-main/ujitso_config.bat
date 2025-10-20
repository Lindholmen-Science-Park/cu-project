@echo off
REM UJITSO Geometry Streaming Configuration
REM Modify these settings to adjust LOD behavior

REM LOD Settings - NORMAL (Conservative for Production)
REM LOD Reduction: How much geometry to remove per LOD level (0.01 = 1% reduction, 0.5 = 50% reduction)
set UJITSO_LOD_REDUCTION=0.01
REM Vertex Threshold: Stop generating LODs when model has fewer than this many vertices
set UJITSO_VERTEX_THRESHOLD=10000
REM Min Distance: Start applying LODs at this distance from camera (in units)
set UJITSO_MIN_DISTANCE=50.0
REM Max Distance: Maximum distance for LOD system (beyond this, use lowest quality)
set UJITSO_MAX_DISTANCE=500.0
REM GPU Budget: Maximum GPU memory (MB) allocated for geometry streaming
set UJITSO_GPU_BUDGET=2048

REM Build the UJITSO flags
REM To enable UJITSO: comment out the disabled line below and uncomment the enabled line
REM To disable UJITSO: comment out the enabled line below and uncomment the disabled line

REM UJITSO ENABLED (full geometry streaming with LOD)
REM set UJITSO_FLAGS=--/UJITSO/enabled=true --/persistent/UJITSO/geometry=true --/UJITSO/geometrystreaming/LODAutogenerate=true --/UJITSO/geometrystreaming/LODReductionPerLevel=%UJITSO_LOD_REDUCTION% --/UJITSO/geometrystreaming/LODStopAtVertexCount=%UJITSO_VERTEX_THRESHOLD% --/UJITSO/geometrystreaming/forceLODGeneration=true --/UJITSO/geometrystreaming/minLODDistance=%UJITSO_MIN_DISTANCE% --/UJITSO/geometrystreaming/maxLODDistance=%UJITSO_MAX_DISTANCE% --/rtx/hydra/geometrystreaming/gpuBudgetMB=%UJITSO_GPU_BUDGET%

REM UJITSO DISABLED (prevents visibility issues)
set UJITSO_FLAGS=--/UJITSO/enabled=false --/persistent/UJITSO/geometry=false

echo UJITSO Configuration:
echo   STATUS: ENABLED (full geometry streaming)
echo   LOD Reduction: %UJITSO_LOD_REDUCTION%
echo   Vertex Threshold: %UJITSO_VERTEX_THRESHOLD%
echo   Min Distance: %UJITSO_MIN_DISTANCE%
echo   Max Distance: %UJITSO_MAX_DISTANCE%
echo   GPU Budget: %UJITSO_GPU_BUDGET%MB
echo.
