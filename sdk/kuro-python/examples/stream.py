import os
from kuroai import KuroAI

client = KuroAI(api_key=os.environ["KUROAI_API_KEY"])
for chunk in client.chat.completions.create(model="gpt-5", messages=[{"role": "user", "content": "Raconte une phrase."}], stream=True):
    text = chunk.choices[0].delta.get("content")
    if text:
        print(text, end="", flush=True)
print()
