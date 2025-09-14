# LLM Provider Support

DroidAgent now supports both OpenAI and Google Gemini as LLM providers. You can easily switch between them or use them interchangeably.

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

This will install both `openai` and `google-generativeai` packages.

### 2. Set API Keys

Set the appropriate environment variables:

```bash
# For OpenAI
export OPENAI_API_KEY="your-openai-api-key"

# For Gemini
export GOOGLE_API_KEY="your-google-api-key"
```

Or create a `.env` file:

```
OPENAI_API_KEY=your-openai-api-key
GOOGLE_API_KEY=your-google-api-key
```

## Usage

### Method 1: Using Configuration

```python
from droidagent.config import agent_config, PROVIDER_OPENAI, PROVIDER_GEMINI

# Use OpenAI
agent_config.set_provider(PROVIDER_OPENAI)
print(f"Using model: {agent_config.actor_model}")  # gpt-4o

# Use Gemini
agent_config.set_provider(PROVIDER_GEMINI)
print(f"Using model: {agent_config.actor_model}")  # gemini-1.5-pro
```

### Method 2: Direct Model Specification

```python
from droidagent.model import get_next_assistant_message

# Use OpenAI model directly
response = get_next_assistant_message(
    system_message="You are a helpful assistant.",
    user_messages=["Hello!"],
    model="gpt-4o"  # OpenAI model
)

# Use Gemini model directly
response = get_next_assistant_message(
    system_message="You are a helpful assistant.",
    user_messages=["Hello!"],
    model="gemini-1.5-pro"  # Gemini model
)
```

## Available Models

### OpenAI Models

- `gpt-4o` (default for OpenAI)
- `gpt-4-turbo`
- `gpt-3.5-turbo-0125`
- `gpt-3.5-turbo-16k-0613`

### Gemini Models

- `gemini-2.0-flash-lite` (default for Gemini)
- `gemini-1.5-flash` (legacy)
- `gemini-1.5-pro` (legacy)

## Features

### Supported Features by Provider

| Feature              | OpenAI | Gemini      |
| -------------------- | ------ | ----------- |
| Text Generation      | ✅     | ✅          |
| Vision (Images)      | ✅     | ✅          |
| Function Calling     | ✅     | ✅ Enhanced |
| Conversation History | ✅     | ✅          |
| Usage Tracking       | ✅     | ✅          |

### Function Calling

**OpenAI**: Full support for function calling with structured responses.

**Gemini**: Enhanced support with automatic text-to-function parsing:

- Gemini responses are automatically parsed to extract function calls
- If parsing fails, returns the text response as-is
- Uses Gemini exclusively without fallback to other providers

## Example

See `example_llm_providers.py` for a complete working example.

```bash
python example_llm_providers.py
```

## Migration from OpenAI-only

If you're upgrading from a version that only supported OpenAI:

1. **No code changes required** - existing code will continue to work with OpenAI
2. **Optional**: Add Gemini support by setting the provider or using Gemini model names
3. **Backward compatible**: All existing configurations and saved states will work

## Troubleshooting

### Common Issues

1. **Import Error for Gemini**

   ```
   ImportError: google-generativeai package is required for Gemini support
   ```

   **Solution**: Install the package: `pip install google-generativeai`

2. **API Key Not Found**

   ```
   Exception: Failed to initialize Gemini client
   ```

   **Solution**: Set the `GOOGLE_API_KEY` environment variable

3. **Function Calling with Gemini**
   ```
   Warning: Function calling not fully supported with Gemini
   ```
   **Note**: This is expected. Gemini will return text responses instead of structured function calls.

### Performance Considerations

- **OpenAI**: Generally faster for function calling and structured outputs
- **Gemini**: Often more cost-effective for simple text generation
- **Vision**: Both providers support vision, but with different APIs

## Configuration

The provider can be set at runtime or saved in the agent configuration:

```python
# Runtime configuration
agent_config.set_provider(PROVIDER_GEMINI)

# This will be saved in agent_config.json
agent_config.save()
```

When loading a saved configuration, the provider will be restored automatically.
