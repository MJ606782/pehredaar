import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(api_key=os.environ["TFY_API_KEY"], base_url=os.environ["TFY_BASE_URL"])
r = client.chat.completions.create(
    model="groq/openai-gpt-oss-120b",
    messages=[{"role": "user", "content": "Say hello in 5 words."}],
)
print(r.choices[0].message.content)