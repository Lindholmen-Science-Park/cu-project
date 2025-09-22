# Realistic Reflections Setup Guide for Omniverse Composer

## What I've Done

I've updated your `mastah.usda` file with enhanced RTX render settings and added reflection capture probes to improve the quality of reflections in your stadium scene.

## Changes Made

### 1. Enhanced RTX Render Settings
- **Reflection Bounces**: Increased to 4 bounces for more realistic light bouncing
- **Global Illumination**: Enabled with 3 bounces for better light interaction
- **Path Tracing**: Optimized for 4 specular and 3 diffuse bounces
- **Screen Space Reflections**: Enabled as fallback for surfaces with roughness up to 0.8

### 2. Added Reflection Capture Probes
- **Center Probe**: Large sphere probe at the center of your scene
- **Stadium Probe**: Positioned specifically for the stadium area
- These probes capture environmental reflections and provide them to materials

## Next Steps in Composer App

### 1. Material Optimization
To get realistic reflections, you need to adjust material properties in the Composer app:

#### For Reflective Surfaces (Metal, Glass, Polished Concrete):
- **Roughness**: Set to 0.0-0.3 for mirror-like reflections
- **Metallic**: Set to 1.0 for metals, 0.0 for non-metals
- **Specular**: Increase to 0.5-1.0 for better reflections

#### For Semi-Reflective Surfaces (Concrete, Stone):
- **Roughness**: Set to 0.3-0.7 for subtle reflections
- **Metallic**: Set to 0.0
- **Specular**: Set to 0.3-0.6

### 2. How to Adjust Materials in Composer

1. **Select an object** in your stadium scene
2. **Open the Property Panel** (usually on the right side)
3. **Find the Material section**
4. **Adjust these key properties**:
   - `Roughness`: Lower values = more reflective
   - `Metallic`: 1.0 for metals, 0.0 for non-metals
   - `Specular`: Higher values = more reflective
   - `Base Color`: The main color of the material

### 3. Specific Materials to Focus On

Based on your stadium scene, focus on these materials:
- **VIS_Metall.usdc**: Set metallic=1.0, roughness=0.1-0.3
- **VIS_Krom.usdc**: Set metallic=1.0, roughness=0.0-0.1 (chrome-like)
- **VIS_Betong_*_Glans.usdc**: Set metallic=0.0, roughness=0.2-0.4, specular=0.6
- **VIS_Glassblocks.usdc**: Set metallic=0.0, roughness=0.0, specular=1.0

### 4. Render Quality Settings

In Composer, also check:
1. **Render Settings** → **RTX** → **Path Tracing**
2. **Enable Path Tracing** if not already enabled
3. **Increase Sample Count** to 1024 or higher for better quality
4. **Enable Denoising** for cleaner results

### 5. Environment Settings

Make sure your environment (sky/HDRI) is properly set up:
1. **Environment** → **Sky** should have a good HDRI or sky texture
2. **Exposure** should be balanced with your lighting
3. **Color Temperature** should match your lighting setup

## Expected Results

After these changes, you should see:
- **Realistic reflections** on metal surfaces
- **Subtle reflections** on concrete and stone
- **Proper light bouncing** between surfaces
- **Environmental reflections** from the sky and surroundings

## Performance Notes

- Higher reflection bounces = better quality but slower rendering
- Start with lower settings and increase as needed
- Use denoising to maintain quality with fewer samples

## Troubleshooting

If reflections still don't look right:
1. Check that **Path Tracing** is enabled in render settings
2. Verify **RTX** is being used (not rasterization)
3. Ensure materials have proper **roughness** and **metallic** values
4. Check that **reflection probes** are positioned correctly

The key is finding the right balance between **roughness** (how rough/smooth the surface is) and **metallic** (whether it's a metal or not) for each material type.
