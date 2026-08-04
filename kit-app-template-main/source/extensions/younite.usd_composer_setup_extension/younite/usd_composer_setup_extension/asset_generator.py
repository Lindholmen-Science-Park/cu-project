"""Composer Tools menu asset generator (USDC -> USDA, main_scene refs)."""

import os

import carb


class AssetGenerator:
    """Asset Generator integrated into Composer setup extension."""
    
    def __init__(self):
        self.data_dir = self._find_data_directory()
        print(f"[AssetGenerator] Data directory: {self.data_dir}")

    def _find_data_directory(self):
        """Find the data directory relative to the extension."""
        try:
            # Try to use carb tokens to find the project root
            tokens = carb.tokens.get_tokens_interface()
            if tokens:
                # Try to resolve the project root
                project_root = tokens.resolve("${project}")
                if project_root and os.path.exists(project_root):
                    data_dir = os.path.join(project_root, "source", "data")
                    if os.path.exists(data_dir):
                        print(f"Found data directory via carb tokens: {data_dir}")
                        return data_dir
        except:
            pass
        
        # Fallback: Get the extension directory and try multiple paths
        ext_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        print(f"Extension directory: {ext_dir}")
        
        # Try multiple possible paths to find the source data directory
        possible_paths = [
            # From build directory to source (most likely)
            os.path.join(ext_dir, "..", "..", "..", "..", "source", "data"),
            # From source directory
            os.path.join(ext_dir, "..", "..", "source", "data"),
            # Direct path from project root
            os.path.join(os.path.dirname(ext_dir), "..", "..", "source", "data"),
            # Alternative build path
            os.path.join(ext_dir, "..", "..", "..", "source", "data"),
            # Try going up more levels from build
            os.path.join(ext_dir, "..", "..", "..", "..", "..", "source", "data"),
        ]
        
        for path in possible_paths:
            abs_path = os.path.abspath(path)
            print(f"Checking path: {abs_path}")
            if os.path.exists(abs_path):
                print(f"Found data directory at: {abs_path}")
                return abs_path
        
        # If none found, return the first attempt
        fallback_path = os.path.abspath(os.path.join(ext_dir, "..", "..", "..", "..", "source", "data"))
        print(f"Using fallback path: {fallback_path}")
        return fallback_path

    def get_lod_files(self, asset_folder):
        """Get all LOD files in the asset folder, sorted by LOD level."""
        import re
        lod_files = []
        for file in os.listdir(asset_folder):
            if file.endswith('.usdc'):
                # Check for LOD pattern: _lod0, _lod1, etc.
                lod_match = re.search(r'_lod(\d+)\.usdc$', file)
                if lod_match:
                    lod_level = int(lod_match.group(1))
                    lod_files.append((lod_level, file))
        
        # Sort by LOD level (0 = highest detail)
        lod_files.sort(key=lambda x: x[0])
        return lod_files

    def get_single_usdc_file(self, asset_folder):
        """Get the single .usdc file if no LOD files exist."""
        usdc_files = [f for f in os.listdir(asset_folder) if f.endswith('.usdc')]
        lod_files = [f for f in usdc_files if '_lod' in f]
        
        if not lod_files:  # No LOD files, return the single .usdc file
            return usdc_files[0] if usdc_files else None
        return None

    def extract_transforms_from_usdc(self, usdc_path):
        """Extract transform information from a USDC file using USD Python API."""
        from pxr import Usd, UsdGeom
        try:
            print(f"  Reading transforms from: {os.path.basename(usdc_path)}")
            
            # Open the USDC file
            stage = Usd.Stage.Open(usdc_path)
            if not stage:
                print(f"  Warning: Could not open {usdc_path}")
                return self._get_default_transforms()
            
            print(f"  Stage opened successfully")
            
            # Get the default prim
            default_prim = stage.GetDefaultPrim()
            if not default_prim:
                print(f"  Warning: No default prim found in {usdc_path}")
                return self._get_default_transforms()
            
            print(f"  Default prim: {default_prim.GetPath()}")
            
            # Try to get xformable from default prim
            xformable = UsdGeom.Xformable(default_prim)
            if not xformable:
                print(f"  Warning: Default prim is not xformable")
                return self._get_default_transforms()
            
            # Get all xform operations
            xform_ops = xformable.GetOrderedXformOps()
            print(f"  Found {len(xform_ops)} xform operations")
            
            # Initialize default values
            translation = (0.0, 0.0, 0.0)
            rotation_euler = (0.0, 0.0, 0.0)
            scale = (1.0, 1.0, 1.0)
            
            # Read values from xformOps
            for op in xform_ops:
                op_name = op.GetOpName()
                op_value = op.Get()
                
                if op_value is not None:
                    print(f"    XformOp: {op_name} = {op_value}")
                    
                    if "translate" in op_name.lower():
                        if hasattr(op_value, '__len__') and len(op_value) >= 3:
                            translation = (float(op_value[0]), float(op_value[1]), float(op_value[2]))
                    elif "rotate" in op_name.lower() and "unitsResolve" not in op_name.lower():
                        if hasattr(op_value, '__len__') and len(op_value) >= 3:
                            rotation_euler = (float(op_value[0]), float(op_value[1]), float(op_value[2]))
                    elif "scale" in op_name.lower():
                        if hasattr(op_value, '__len__') and len(op_value) >= 3:
                            scale = (float(op_value[0]), float(op_value[1]), float(op_value[2]))
            
            # If we didn't find any meaningful transforms, try to get them from the world transform
            if (abs(translation[0]) < 0.001 and abs(translation[1]) < 0.001 and abs(translation[2]) < 0.001):
                print(f"  No translate found in xformOps, trying world transform...")
                try:
                    world_transform = xformable.ComputeLocalToWorldTransform(0.0)
                    world_translation = world_transform.ExtractTranslation()
                    if (abs(world_translation[0]) > 0.001 or abs(world_translation[1]) > 0.001 or abs(world_translation[2]) > 0.001):
                        translation = (world_translation[0], world_translation[1], world_translation[2])
                        print(f"    World transform translation: {translation}")
                except Exception as e:
                    print(f"    Error getting world transform: {e}")
            
            print(f"  Final extracted transforms:")
            print(f"    Translation: {translation}")
            print(f"    Rotation: {rotation_euler}")
            print(f"    Scale: {scale}")
            
            # No coordinate system conversion needed since UE export already converted Z-up to Y-up
            rotateX_unitsResolve = 0.0
            
            return {
                'translate': translation,
                'rotateXYZ': rotation_euler,
                'scale': scale,
                'rotateX_unitsResolve': rotateX_unitsResolve
            }
            
        except Exception as e:
            print(f"  Error reading transforms from {usdc_path}: {e}")
            import traceback
            traceback.print_exc()
            return self._get_default_transforms()

    def _get_default_transforms(self):
        """Return None to indicate no transforms should be applied."""
        return None

    def _sanitize_prim_name(self, asset_name):
        """Sanitize asset name to be a valid USD prim name."""
        import re
        
        # If the name starts with a number, prefix it with "Asset_"
        if asset_name[0].isdigit():
            sanitized = f"Asset_{asset_name}"
        else:
            sanitized = asset_name
        
        # Replace any invalid characters with underscores
        # USD prim names can contain letters, numbers, and underscores, but not start with numbers
        sanitized = re.sub(r'[^a-zA-Z0-9_]', '_', sanitized)
        
        # Ensure it doesn't start with a number after sanitization
        if sanitized[0].isdigit():
            sanitized = f"Asset_{sanitized}"
        
        return sanitized

    def generate_simple_asset_usda(self, asset_name, usdc_file, asset_folder):
        """Generate a simple USD file for an asset with a single .usdc file."""
        sanitized_name = self._sanitize_prim_name(asset_name)
        usda_content = f'''#usda 1.0
(
    defaultPrim = "{sanitized_name}"
    metersPerUnit = 0.01
    upAxis = "Y"
)

def Xform "{sanitized_name}"
{{
    over "{sanitized_name}" (
        prepend payload = @{usdc_file}@
    )
    {{
    }}
}}
'''
        
        usda_path = os.path.join(asset_folder, f"{asset_name}.usda")
        with open(usda_path, 'w') as f:
            f.write(usda_content)
        
        return usda_path

    def generate_lod_asset_usda(self, asset_name, lod_files, asset_folder):
        """Generate a USD file for an asset with LOD variants."""
        sanitized_name = self._sanitize_prim_name(asset_name)
        usda_content = f'''#usda 1.0
(
    defaultPrim = "{sanitized_name}"
    metersPerUnit = 0.01
    upAxis = "Y"
)

def Xform "{sanitized_name}" (
    variants = {{
        string LOD = "LOD0"
    }}
    prepend variantSets = "LOD"
)
{{
    variantSet "LOD" = {{
        "LOD0" {{
            over "{sanitized_name}" (
                prepend payload = @{lod_files[0][1]}@
            )
            {{
            }}
        }}
'''
        
        # Add additional LOD variants
        for lod_level, lod_file in lod_files[1:]:
            usda_content += f'''        "LOD{lod_level}" {{
            over "{sanitized_name}" (
                prepend payload = @{lod_file}@
            )
            {{
            }}
        }}
'''
        
        usda_content += '''    }
}
'''
        
        usda_path = os.path.join(asset_folder, f"{asset_name}.usda")
        with open(usda_path, 'w') as f:
            f.write(usda_content)
        
        return usda_path

    def update_main_scene_usda(self, asset_name, usda_relative_path, transforms):
        """Update main_scene.usda to include the new asset reference."""
        main_scene_path = os.path.join(self.data_dir, "scenes", "main_scene.usda")
        print(f"Looking for main_scene.usda at: {main_scene_path}")
        
        if not os.path.exists(main_scene_path):
            print(f"Warning: {main_scene_path} not found. Skipping main_scene.usda update.")
            return
        
        # Sanitize the asset name for USD prim names
        sanitized_name = self._sanitize_prim_name(asset_name)
        print(f"Using sanitized prim name: '{sanitized_name}' for asset '{asset_name}'")
        
        # Read the current main_scene.usda content
        with open(main_scene_path, 'r') as f:
            content = f.read()
        
        # Check if the asset is already referenced (check both original and sanitized names)
        if f'def "{asset_name}"' in content or f'def "{sanitized_name}"' in content:
            print(f"Asset '{asset_name}' (sanitized: '{sanitized_name}') already exists in main_scene.usda. Skipping.")
            return
        
        # Find the insertion point (after the last asset definition in World)
        import re
        world_end_pattern = r'(def "lighting_2".*?\{.*?\})'
        match = re.search(world_end_pattern, content, re.DOTALL)
        
        if match:
            # Insert the new asset before lighting_2
            insertion_point = match.start()
            
            if transforms:
                # Asset has transforms, include them
                new_asset_def = f'''
    def "{sanitized_name}" (
        prepend references = @{usda_relative_path}@
    )
    {{
        double xformOp:rotateX:unitsResolve = {transforms['rotateX_unitsResolve']}
        float3 xformOp:rotateXYZ = {transforms['rotateXYZ']}
        float3 xformOp:scale = {transforms['scale']}
        double3 xformOp:translate = {transforms['translate']}
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale", "xformOp:rotateX:unitsResolve"]
    }}

'''
            else:
                # Asset has no transforms, just reference it
                new_asset_def = f'''
    def "{sanitized_name}" (
        prepend references = @{usda_relative_path}@
    )
    {{
    }}

'''
            
            # Insert the new asset definition
            new_content = content[:insertion_point] + new_asset_def + content[insertion_point:]
            
            # Write the updated content
            with open(main_scene_path, 'w') as f:
                f.write(new_content)
            
            print(f"Added '{sanitized_name}' to main_scene.usda (original name: '{asset_name}')")
        else:
            print(f"Could not find insertion point in main_scene.usda for '{asset_name}'")

    def process_asset_folder(self, asset_folder_path):
        """Process a single asset folder and generate the appropriate USD file."""
        asset_name = os.path.basename(asset_folder_path)
        print(f"Processing asset: {asset_name}")
        
        # Check if .usda file already exists - if so, skip to preserve manual modifications
        usda_path = os.path.join(asset_folder_path, f"{asset_name}.usda")
        if os.path.exists(usda_path):
            print(f"  Skipping {asset_name} - .usda file already exists (preserving manual modifications)")
            return usda_path
        
        # Check for LOD files first
        lod_files = self.get_lod_files(asset_folder_path)
        
        if lod_files:
            print(f"  Found {len(lod_files)} LOD files: {[f[1] for f in lod_files]}")
            usda_path = self.generate_lod_asset_usda(asset_name, lod_files, asset_folder_path)
            print(f"  Generated LOD asset: {usda_path}")
        else:
            # Check for single .usdc file
            single_file = self.get_single_usdc_file(asset_folder_path)
            if single_file:
                print(f"  Found single .usdc file: {single_file}")
                usda_path = self.generate_simple_asset_usda(asset_name, single_file, asset_folder_path)
                print(f"  Generated simple asset: {usda_path}")
            else:
                print(f"  No .usdc files found in {asset_folder_path}")
                return None
        
        # Extract transforms directly from the USDC file
        transforms = None
        if lod_files:
            # For LOD assets, try to extract from the first LOD file
            first_lod_path = os.path.join(asset_folder_path, lod_files[0][1])
            transforms = self.extract_transforms_from_usdc(first_lod_path)
        else:
            # For single file assets, extract from the single file
            single_file = self.get_single_usdc_file(asset_folder_path)
            if single_file:
                single_file_path = os.path.join(asset_folder_path, single_file)
                transforms = self.extract_transforms_from_usdc(single_file_path)
        
        if not transforms:
            print(f"  Warning: No transforms found for {asset_name}, asset will be placed at origin")
        
        # Calculate relative path from main_scene.usda to the generated .usda file
        usda_relative_path = f"../Assets/{asset_name}/{asset_name}.usda"
        
        # Update main_scene.usda
        self.update_main_scene_usda(asset_name, usda_relative_path, transforms)
        
        return usda_path


    def generate_assets(self):
        """Main function to process all assets in the Assets folder."""
        assets_folder = os.path.join(self.data_dir, "Assets")
        
        print(f"Looking for Assets folder at: {assets_folder}")
        print(f"Data directory: {self.data_dir}")
        print(f"Data directory exists: {os.path.exists(self.data_dir)}")
        
        if not os.path.exists(assets_folder):
            print(f"Assets folder '{assets_folder}' not found.")
            # Try alternative paths
            alt_paths = [
                os.path.join(self.data_dir, "..", "Assets"),
                os.path.join(self.data_dir, "..", "..", "Assets"),
                os.path.join(os.path.dirname(self.data_dir), "Assets")
            ]
            for alt_path in alt_paths:
                alt_path = os.path.abspath(alt_path)
                print(f"Trying alternative path: {alt_path}")
                if os.path.exists(alt_path):
                    print(f"Found Assets folder at: {alt_path}")
                    assets_folder = alt_path
                    break
            else:
                return False
        
        print(f"Scanning Assets folder: {assets_folder}")
        
        # Get all subdirectories in Assets folder
        asset_folders = [d for d in os.listdir(assets_folder) 
                        if os.path.isdir(os.path.join(assets_folder, d))]
        
        if not asset_folders:
            print("No asset folders found in Assets directory.")
            return False
        
        print(f"Found {len(asset_folders)} asset folders: {asset_folders}")
        
        # Process each asset folder
        success_count = 0
        for asset_folder in asset_folders:
            asset_path = os.path.join(assets_folder, asset_folder)
            try:
                result = self.process_asset_folder(asset_path)
                if result:
                    success_count += 1
            except Exception as e:
                print(f"Error processing {asset_folder}: {e}")
        
        print(f"Asset generation complete! Successfully processed {success_count}/{len(asset_folders)} assets.")
        return success_count > 0
