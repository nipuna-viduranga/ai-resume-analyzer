import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

def test_api():
    key = os.getenv("GEMINI_API_KEY")
    print(f"Testing API Key: {key[:10]}...")
    
    if not key or "PLACEHOLDER" in key:
        print("ERROR: API Key is missing in .env")
        return

    try:
        genai.configure(api_key=key)
        model = genai.GenerativeModel('gemini-1.5-flash')
        print("Connecting to Gemini...")
        response = model.generate_content("Hello, system check. Reply with 'Success' if you can read this.")
        print(f"Response from AI: {response.text}")
        print("\n✅ API KEY IS WORKING!")
    except Exception as e:
        print(f"\n❌ API KEY FAILED!")
        print(f"Error details: {e}")
        print("\nPossible reasons:")
        print("1. The key is incorrect.")
        print("2. You are in a restricted region (e.g. some EU countries, UK, or China).")
        print("3. Generative Language API is not enabled in your Google Cloud/AI Studio project.")

if __name__ == "__main__":
    test_api()
