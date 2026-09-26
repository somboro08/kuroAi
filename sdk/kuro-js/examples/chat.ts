import { KuroAI } from "@kuroai/sdk";

const client = new KuroAI({ apiKey: process.env.KUROAI_API_KEY! });
const response = await client.chat.completions.create({ model: "gpt-5", messages: [{ role: "user", content: "Bonjour KuroAI" }] });
if (!(Symbol.asyncIterator in Object(response))) console.log(response.choices[0]?.message.content);
