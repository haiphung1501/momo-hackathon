import openai
import time
import os
import json
from openai import OpenAI
from dotenv import load_dotenv

from .config import agent_config, PROVIDER_OPENAI, PROVIDER_GEMINI
from .utils.logger import Logger

load_dotenv()

# Initialize OpenAI client
openai_client = OpenAI()

# Initialize Gemini client (will be imported when needed)
gemini_client = None

TIMEOUT = 60
MAX_TOKENS = 500
MAX_RETRY = 1000
TEMPERATURE = 0.6

logger = Logger(__name__)


def _get_gemini_client():
    """Initialize and return Gemini client"""
    global gemini_client
    if gemini_client is None:
        try:
            import google.generativeai as genai
            genai.configure(api_key=os.environ.get("GOOGLE_API_KEY"))
            gemini_client = genai
        except ImportError:
            raise ImportError("google-generativeai package is required for Gemini support. Install with: pip install google-generativeai")
        except Exception as e:
            raise Exception(f"Failed to initialize Gemini client: {e}")
    return gemini_client


def _parse_function_call_from_text(text, functions):
    """Parse function call from Gemini's text response"""
    if not text or not functions:
        return None
    
    import re
    
    # Create a mapping of function names to function definitions
    function_map = {func["function"]["name"]: func for func in functions}
    
    # Try to find function calls in the text using various patterns
    patterns = [
        # Pattern 1: "function_name(arg1=value1, arg2=value2)"
        r'(\w+)\s*\(\s*([^)]+)\s*\)',
        # Pattern 2: "Call function_name with arg1=value1, arg2=value2"
        r'Call\s+(\w+)\s+with\s+([^.\n]+)',
        # Pattern 3: "Use function_name(arg1=value1, arg2=value2)"
        r'Use\s+(\w+)\s*\(\s*([^)]+)\s*\)',
        # Pattern 4: JSON-like format
        r'"function":\s*"(\w+)"[^}]*"arguments":\s*"([^"]*)"',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for match in matches:
            if len(match) == 2:
                func_name, args_str = match
                
                # Check if this function exists in our function list
                if func_name in function_map:
                    try:
                        # Parse arguments
                        args = _parse_function_arguments(args_str)
                        
                        # Validate arguments against function schema
                        if _validate_function_arguments(func_name, args, function_map[func_name]):
                            return {
                                "id": f"call_{func_name}_{hash(text)}",
                                "type": "function",
                                "function": {
                                    "name": func_name,
                                    "arguments": json.dumps(args)
                                }
                            }
                    except Exception as e:
                        logger.debug(f"Failed to parse arguments for {func_name}: {e}")
                        continue
    
    return None


def _parse_function_arguments(args_str):
    """Parse function arguments from string"""
    args = {}
    
    # Handle different argument formats
    if "=" in args_str:
        # Format: "arg1=value1, arg2=value2"
        pairs = args_str.split(",")
        for pair in pairs:
            if "=" in pair:
                key, value = pair.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"\'')
                
                # Try to convert to appropriate type
                if value.lower() in ["true", "false"]:
                    args[key] = value.lower() == "true"
                elif value.isdigit():
                    args[key] = int(value)
                elif value.replace(".", "").isdigit():
                    args[key] = float(value)
                else:
                    args[key] = value
    else:
        # Format: "value1, value2" - try to match with function parameters
        values = [v.strip().strip('"\'') for v in args_str.split(",")]
        # This is a simplified approach - in practice, you'd need the function schema
        for i, value in enumerate(values):
            args[f"arg_{i}"] = value
    
    return args


def _validate_function_arguments(func_name, args, function_def):
    """Validate function arguments against function definition"""
    try:
        required_params = function_def["function"]["parameters"]["properties"]
        
        # Check if all required parameters are present
        for param_name, param_def in required_params.items():
            if param_name not in args:
                # Check if parameter is required
                if param_def.get("required", False):
                    return False
        
        return True
    except Exception:
        return True  # If validation fails, assume it's valid


class APIUsageManager:
    usage = {}
    response_time = {}

    @classmethod
    def record_usage(cls, model, usage):
        if model not in cls.usage:
            cls.usage[model] = {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            }
        
        # Handle different usage formats (OpenAI vs Gemini)
        if isinstance(usage, dict):
            if "prompt_tokens" in usage:
                cls.usage[model]["prompt_tokens"] += usage["prompt_tokens"]
                cls.usage[model]["completion_tokens"] += usage["completion_tokens"]
                cls.usage[model]["total_tokens"] += usage["total_tokens"]
            elif "promptTokenCount" in usage:  # Gemini format
                cls.usage[model]["prompt_tokens"] += usage["promptTokenCount"]
                cls.usage[model]["completion_tokens"] += usage["candidatesTokenCount"]
                cls.usage[model]["total_tokens"] += usage["totalTokenCount"]
        else:
            # OpenAI object format
            cls.usage[model]["prompt_tokens"] += usage.prompt_tokens
            cls.usage[model]["completion_tokens"] += usage.completion_tokens
            cls.usage[model]["total_tokens"] += usage.total_tokens

    @classmethod
    def record_response_time(cls, model, response_time):
        if model not in cls.response_time:
            cls.response_time[model] = []
        cls.response_time[model].append(response_time)


def stringify_prompt(prompt):
    prompt_str = ""

    prompt_str += f'\n*** System:\n{prompt["system_message"]}\n'

    for user_message, assistant_message in prompt["conversation"]:
        prompt_str += f"\n*** User:\n{user_message}\n"
        if assistant_message is not None:
            prompt_str += f"\n*** Assistant:\n{assistant_message}\n"

    return prompt_str


def zip_messages(system_message, user_messages, assistant_messages):
    conversation = list(zip(user_messages, assistant_messages))
    if len(user_messages) == len(assistant_messages) + 1:
        conversation.append((user_messages[-1], None))
    return {"system_message": system_message, "conversation": conversation}


def get_next_assistant_message(
    system_message,
    user_messages,
    assistant_messages=[],
    functions=[],
    model="gpt-3.5-turbo-16k-0613",
    max_tokens=MAX_TOKENS,
    function_call_option=None,
    base64_image=None,
):
    """Provider-agnostic function to get assistant message from either OpenAI or Gemini"""
    # Determine provider based on model name or config
    if model.startswith("gemini-") or agent_config.llm_provider == PROVIDER_GEMINI:
        return _get_gemini_assistant_message(
            system_message, user_messages, assistant_messages, functions, 
            model, max_tokens, function_call_option, base64_image
        )
    else:
        return _get_openai_assistant_message(
            system_message, user_messages, assistant_messages, functions, 
            model, max_tokens, function_call_option, base64_image
        )


def _get_openai_assistant_message(
    system_message,
    user_messages,
    assistant_messages=[],
    functions=[],
    model="gpt-3.5-turbo-16k-0613",
    max_tokens=MAX_TOKENS,
    function_call_option=None,
    base64_image=None,
):
    # If model is gpt-3.5-turbo-16k-0613 but the tokens in the prompt are less than 4000 tokens, use gpt-3.5-turbo-0613 instead
    if (
        model == "gpt-3.5-turbo-16k-0613"
        and len(
            stringify_prompt(
                zip_messages(system_message, user_messages, assistant_messages)
            )
        )
        < 8000
    ):  # approximately 4000 tokens
        model = "gpt-3.5-turbo-0613"
        logger.info(f"Using {model} instead of gpt-3.5-turbo-16k-0613")

    if (
        model == "gpt-4-0613"
        and len(
            stringify_prompt(
                zip_messages(system_message, user_messages, assistant_messages)
            )
        )
        > 16000
    ):  # approximately 8000 tokens
        model = "gpt-3.5-turbo-16k-0613"
        logger.info(f"Using {model} instead of gpt-4-0613 (context limit exceeded)")

    start_time = time.time()

    messages = [{"role": "system", "content": system_message}]
    if len(user_messages) != len(assistant_messages) + 1:
        with open("errored_prompt.txt", "w") as f:
            f.write(
                stringify_prompt(
                    zip_messages(system_message, user_messages, assistant_messages)
                )
            )

        raise ValueError(
            "Number of user messages should be one more than the number of assistant messages: refer to `errored_prompt.txt`"
        )
    for user_message, assistant_message in zip(user_messages[:-1], assistant_messages):
        if not isinstance(user_message, str):
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": user_message["tool_call_id"],
                    "name": user_message["name"],
                    "content": user_message["return_value"],
                }
            )
        else:
            messages.append({"role": "user", "content": user_message})

        if not isinstance(assistant_message, str):
            messages.append(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [assistant_message],
                }
            )
        else:
            messages.append({"role": "assistant", "content": assistant_message})

    function_name = None
    user_message = user_messages[-1]
    if not isinstance(user_messages[-1], str) and "tool_call_id" in user_message:
        messages.append(
            {
                "role": "tool",
                "tool_call_id": user_message["tool_call_id"],
                "name": user_message["name"],
                "content": user_message["return_value"],
            }
        )
    else:
        # If base64_image is provided, add a vision message
        if base64_image is not None:
            # Compose a multimodal message: text + image
            content = []
            if isinstance(user_message, str):
                content.append({"type": "text", "text": user_message})
            else:
                # fallback: treat as text
                content.append({"type": "text", "text": str(user_message)})
            for image in base64_image:
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{image}", "detail": "low"},
                })
            messages.append({"role": "user", "content": content})
        else:
            messages.append({"role": "user", "content": user_message})

    response = None
    for _ in range(MAX_RETRY):
        try:
            if len(functions) > 0:
                if function_call_option is not None:
                    response = openai_client.chat.completions.create(
                        model=model,
                        temperature=TEMPERATURE,
                        max_tokens=max_tokens,
                        tools=functions,
                        tool_choice=function_call_option,
                        messages=messages,
                        timeout=TIMEOUT,
                    )
                else:
                    response = openai_client.chat.completions.create(
                        model=model,
                        temperature=TEMPERATURE,
                        max_tokens=max_tokens,
                        tools=functions,
                        messages=messages,
                        timeout=TIMEOUT,
                    )
            else:
                response = openai_client.chat.completions.create(
                    model=model,
                    temperature=TEMPERATURE,
                    max_tokens=max_tokens,
                    messages=messages,
                    timeout=TIMEOUT,
                )
        except (
            openai.APITimeoutError,
            openai.APIConnectionError,
            openai.InternalServerError,
            openai.RateLimitError,
        ):
            logger.info(f"OpenAI API request errored. Retrying...")
            time.sleep(3)
            continue
        except KeyboardInterrupt as e:
            raise e
        except Exception as e:
            with open("errored_prompt.txt", "w") as f:
                f.write(
                    stringify_prompt(
                        zip_messages(system_message, user_messages, assistant_messages)
                    )
                )
            raise e

        break

    if response is None:
        raise TimeoutError("OpenAI API request errored multiple times")

    APIUsageManager.record_usage(model, response.usage)
    APIUsageManager.record_response_time(model, time.time() - start_time)

    response_message = response.choices[0].message
    tool_calls = response_message.tool_calls

    if tool_calls:
        return {
            "id": tool_calls[0].id,
            "type": tool_calls[0].type,
            "function": {
                "name": tool_calls[0].function.name,
                "arguments": tool_calls[0].function.arguments,
            },
        }

    return response_message.content.strip()


def get_vision_assistant_message(
    system_message,
    user_messages,
    assistant_messages=[],
    functions=[],
    model="gpt-4-turbo-2024-04-09",
    max_tokens=MAX_TOKENS,
    base64_image=[],
):
    """Provider-agnostic function to get vision assistant message from either OpenAI or Gemini"""
    # Determine provider based on model name or config
    if model.startswith("gemini-") or agent_config.llm_provider == PROVIDER_GEMINI:
        return _get_gemini_vision_assistant_message(
            system_message, user_messages, assistant_messages, functions, 
            model, max_tokens, base64_image
        )
    else:
        return _get_openai_vision_assistant_message(
            system_message, user_messages, assistant_messages, functions, 
            model, max_tokens, base64_image
        )


def _get_openai_vision_assistant_message(
    system_message,
    user_messages,
    assistant_messages=[],
    functions=[],
    model="gpt-4-turbo-2024-04-09",
    max_tokens=MAX_TOKENS,
    base64_image=[],
):
    start_time = time.time()

    messages = [{"role": "system", "content": system_message}]
    # if len(user_messages) != len(assistant_messages) + 1:
    #     with open('errored_prompt.txt', 'w') as f:
    #         f.write(stringify_prompt(zip_messages(system_message, user_messages, assistant_messages)))

    #     raise ValueError('Number of user messages should be one more than the number of assistant messages: refer to `errored_prompt.txt`')
    # for user_message, assistant_message in zip(user_messages[:-1], assistant_messages):
    #     if not isinstance(user_message, str):
    #         messages.append({"role": "tool", "tool_call_id": user_message['tool_call_id'], "name": user_message['name'], "content": user_message['return_value']})
    #     else:
    #         messages.append({"role": "user", "content": user_message})

    #     if not isinstance(assistant_message, str):
    #         messages.append({"role": "assistant", "content": None, "tool_calls": [assistant_message]})
    #     else:
    #         messages.append({"role": "assistant", "content": assistant_message})

    # function_name = None
    # user_message = user_messages[-1]
    # if not isinstance(user_messages[-1], str):
    #     messages.append({"role": "tool", "tool_call_id": user_message['tool_call_id'], "name": user_message['name'], "content": user_message['return_value']})
    # else:
    #     messages.append({"role": "user", "content": user_message})
    import os

    api_key = os.environ["OPENAI_API_KEY"]
    images_messages = []git

    for image, text in zip(base64_image, user_messages):

        images_messages.append({"type": "text", "text": text})
        images_messages.append(
            {
                "type": "image_url",
            }
        )

    messages.append({"role": "user", "content": images_messages})
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    payload = {"model": model, "messages": messages, "max_tokens": MAX_TOKENS}

    response = None
    for _ in range(MAX_RETRY):
        try:
            import requests

            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers=headers,
                json=payload,
            )

        except (
            openai.APITimeoutError,
            openai.APIConnectionError,
            openai.InternalServerError,
            openai.RateLimitError,
        ):
            logger.info(f"OpenAI API request errored. Retrying...")
            time.sleep(3)
            continue
        except KeyboardInterrupt as e:
            raise e
        except Exception as e:
            raise e

        break

    if response is None:
        raise TimeoutError("OpenAI API request errored multiple times")

    response = response.json()
    print(response)
    try:
        APIUsageManager.record_usage(model, response["usage"])
    except KeyError:
        pass
    APIUsageManager.record_response_time(model, time.time() - start_time)

    try:
        response_message = response["choices"][0]["message"]
    except KeyError:
        pass

    ret_data = ""
    try:
        ret_data = response_message["content"].strip()
    except KeyError:
        pass

    return ret_data


def _get_gemini_assistant_message(
    system_message,
    user_messages,
    assistant_messages=[],
    functions=[],
    model="gemini-2.0-flash-lite",
    max_tokens=MAX_TOKENS,
    function_call_option=None,
    base64_image=None,
):
    """Gemini-specific implementation of get_next_assistant_message"""
    genai = _get_gemini_client()
    start_time = time.time()
    
    # Convert messages to Gemini format
    history = []
    for user_msg, assistant_msg in zip(user_messages[:-1], assistant_messages):
        if isinstance(user_msg, str):
            history.append({"role": "user", "parts": [user_msg]})
        else:
            # Handle tool calls
            history.append({"role": "user", "parts": [f"Tool call result: {user_msg.get('return_value', '')}"]})
        
        if isinstance(assistant_msg, str):
            history.append({"role": "model", "parts": [assistant_msg]})
        else:
            # Handle function calls
            func_name = assistant_msg.get("function", {}).get("name", "")
            func_args = assistant_msg.get("function", {}).get("arguments", "{}")
            history.append({"role": "model", "parts": [f"Function call: {func_name}({func_args})"]})
    
    # Prepare the current message
    current_message = user_messages[-1]
    if isinstance(current_message, str):
        message_parts = [current_message]
    else:
        message_parts = [f"Tool call result: {current_message.get('return_value', '')}"]
    
    # Add images if provided
    if base64_image:
        for image_data in base64_image:
            import base64
            image_bytes = base64.b64decode(image_data)
            message_parts.append({
                "mime_type": "image/png",
                "data": image_bytes
            })
    
    # Create the model
    gemini_model = genai.GenerativeModel(
        model_name=model,
        generation_config=genai.types.GenerationConfig(
            temperature=TEMPERATURE,
            max_output_tokens=max_tokens,
        )
    )
    
    # Prepare the full prompt
    full_prompt = f"{system_message}\n\n"
    
    # Add function calling instructions if functions are provided
    if functions and function_call_option != "none":
        function_names = [func["function"]["name"] for func in functions]
        full_prompt += f"""
IMPORTANT: You must respond with a function call in one of these formats:
1. function_name(arg1=value1, arg2=value2)
2. Call function_name with arg1=value1, arg2=value2

Available functions: {', '.join(function_names)}

"""
    
    for msg in history:
        if msg["role"] == "user":
            full_prompt += f"User: {msg['parts'][0]}\n"
        else:
            full_prompt += f"Assistant: {msg['parts'][0]}\n"
    
    full_prompt += f"User: {message_parts[0] if message_parts else ''}\n"
    
    response = None
    for _ in range(MAX_RETRY):
        try:
            if len(message_parts) == 1 and not base64_image:
                # Text-only message
                response = gemini_model.generate_content(full_prompt)
            else:
                # Multimodal message
                response = gemini_model.generate_content(message_parts)
            
            if response.usage_metadata:
                APIUsageManager.record_usage(model, {
                    "promptTokenCount": response.usage_metadata.prompt_token_count,
                    "candidatesTokenCount": response.usage_metadata.candidates_token_count,
                    "totalTokenCount": response.usage_metadata.total_token_count,
                })
            
            APIUsageManager.record_response_time(model, time.time() - start_time)
            
            # Handle function calling (Gemini doesn't have native function calling like OpenAI)
            if functions and function_call_option != "none":
                # Try to parse function call from text response
                function_call = _parse_function_call_from_text(response.text, functions)
                if function_call:
                    return function_call
                # If parsing fails, just return the text response as-is
            
            return response.text.strip() if response.text else ""
            
        except Exception as e:
            logger.info(f"Gemini API request errored: {e}. Retrying...")
            time.sleep(3)
            continue
    
    if response is None:
        raise TimeoutError("Gemini API request errored multiple times")


def _get_gemini_vision_assistant_message(
    system_message,
    user_messages,
    assistant_messages=[],
    functions=[],
    model="gemini-2.0-flash-lite",
    max_tokens=MAX_TOKENS,
    base64_image=[],
):
    """Gemini-specific implementation of get_vision_assistant_message"""
    genai = _get_gemini_client()
    start_time = time.time()
    
    # Create the model
    gemini_model = genai.GenerativeModel(
        model_name=model,
        generation_config=genai.types.GenerationConfig(
            temperature=TEMPERATURE,
            max_output_tokens=max_tokens,
        )
    )
    
    # Prepare multimodal content
    content_parts = [system_message]
    
    # Add conversation history
    for user_msg, assistant_msg in zip(user_messages[:-1], assistant_messages):
        if isinstance(user_msg, str):
            content_parts.append(f"User: {user_msg}")
        if isinstance(assistant_msg, str):
            content_parts.append(f"Assistant: {assistant_msg}")
    
    # Add current user message
    current_message = user_messages[-1] if user_messages else ""
    if isinstance(current_message, str):
        content_parts.append(f"User: {current_message}")
    
    # Add images
    for image_data in base64_image:
        import base64
        image_bytes = base64.b64decode(image_data)
        content_parts.append({
            "mime_type": "image/png",
            "data": image_bytes
        })
    
    response = None
    for _ in range(MAX_RETRY):
        try:
            response = gemini_model.generate_content(content_parts)
            
            if response.usage_metadata:
                APIUsageManager.record_usage(model, {
                    "promptTokenCount": response.usage_metadata.prompt_token_count,
                    "candidatesTokenCount": response.usage_metadata.candidates_token_count,
                    "totalTokenCount": response.usage_metadata.total_token_count,
                })
            
            APIUsageManager.record_response_time(model, time.time() - start_time)
            
            return response.text.strip() if response.text else ""
            
        except Exception as e:
            logger.info(f"Gemini Vision API request errored: {e}. Retrying...")
            time.sleep(3)
            continue
    
    if response is None:
        raise TimeoutError("Gemini Vision API request errored multiple times")
