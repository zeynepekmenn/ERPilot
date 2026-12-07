import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.getenv("BULUTISTAN_API_KEY"),
    base_url=os.getenv("BULUTISTAN_BASE_URL"),
)

try:
    models = client.models.list()

    print("\n===== AVAILABLE MODELS =====\n")

    for model in models.data:
        print(model.id)

except Exception as e:
    print("\nERROR:")
    print(e)