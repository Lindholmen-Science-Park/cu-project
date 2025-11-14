#!/usr/bin/env python3
"""
Extract character data from main_scene.usda and create a PointInstancer file
"""

import re
import os

# Path to the main scene file
scene_file = os.path.join(os.path.dirname(__file__), '..', '..', 'scenes', 'main_scene.usda')

# Read the scene file
with open(scene_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Pattern to match character definitions
char_pattern = r'def Xform "Draken_ani_([^"]+)"\s*\(\s*prepend references = \[([^\]]+)\]\s*\)\s*\{([^}]+(?:over[^}]+)*)\}'

# Find all character instances
characters = []
lines = content.split('\n')

# Track current character being parsed
current_char = None
in_char_block = False
char_start_line = None

for i, line in enumerate(lines):
    # Check if we're in the character section (lines 886-5573)
    if i < 885:  # Before character section
        continue
    if i > 5572:  # After character section
        break
    
    # Look for character definition start
    if 'def Xform "Draken_ani_' in line:
        if current_char and current_char['translate']:
            characters.append(current_char)
        current_char = {
            'name': '',
            'prop_ref': '',
            'anim_ref': '',
            'translate': None,
            'orient': None,
            'scale': None,
            'skel_name': '',
            'anim_source': ''
        }
        # Extract name
        match = re.search(r'"Draken_ani_([^"]+)"', line)
        if match:
            current_char['name'] = match.group(1)
        in_char_block = True
        char_start_line = i
        # Look for references on the same line or next lines
        if 'prepend references' in line or '@../Assets/People/' in line:
            # References might be on following lines
            pass
    
    if current_char and in_char_block:
        # Extract references - check both Props and Animations
        if '@../Assets/People/Props/' in line:
            match = re.search(r'@../Assets/People/Props/([^@\s]+)@', line)
            if match:
                current_char['prop_ref'] = match.group(1)
        if '@../Assets/People/Animations/' in line:
            match = re.search(r'@../Assets/People/Animations/([^@\s]+)@', line)
            if match:
                current_char['anim_ref'] = match.group(1)
        
        # Extract translate
        if 'xformOp:translate =' in line:
            match = re.search(r'xformOp:translate = \(([^)]+)\)', line)
            if match:
                coords = match.group(1).split(',')
                current_char['translate'] = (float(coords[0].strip()), 
                                            float(coords[1].strip()), 
                                            float(coords[2].strip()))
        
        # Extract orientation
        if 'xformOp:orient =' in line:
            match = re.search(r'xformOp:orient = \(([^)]+)\)', line)
            if match:
                quat = match.group(1).split(',')
                current_char['orient'] = (float(quat[0].strip()),
                                         float(quat[1].strip()),
                                         float(quat[2].strip()),
                                         float(quat[3].strip()))
        
        # Extract scale
        if 'xformOp:scale =' in line:
            match = re.search(r'xformOp:scale = \(([^)]+)\)', line)
            if match:
                scale = match.group(1).split(',')
                current_char['scale'] = (float(scale[0].strip()),
                                        float(scale[1].strip()),
                                        float(scale[2].strip()))
        
        # Extract skeleton name
        if 'over "SK_' in line:
            match = re.search(r'over "([^"]+)"', line)
            if match:
                current_char['skel_name'] = match.group(1)
        
        # If skeleton name not found yet, try to extract from prop_ref
        if not current_char['skel_name'] and current_char['prop_ref']:
            # Extract skeleton name from prop reference (remove .usd extension)
            current_char['skel_name'] = current_char['prop_ref'].replace('.usd', '')
        
        # Extract animation source
        if 'skel:animationSource =' in line:
            match = re.search(r'skel:animationSource = <([^>]+)>', line)
            if match:
                current_char['anim_source'] = match.group(1)
        
        # Check for end of character block
        if line.strip() == '}' and in_char_block and i > char_start_line + 5:
            in_char_block = False
            if current_char and current_char['translate']:
                characters.append(current_char)
                current_char = None

# Add the last character if exists
if current_char and current_char['translate']:
    characters.append(current_char)

# Filter out characters without both prop and anim references
characters = [c for c in characters if c['prop_ref'] and c['anim_ref']]

print(f"Found {len(characters)} character instances")

# Group by unique Prop+Animation combinations to create prototypes
prototype_map = {}
prototype_list = []

for char in characters:
    # Ensure skeleton name is set
    if not char['skel_name'] and char['prop_ref']:
        char['skel_name'] = char['prop_ref'].replace('.usd', '')
    
    key = (char['prop_ref'], char['anim_ref'], char['skel_name'])
    if key not in prototype_map:
        # Create a unique prototype name
        prop_base = char['prop_ref'].replace('.usd', '').replace('SK_', '')
        anim_base = char['anim_ref'].replace('.usd', '').replace('Draken_ani_', '').replace('_AnimSequence', '')
        proto_name = f"{prop_base}_{anim_base}" if prop_base and anim_base else f"Character_{len(prototype_list)}"
        
        prototype_map[key] = len(prototype_list)
        prototype_list.append({
            'prop_ref': char['prop_ref'],
            'anim_ref': char['anim_ref'],
            'skel_name': char['skel_name'],
            'proto_name': proto_name
        })

print(f"Found {len(prototype_list)} unique character types")

# Generate PointInstancer USD file
output_file = os.path.join(os.path.dirname(__file__), '..', '..', 'Instances', 'people_pointinstancer.usda')

with open(output_file, 'w', encoding='utf-8') as f:
    f.write('#usda 1.0\n')
    f.write('(\n')
    f.write('    defaultPrim = "PeopleInstancer"\n')
    f.write('    metersPerUnit = 0.01\n')
    f.write('    upAxis = "Y"\n')
    f.write(')\n\n')
    
    f.write('def PointInstancer "PeopleInstancer" (\n')
    f.write('    prepend apiSchemas = ["MaterialBindingAPI"]\n')
    f.write(')\n')
    f.write('{\n')
    
    # Write prototypes list
    f.write('    # Define the prototypes\n')
    f.write('    rel prototypes = [\n')
    for i, proto in enumerate(prototype_list):
        comma = ',' if i < len(prototype_list) - 1 else ''
        f.write(f'        </PeopleInstancer/{proto["proto_name"]}>{comma}\n')
    f.write('    ]\n\n')
    
    # Write positions
    f.write('    # Positions for each instance\n')
    f.write('    point3f[] positions = [\n')
    for i, char in enumerate(characters):
        pos = char['translate']
        comma = ',' if i < len(characters) - 1 else ''
        f.write(f'        ({pos[0]}, {pos[1]}, {pos[2]}){comma}\n')
    f.write('    ]\n\n')
    
    # Write orientations (convert quatd to quath)
    f.write('    # Orientations (quaternions)\n')
    f.write('    quath[] orientations = [\n')
    for i, char in enumerate(characters):
        if char['orient']:
            q = char['orient']
            comma = ',' if i < len(characters) - 1 else ''
            f.write(f'        ({q[0]}, {q[1]}, {q[2]}, {q[3]}){comma}\n')
        else:
            comma = ',' if i < len(characters) - 1 else ''
            f.write(f'        (1, 0, 0, 0){comma}\n')
    f.write('    ]\n\n')
    
    # Write scales
    f.write('    # Scales\n')
    f.write('    float3[] scales = [\n')
    for i, char in enumerate(characters):
        if char['scale']:
            s = char['scale']
            comma = ',' if i < len(characters) - 1 else ''
            f.write(f'        ({s[0]}, {s[1]}, {s[2]}){comma}\n')
        else:
            comma = ',' if i < len(characters) - 1 else ''
            f.write(f'        (1, 1, 1){comma}\n')
    f.write('    ]\n\n')
    
    # Write prototype indices
    f.write('    # Prototype indices\n')
    f.write('    int[] protoIndices = [\n')
    for i, char in enumerate(characters):
        key = (char['prop_ref'], char['anim_ref'], char['skel_name'])
        proto_idx = prototype_map[key]
        comma = ',' if i < len(characters) - 1 else ''
        f.write(f'        {proto_idx}{comma}\n')
    f.write('    ]\n\n')
    
    # Write prototype definitions
    f.write('    # Prototype definitions\n')
    for proto in prototype_list:
        proto_name = proto['proto_name']
        anim_name = proto['anim_ref'].replace('.usd', '')
        f.write(f'    def "{proto_name}" (\n')
        f.write('        instanceable = true\n')
        f.write('        prepend references = [\n')
        f.write(f'            @../Assets/People/Props/{proto["prop_ref"]}@,\n')
        f.write(f'            @../Assets/People/Animations/{proto["anim_ref"]}@\n')
        f.write('        ]\n')
        f.write('    )\n')
        f.write('    {\n')
        # Temporarily removing SkelBindingAPI to test if models appear
        # if proto['skel_name']:
        #     f.write(f'        over "{proto["skel_name"]}" (\n')
        #     f.write('            prepend apiSchemas = ["SkelBindingAPI"]\n')
        #     f.write('        )\n')
        #     f.write('        {\n')
        #     # Animation source - use absolute path within the PointInstancer
        #     f.write(f'            rel skel:animationSource = </PeopleInstancer/{proto_name}/{anim_name}>\n')
        #     f.write('        }\n')
        f.write('    }\n\n')
    
    f.write('}\n')

print(f"Generated PointInstancer file: {output_file}")
print(f"Total instances: {len(characters)}")
print(f"Unique prototypes: {len(prototype_list)}")

