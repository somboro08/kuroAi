import { KuroAI } from "@kuroai/sdk";

const client = new KuroAI({ apiKey: process.env.KUROAI_API_KEY! });
const response = await client.chat.completions.create({ model: "gpt-5", messages: [{ role: "user", content: "Raconte une phrase." }], stream: true });
if (Symbol.asyncIterator in Object(response)) {
  for await (const chunk of response) process.stdout.write(chunk.choices[0]?.delta.content ?? "");
}
