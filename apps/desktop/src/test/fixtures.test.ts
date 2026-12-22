import { describe, expect, it } from "vitest";
import { conversations } from "../preview/conversations";
import {
  demoProviders,
  keyStateLabels,
  providerStateLabels,
  strategyLabels,
} from "../preview/providers";
import { buildUsageSnapshot, usageRanges } from "../preview/usage";

/** Contenuti inventati o troppo realistici da non lasciare nelle fixture. */
const bannedPatterns = [
  /Fatto:/i,
  /I test passano/i,
  /test superat/i,
  /pacchetti/i,
  /superati\s*·\s*\d+/i,
  /claude-sonnet/i,
  /gpt-6/i,
  /deepseek-v4/i,
  /gemini-3/i,
  /qwen3/i,
  /sk-ant/i,
  /sk-proj/i,
  /anthropic\.com/i,
  /openai\.com/i,
  /401 ripetut/i,
  /429, riprova/i,
];

function fixtureText(): string {
  const models = usageRanges.flatMap((range) => buildUsageSnapshot(range.id).models);
  return JSON.stringify({
    conversations,
    providers: demoProviders,
    models,
    labels: { ...providerStateLabels, ...keyStateLabels, ...strategyLabels },
  });
}

describe("fixture di esempio", () => {
  it("non contiene risultati inventati né nomi di modello/provider reali", () => {
    const text = fixtureText();
    for (const pattern of bannedPatterns) {
      expect(pattern.test(text), `pattern inatteso: ${pattern.source}`).toBe(false);
    }
  });

  it("usa nomi generici e dichiara l'esempio nei testi", () => {
    for (const model of buildUsageSnapshot("30d").models) {
      expect(model.name).toMatch(/^Modello di esempio \d$/);
      expect(model.id).toMatch(/^modello-esempio-\d$/);
    }
    for (const provider of demoProviders) {
      expect(provider.name).toMatch(/esempio/i);
      expect(provider.endpoint).toMatch(/esempio\.invalid|127\.0\.0\.1/);
      for (const key of provider.keys) {
        expect(key.masked).toMatch(/esempio/);
      }
    }
    for (const conversation of conversations) {
      for (const message of conversation.messages) {
        const calls = message.toolCalls ?? [];
        const text = [
          message.text,
          ...calls.map((call) => `${call.title} ${call.command ?? ""} ${call.output ?? ""}`),
        ].join(" ");
        expect(text).toMatch(/esempio/i);
      }
    }
  });
});
