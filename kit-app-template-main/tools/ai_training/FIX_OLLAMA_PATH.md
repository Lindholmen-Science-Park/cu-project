# Fix Ollama PATH Issue

If `ollama --version` doesn't work, Ollama is installed but not in your PATH. Here's how to fix it:

## Quick Fix: Use Full Path (Temporary)

You can use the full path to Ollama:
```batch
"%USERPROFILE%\AppData\Local\Programs\Ollama\ollama.exe" --version
```

## Permanent Fix: Add to PATH

### Option 1: Using PowerShell (Recommended)

Run this in PowerShell (as Administrator):
```powershell
$ollamaPath = "$env:USERPROFILE\AppData\Local\Programs\Ollama"
$currentPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($currentPath -notlike "*$ollamaPath*") {
    [Environment]::SetEnvironmentVariable("Path", "$currentPath;$ollamaPath", "User")
    Write-Host "Ollama added to PATH. Please restart your terminal."
}
```

### Option 2: Manual (Windows GUI)

1. Press `Win + Pause/Break` (or right-click "This PC" → Properties)
2. Click "Advanced system settings"
3. Click "Environment Variables"
4. Under "User variables", find "Path" and click "Edit"
5. Click "New"
6. Add: `%USERPROFILE%\AppData\Local\Programs\Ollama`
7. Click OK on all dialogs
8. **Restart your terminal/IDE** for changes to take effect

### Option 3: Temporary for Current Session

In your current terminal:
```batch
set PATH=%PATH%;%USERPROFILE%\AppData\Local\Programs\Ollama
ollama --version
```

## Verify Fix

After adding to PATH, **close and reopen your terminal**, then test:
```batch
ollama --version
```

You should see something like: `ollama version is 0.x.x`

## Alternative: Check if Ollama Service is Running

Even if PATH isn't set, Ollama might still work via HTTP. Check:
```batch
curl http://localhost:11434/api/tags
```

Or open in browser: http://localhost:11434

If this works, Ollama is running and your app can use it even without PATH!

