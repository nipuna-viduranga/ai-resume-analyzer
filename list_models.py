import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

def list_allowed_models():
    key = os.getenv("GEMINI_API_KEY")
    print(f"Checking models for key: {key[:10]}...")
    
    try:
        genai.configure(api_key=key)
        print("Available models:")
        for m in genai.list_models():
            if 'generateContent' in m.supported_generation_methods:
                print(f"- {m.name}")
        print("\nIf the list above is empty, your API key does not have 'Generative Language API' enabled.")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    list_allowed_models()
