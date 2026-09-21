@echo off
echo ========================================
echo Running Post-Processing Scripts
echo ========================================
echo.

set "SCRIPTS_OK=0"
set "SCRIPTS_WARN=0"

REM --- Seasonal tree textures ---
echo [1] Generating seasonal tree textures...
python "%~dp0kit-app-template-main\source\data\Assets\Tools\generate_seasonal_textures.py"
if %ERRORLEVEL% neq 0 (
    echo     WARNING: Seasonal texture generation failed.
    echo     Fix:     pip install -r kit-app-template-main\source\data\Assets\Tools\requirements.txt
    echo              Then re-run: runscripts.bat
    set /a SCRIPTS_WARN+=1
) else (
    echo     OK: Seasonal textures generated.
    set /a SCRIPTS_OK+=1
)
echo.

REM --- Frost/snow terrain textures ---
echo [2] Generating frost terrain textures...
python "%~dp0kit-app-template-main\source\data\Assets\Tools\generate_frost_textures.py"
if %ERRORLEVEL% neq 0 (
    echo     WARNING: Frost texture generation failed.
    echo     Fix:     pip install -r kit-app-template-main\source\data\Assets\Tools\requirements.txt
    echo              Then re-run: runscripts.bat
    set /a SCRIPTS_WARN+=1
) else (
    echo     OK: Frost textures generated.
    set /a SCRIPTS_OK+=1
)
echo.

REM --- Scandinavium OV / Composer-list materials ---
echo [3] Generating Scandinavium OV material overlay...
python "%~dp0scripts\generate_skandi_ov_materials_layer.py"
if %ERRORLEVEL% neq 0 (
    echo     WARNING: OV material overlay failed.
    echo     Fix:     build Kit so omni.usd.libs is in extscache, then re-run: runscripts.bat
    set /a SCRIPTS_WARN+=1
) else (
    echo     OK: OV material overlay generated.
    set /a SCRIPTS_OK+=1
)
echo.

REM --- City-tile Roadmarkings RTX overrides ---
echo [4] Generating city-tile Roadmarkings RTX overlay...
python "%~dp0scripts\generate_city_tile_roadmark_shadow_edits.py"
if %ERRORLEVEL% neq 0 (
    echo     WARNING: Roadmarkings overlay failed.
    echo     Fix:     pull city tiles + build Kit so omni.usd.libs is in extscache, then re-run: runscripts.bat
    set /a SCRIPTS_WARN+=1
) else (
    echo     OK: Roadmarkings overlay generated.
    set /a SCRIPTS_OK+=1
)
echo.

echo ========================================
echo Post-Processing Summary: %SCRIPTS_OK% succeeded, %SCRIPTS_WARN% warnings
echo ========================================
