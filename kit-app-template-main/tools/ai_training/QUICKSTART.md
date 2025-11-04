# Quick Start Guide: Using Ollama AI with Younite

This guide will walk you through installing Ollama, training your custom model, and using it in your application.

## Step 1: Install Ollama

1. **Download Ollama:**
   - Go to https://ollama.ai
   - Download the Windows installer
   - Run the installer and follow the setup wizard

2. **Verify Installation:**
   Open a **NEW** command prompt (important - close and reopen) and run:
   ```batch
   ollama --version
   ```
   You should see the version number (e.g., `ollama version is 0.x.x`).
   
   **If it doesn't work:**
   - Close and reopen your terminal (PATH updates require a new session)
   - Or use the full path: `"%USERPROFILE%\AppData\Local\Programs\Ollama\ollama.exe" --version`
   - See `FIX_OLLAMA_PATH.md` for permanent PATH setup

3. **Download Base Model:**
   ```batch
   ollama pull llama3.1
   ```
   This downloads the base Llama 3.1 model (about 4.7GB). Wait for it to complete.

   **Alternative models you can use:**
   - `ollama pull llama3.2` (newer, may be better)
   - `ollama pull llama3.1:8b` (smaller, faster)
   - `ollama pull mistral` (alternative base model)

## Step 2: Train Your Custom Model

1. **Run Training:**
   From the project root directory, run:
   ```batch
   starttraining.bat
   ```
   
   Or specify a model:
   ```batch
   starttraining.bat ollama llama3.1
   ```

2. **What Happens:**
   - The script reads your training examples from `source/data/ai_training/examples.jsonl`
   - Converts them to Ollama Modelfile format
   - Creates a new model named `llama3.1-younite` (or `{your-model}-younite`)
   - This may take a few minutes

3. **Verify Training:**
   After training completes, test your model:
   ```batch
   ollama run llama3.1-younite
   ```
   Then try typing: "Show me Gothia Towers"
   
   You should see it respond with JSON like:
   ```json
   {"poi_id": "poi-gothia-towers", "should_move": true}
   ```
   
   Type `/bye` to exit the test.

## Step 3: Use in Your Application

### Option A: Set Environment Variable (Recommended)

1. **Set the Model Name:**
   In your command prompt before starting your app:
   ```batch
   set MODEL=llama3.1-younite
   ```
   
2. **Start Your Application:**
   ```batch
   startstream.bat
   ```
   (or whatever method you use to start your viewer)

3. **The AI will automatically use your trained model!**

### Option B: Set Permanently (Windows)

1. Open System Properties:
   - Press `Win + Pause/Break`
   - Click "Advanced system settings"
   - Click "Environment Variables"

2. Under "User variables", click "New":
   - Variable name: `MODEL`
   - Variable value: `llama3.1-younite`
   - Click OK

3. Restart your terminal/IDE for changes to take effect

### Option C: Check Current Model

Your orchestrator uses environment variables in this order:
- `MODEL` - Model name (default: `llama3.1`)
- `AI_PROVIDER` - Provider (default: `ollama`)
- `OLLAMA_BASE_URL` - Ollama server (default: `http://localhost:11434`)

You can check what model is being used by looking at the console output when your app starts - it will show the model name.

## Step 4: Test in Your Application

1. **Start Your Application:**
   Make sure Ollama is running (it should be running as a service after installation)

2. **Send a Chat Request:**
   Use your application's chat interface to test:
   - "Show me Gothia Towers" → Should navigate to Gothia Towers
   - "Tell me about Skandinavium" → Should describe Skandinavium
   - "What's the weather?" → Should give a helpful response

3. **Check Console Output:**
   Look for `[AI]` messages in your console to see what's happening.

## Troubleshooting

### "ollama command not found"
- Make sure Ollama is installed and in your PATH
- Restart your terminal after installing Ollama
- Try running `ollama --version` to verify

### "Connection refused" or "Can't connect to Ollama"
- Make sure Ollama is running: `ollama serve` (or it should auto-start)
- Check if Ollama is accessible: Open browser to http://localhost:11434
- Verify `OLLAMA_BASE_URL` environment variable if using custom server

### Model not found
- Make sure you trained the model: `starttraining.bat`
- Verify model exists: `ollama list` (should show `llama3.1-younite`)
- Check `MODEL` environment variable matches your model name

### AI returns wrong responses
- Retrain with more examples: Add more examples to `examples.jsonl`, then run `starttraining.bat` again
- Try a different base model: `starttraining.bat ollama llama3.2`
- Check console for error messages

### Model is too slow
- Use a smaller model: `ollama pull llama3.1:8b` then train with that
- Make sure you have enough RAM (8GB+ recommended)
- Close other applications

## Updating Your Model

If you add more training examples:

1. Edit `source/data/ai_training/examples.jsonl` - add more examples
2. Run training again: `starttraining.bat`
3. The model will be updated (or you can give it a new name)

**Note:** You may need to delete the old model first:
```batch
ollama rm llama3.1-younite
starttraining.bat
```

## Next Steps

- **Add more POIs:** Update `poi_index.json` and add corresponding training examples
- **Improve responses:** Add more training examples for better accuracy
- **Test different models:** Try `llama3.2`, `mistral`, or other Ollama models
- **Fine-tune:** Adjust training examples based on what works/doesn't work

## Quick Reference

```batch
# Install Ollama and base model
ollama pull llama3.1

# Train your custom model
starttraining.bat

# Test your model
ollama run llama3.1-younite

# Set environment variable
set MODEL=llama3.1-younite

# Start your app (with AI enabled)
startstream.bat
```

