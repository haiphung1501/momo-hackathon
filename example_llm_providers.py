#!/usr/bin/env python3
"""
Example script demonstrating how to use both OpenAI and Gemini providers
with the DroidAgent system.

Before running this script, make sure you have:
1. OPENAI_API_KEY environment variable set (for OpenAI)
2. GOOGLE_API_KEY environment variable set (for Gemini)
3. Installed dependencies: pip install -r requirements.txt
"""

import os
from droidagent.config import agent_config, PROVIDER_OPENAI, PROVIDER_GEMINI
from droidagent.model import get_next_assistant_message

def test_openai_provider():
    """Test OpenAI provider"""
    print("=== Testing OpenAI Provider ===")
    
    # Set provider to OpenAI
    agent_config.set_provider(PROVIDER_OPENAI)
    print(f"Provider set to: {agent_config.llm_provider}")
    print(f"Actor model: {agent_config.actor_model}")
    
    # Test a simple conversation
    system_message = "You are a helpful assistant."
    user_messages = ["Hello! What is 2+2?"]
    assistant_messages = []
    
    try:
        response = get_next_assistant_message(
            system_message=system_message,
            user_messages=user_messages,
            assistant_messages=assistant_messages,
            model=agent_config.actor_model
        )
        print(f"OpenAI Response: {response}")
    except Exception as e:
        print(f"OpenAI Error: {e}")
    
    print()

def test_gemini_provider():
    """Test Gemini provider"""
    print("=== Testing Gemini Provider ===")
    
    # Set provider to Gemini
    agent_config.set_provider(PROVIDER_GEMINI)
    print(f"Provider set to: {agent_config.llm_provider}")
    print(f"Actor model: {agent_config.actor_model}")
    
    # Test a simple conversation
    system_message = "You are a helpful assistant."
    user_messages = ["Hello! What is 2+2?"]
    assistant_messages = []
    
    try:
        response = get_next_assistant_message(
            system_message=system_message,
            user_messages=user_messages,
            assistant_messages=assistant_messages,
            model=agent_config.actor_model
        )
        print(f"Gemini Response: {response}")
    except Exception as e:
        print(f"Gemini Error: {e}")
    
    print()

def main():
    """Main function to run both tests"""
    print("DroidAgent LLM Provider Test")
    print("=" * 40)
    
    # Check environment variables
    openai_key = os.environ.get("OPENAI_API_KEY")
    google_key = os.environ.get("GOOGLE_API_KEY")
    
    print(f"OpenAI API Key: {'✓ Set' if openai_key else '✗ Not set'}")
    print(f"Google API Key: {'✓ Set' if google_key else '✗ Not set'}")
    print()
    
    if not openai_key and not google_key:
        print("Error: No API keys found. Please set OPENAI_API_KEY and/or GOOGLE_API_KEY environment variables.")
        return
    
    # Test OpenAI if key is available
    if openai_key:
        test_openai_provider()
    else:
        print("Skipping OpenAI test - no API key found")
        print()
    
    # Test Gemini if key is available
    if google_key:
        test_gemini_provider()
    else:
        print("Skipping Gemini test - no API key found")
        print()
    
    print("Test completed!")

if __name__ == "__main__":
    main()
