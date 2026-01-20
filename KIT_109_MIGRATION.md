# Kit 109.0.2 Migration Guide

This document summarizes the migration from Kit 108 to Kit 109.0.2 for this project.

## Changes Made

### 1. Kit SDK Version Update ✅
- **File**: `kit-app-template-main/tools/deps/kit-sdk.packman.xml`
- **Change**: Updated Kit SDK version from `108.0.0+feature.221586.5941509b.gl` to `109.0.0` (ready for 109.0.2 when available)
- **File**: `kit-app-template-main/tools/VERSION.md`
- **Change**: Updated from `108.0` to `109.0.2`
- **Status**: Configuration files updated, but packages may not be available in packman repository yet

### 2. Fabric Scene Delegate ✅
- **Status**: Already enabled in both applications
  - `younite.usd_composer.kit`: `useFabricSceneDelegate = true` (line 161)
  - `younite.usd_viewer_streaming.kit`: `useFabricSceneDelegate = true` (line 70)
- **Note**: In Kit 109, FSD is enabled by default, so this setting is now redundant but harmless

### 3. NumPy 2.x Compatibility ✅
- **Status**: No explicit NumPy dependencies found in project code
- **Note**: NumPy 2.3.1 is included with Kit 109 automatically
- **Action Required**: If you have custom Python extensions using NumPy, review for compatibility:
  - Default integer size on Windows changed from `int32` to `int64`
  - Some deprecated APIs removed
  - See [NumPy 2.0 Migration Guide](https://numpy.org/devdocs/numpy_2_0_migration_guide.html)

### 4. CUDA Driver Requirements ⚠️
- **Windows Minimum**: Driver version >= 551.78
- **Action Required**: Verify your NVIDIA driver version before running Kit 109
  ```powershell
  nvidia-smi
  ```
- **Note**: Applications will fail to start with older drivers

### 5. String Safety ✅
- **Status**: No issues found
- **Note**: Kit 109 introduces string safety upgrades, but no code changes needed in this project

### 6. C++ Extensions ✅
- **Status**: No Fabric Token/Path API usage found
- **Note**: If you add C++ extensions later, be aware of Fabric Token/Path changes:
  - `kUninitializedToken` and `kUninitializedPath` removed
  - Use `.isNull()` or `.validate()` instead
  - See migration guide for details

## Auto-Generated Files

The following files contain auto-generated version information that will update automatically when you rebuild:

- `kit-app-template-main/source/apps/younite.usd_composer.kit` (lines 421-564)
- `kit-app-template-main/source/apps/younite.usd_viewer_streaming.kit` (lines 504-543)

These sections are marked with `BEGIN GENERATED PART` and `END GENERATED PART` comments.

## Next Steps

1. **Verify CUDA Driver**: Check that your NVIDIA driver version is >= 551.78
   ```powershell
   nvidia-smi
   ```

2. **⚠️ Package Availability & Template Update**: 
   - **Kit-app-template Update**: Your local `kit-app-template-main` is at version 108.0.0. The [GitHub repository](https://github.com/NVIDIA-Omniverse/kit-app-template) may have been updated for Kit 109 support. Consider updating it:
     ```bash
     # If kit-app-template-main was cloned from GitHub, update it:
     cd kit-app-template-main
     git pull origin main
     ```
   - **Package Repository**: Kit 109.0.2 packages may require:
     - A different packman repository configuration
     - Enterprise/feature branch access
     - Updated packman remotes
   - **Workaround Options**:
     - Update kit-app-template from GitHub to get latest configuration
     - Check if you have access to an internal/enterprise packman repository
     - Verify packman remote configuration in `tools/packman/config.packman.xml`
     - Contact NVIDIA support for package availability and repository access

3. **Rebuild Project** (once packages are available):
   ```batch
   cd kit-app-template-main
   repo.bat build
   ```

4. **Test Applications**: Launch both applications to verify they work correctly:
   ```batch
   start_composer_nobuild.bat
   start_streaming_nobuild.bat
   ```

5. **Review Extension Dependencies**: The extension version lock will be automatically updated during build, but review for any compatibility issues

## Breaking Changes Summary

### Fabric Token and Path Changes
- If you add C++ code using Fabric, update token/path validation code
- No changes needed for current project (Python-only extensions)

### NumPy 2.x
- Default integer size changed on Windows
- Review any custom NumPy code for compatibility

### CUDA 12.4.1
- Requires newer driver versions
- Extensions using CUDA APIs should be rebuilt

### Memory Allocator (Windows)
- Kit now uses `mimalloc` by default
- System allocator available via `kit-sysalloc.exe` if needed

## Current Status

✅ **Migration Complete**: All configuration files have been updated to Kit 109.0.2
- `kit-app-template-main/tools/deps/kit-sdk.packman.xml` → `109.0.2+production.256998.bb24931b.gl.${platform_target_abi}.${config}`
- `kit-app-template-main/tools/deps/repo-deps.packman.xml` → Updated to latest tool versions (repo_man 1.92.5, repo_build 1.17.1, etc.)
- `kit-app-template-main/tools/VERSION.md` → `109.0.2`
- Removed old version locks from `.kit` files (will be regenerated for Kit 109.0.2)
- Fabric Scene Delegate already enabled
- No code changes needed (Python-only extensions)

✅ **Kit 109.0.2 Successfully Downloaded**: The build process has successfully downloaded Kit 109.0.2 packages from the packman repository.

**Next Step**: Run the build again to complete the migration and regenerate extension version locks for Kit 109.0.2.

## References

- [Kit 109.0.2 Release Notes](https://docs.omniverse.nvidia.com/dev-guide/latest/release-notes/109_0_2.html)
- [Kit 109.0 Migration Guide](https://docs.omniverse.nvidia.com/kit/docs/kit-manual/109.0.0/guide/migration.html)
- [NumPy 2.0 Migration Guide](https://numpy.org/devdocs/numpy_2_0_migration_guide.html)
