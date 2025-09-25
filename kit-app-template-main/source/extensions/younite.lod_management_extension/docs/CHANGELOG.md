# Changelog

All notable changes to the LOD Management Extension will be documented in this file.

## [1.0.0] - 2024-01-XX

### Added
- Initial release of LOD Management Extension
- Automatic LOD switching based on camera distance
- Support for LOD0, LOD1, and LOD2 variants
- Configurable distance thresholds
- Real-time camera position tracking
- Multi-object LOD management
- Integration with existing movement system
- Performance-optimized async updates
- Comprehensive logging and error handling

### Features
- **Distance-based LOD switching**: Automatically switches between detail levels based on camera proximity
- **Configurable thresholds**: Customizable distance ranges for each LOD level
- **Multi-camera support**: Works with both first-person and bird's eye cameras
- **Restaurant object support**: Specifically configured for the Restaurant LOD variants
- **Performance monitoring**: Built-in logging for LOD switching events

### Technical Details
- Update frequency: 10 Hz (0.1 second intervals)
- Default distance thresholds:
  - LOD0 (High Detail): ≤ 1000 units
  - LOD1 (Medium Detail): 1000-3000 units
  - LOD2 (Low Detail): > 3000 units
- Async update loop for non-blocking performance
- USD variant set manipulation
- Camera position tracking via USD transforms

### Integration
- Seamless integration with existing USD viewer extensions
- Compatible with movement handler system
- Automatic initialization on extension startup
- Clean shutdown and resource cleanup
