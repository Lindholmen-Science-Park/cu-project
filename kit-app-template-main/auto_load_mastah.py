#!/usr/bin/env python3
"""
Auto-load script for USD Composer to load mastah.usda on startup.
This script is executed when USD Composer starts up via the --exec flag.
"""

import asyncio
import omni.usd
import omni.kit.app
import os
from pathlib import Path

async def open_mastah_stage():
    """Open the mastah.usda file automatically on startup."""
    try:
        # Wait for the USD context to be ready
        await omni.kit.app.get_app().next_update_async()
        
        # Get the USD context
        usd_context = omni.usd.get_context()
        
        # Construct the path to mastah.usda relative to this script
        script_dir = Path(__file__).parent
        mastah_path = script_dir / "source" / "data" / "mastah.usda"
        
        # Convert to absolute path and normalize
        mastah_path = mastah_path.resolve()
        
        print(f"Auto-loading USD file: {mastah_path}")
        
        # Check if file exists
        if not mastah_path.exists():
            print(f"ERROR: USD file not found at {mastah_path}")
            return False
            
        # Wait a bit more for the context to be fully ready
        await asyncio.sleep(1.0)
        
        # Open the stage asynchronously
        result, error = await usd_context.open_stage_async(
            str(mastah_path), 
            load_set=omni.usd.UsdContextInitialLoadSet.LOAD_ALL
        )
        
        if error:
            print(f"ERROR: Failed to open stage: {error}")
            return False
        else:
            print("SUCCESS: mastah.usda loaded automatically!")
            return True
            
    except Exception as e:
        print(f"ERROR: Exception occurred while loading mastah.usda: {e}")
        return False

# Schedule the async function to run
asyncio.ensure_future(open_mastah_stage())
