"""
Unified LLM abstraction layer.
Routes generate(prompt) calls to the configured provider: Gemini, Kimi, or Ollama.
API keys are read from environment variables — never hardcoded.
"""

import os


def generate(prompt: str, provider: str, ollama_model: str = "llama3") -> str:
    """
    Generate text from the configured LLM provider.

    Args:
        prompt: The full prompt to send.
        provider: One of "gemini", "kimi", "ollama".
        ollama_model: Model name for Ollama (ignored for other providers).

    Returns:
        The generated text response.
    """
    if provider == "gemini":
        return _generate_gemini(prompt)
    elif provider == "kimi":
        return _generate_kimi(prompt)
    elif provider == "ollama":
        return _generate_ollama(prompt, ollama_model)
    else:
        raise ValueError(f"Unknown LLM provider: '{provider}'. Use 'gemini', 'kimi', or 'ollama'.")


def _generate_gemini(prompt: str) -> str:
    """Generate via Google Generative AI (Gemini) free tier."""
    import google.generativeai as genai

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "GEMINI_API_KEY environment variable not set. "
            "Get a free key at https://aistudio.google.com/app/apikey"
        )

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-2.0-flash")
    response = model.generate_content(prompt)
    return response.text


def _generate_kimi(prompt: str) -> str:
    """Generate via Kimi (Moonshot) using their OpenAI-compatible API."""
    from openai import OpenAI

    api_key = os.environ.get("KIMI_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "KIMI_API_KEY environment variable not set. "
            "Get a key at https://platform.moonshot.cn/"
        )

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.moonshot.cn/v1",
    )

    response = client.chat.completions.create(
        model="moonshot-v1-8k",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
    )
    return response.choices[0].message.content


def _generate_ollama(prompt: str, model: str) -> str:
    """Generate via a local Ollama instance."""
    import ollama

    response = ollama.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response["message"]["content"]
