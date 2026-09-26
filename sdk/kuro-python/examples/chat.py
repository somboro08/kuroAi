import os
from kuroai import KuroAI

client = KuroAI(api_key=os.environ["KUROAI_API_KEY"])
completion = client.chat.completions.create(model="gpt-5", messages=[{"role": "user", "content": "Bonjour KuroAI"}])
print(completion.choices[0].message.content)
