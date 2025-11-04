# AI Training for Younite AI Orchestrator

This directory contains tools for training/fine-tuning the AI model used by the Younite AI Orchestrator extension.

## 📖 New to AI Training? Start Here!

**👉 See [QUICKSTART.md](QUICKSTART.md) for a complete step-by-step guide!**

This covers:
- Installing Ollama
- Training your first model
- Using it in your application
- Troubleshooting

## Quick Start

### Option 1: Using Batch File (Easiest)

From the project root, run:

```batch
starttraining.bat
```

Or use the alias:

```batch
startai.bat
```

### Option 2: Direct Python Script

```batch
cd kit-app-template-main
python tools\ai_training\train.py
```

## Architecture

The system separates training data from runtime location data:

- **`poi_index.json`** (runtime): Contains positions, descriptions, names, tags, and aliases for all POIs. Loaded by the orchestrator at runtime.
- **`examples.jsonl`** (training): Contains user queries mapped to `poi_id` values. The AI learns to map natural language to POI IDs only.
- **`catalog.json`** (reference): Lightweight reference catalog with IDs, names, tags, and aliases for training context (no positions/descriptions).

**Flow:**
1. User query → AI returns `poi_id`
2. System looks up `poi_id` in `poi_index.json` to get position and description
3. System navigates to position and displays description

## Training Data

Training examples are stored in `source/data/ai_training/examples.jsonl`.

Each line is a JSON object with:
- `input`: User's natural language input
- `response`: The expected AI response
  - `poi_id`: POI identifier (string or null)
  - `should_move`: Boolean indicating if user wants to navigate (true) or get info (false)
  - `text`: Optional text response for unknown queries (when poi_id is null)
- `lang`: Language code (optional)

### Examples

**Navigation query:**
```json
{"input": "Show me Gothia Towers", "response": {"poi_id": "poi-gothia-towers", "should_move": true}, "lang": "en"}
```

**Information query:**
```json
{"input": "Tell me about the arena", "response": {"poi_id": "poi-skandinavium", "should_move": false}, "lang": "en"}
```

**Unknown query:**
```json
{"input": "What's the weather?", "response": {"poi_id": null, "text": "I'm a tour guide for Gothenburg. I can help you explore locations..."}, "lang": "en"}
```

**Note:** Training examples only contain `poi_id` references. Positions and descriptions are stored in `poi_index.json` and loaded at runtime by the orchestrator. The system automatically selects the appropriate tool (`go_to` or `describe_location`) based on `should_move`.

## Supported Providers

### Ollama (Default)

Ollama is the default provider. It's free, runs locally, and perfect for development.

**Prerequisites:**
1. Install Ollama from https://ollama.ai
2. Pull a base model: `ollama pull llama3.1`

**Training:**
```batch
starttraining.bat ollama
```

Or with a specific model:
```batch
starttraining.bat ollama llama3.2
```

**Using the trained model:**
After training, the model will be named `{base_model}-younite` (e.g., `llama3.1-younite`).

Set the environment variable:
```batch
set MODEL=llama3.1-younite
```

Then restart your application.

### OpenAI

OpenAI fine-tuning requires an API key and costs money, but can produce higher quality results.

**Prerequisites:**
1. Get an OpenAI API key
2. Set environment variable: `set OPENAI_API_KEY=your_key_here`

**Training:**
```batch
starttraining.bat openai
```

**Using the trained model:**
1. Wait for fine-tuning to complete (check status at https://platform.openai.com/finetune)
2. Once complete, get your fine-tuned model name (e.g., `ft:gpt-4o-mini-2024-...`)
3. Set environment variable: `set MODEL=ft:gpt-4o-mini-2024-...`
4. Restart your application

## Adding More Training Examples

Edit `source/data/ai_training/examples.jsonl` and add one example per line:

```json
{"input": "Your user input here", "tool_call": {"tool": "tool_name", "arguments": {...}}, "lang": "en"}
```

Then run training again to incorporate the new examples.

## Output Files

Converted training files are saved to `tools/ai_training/output/`:
- `Modelfile` - For Ollama training
- `openai_training.jsonl` - For OpenAI fine-tuning

## Troubleshooting

### "Python is not installed"
Install Python 3.8+ from https://www.python.org and add it to your PATH.

### "ollama command not found"
Install Ollama from https://ollama.ai and ensure it's in your PATH.

### "OPENAI_API_KEY not set"
Set the environment variable:
```batch
set OPENAI_API_KEY=your_key_here
```

### Training fails
- Check that your training examples file is valid JSONL
- Ensure you have enough examples (at least 10-20 recommended)
- For OpenAI: Check that you have sufficient API credits

## Advanced Usage

### Convert Only (No Training)

To just convert the files without starting training:

```batch
python tools\ai_training\train.py --convert-only
```

### Custom Paths

```batch
python tools\ai_training\train.py --examples path\to\examples.jsonl --output-dir path\to\output
```

### Manual Ollama Training

If automatic training fails, you can create the model manually:

```batch
ollama create llama3.1-younite -f tools\ai_training\output\Modelfile
```

