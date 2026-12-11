#!/usr/bin/env bun
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { spawn, execFileSync } from "node:child_process";

// Claude Code Stop hook: reads the last assistant reply aloud, in Japanese.
// The Japanese strings below are spoken (or steer the Japanese voice), so
// they stay in Japanese on purpose.

// 1. Toggle: exit quietly unless the flag file exists
if (!existsSync("/tmp/cc-voice-on")) process.exit(0);

// 2. Read transcript_path from the Stop hook's stdin
const { transcript_path } = JSON.parse(readFileSync(0, "utf-8")) as {
  transcript_path: string;
};

// 3. Scan the JSONL transcript for the last assistant text
let last = "";
for (const line of readFileSync(transcript_path, "utf-8").trim().split("\n")) {
  let e: any;
  try { e = JSON.parse(line); } catch { continue; }
  if (e.isSidechain) continue; // skip subagent messages
  const msg = e.message;
  if (msg?.role !== "assistant") continue;
  if (typeof msg.content === "string") last = msg.content;
  else if (Array.isArray(msg.content)) {
    const t = msg.content.filter((b: any) => b.type === "text").map((b: any) => b.text);
    if (t.length) last = t.join("\n");
  }
}
if (!last) process.exit(0);

// 4. Strip Markdown and code (code read aloud is painful, so it is skipped).
//    The replacement is spoken, so it stays in Japanese ("code omitted").
const speech = last
  .replace(/```[\s\S]*?```/g, " コードは省略します。 ")
  .replace(/`([^`]+)`/g, "$1")
  .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
  .replace(/[*_#>|`-]/g, " ")
  .replace(/\s+/g, " ")
  .trim();

if (!speech) process.exit(0);

// Long replies: read only the start, cut at a sentence end ("。" is the
// Japanese full stop), and say that the rest was skipped. Spoken text, kept
// in Japanese ("the rest is omitted").
let text = speech;
if (text.length > 300) {
  const head = text.slice(0, 280);
  const cut = Math.max(head.lastIndexOf("。"), head.lastIndexOf("."));
  text = (cut > 80 ? head.slice(0, cut + 1) : head) + " 以下は省略します。";
}

// 5. Stop any previous playback so readings do not overlap
const stopPlayback = () => {
  for (const p of ["say", "afplay"]) {
    try { execFileSync("pkill", ["-x", p]); } catch {}
  }
};

// 6. Fallback: macOS say (Japanese voice Kyoko, Enhanced if installed; faster rate)
const speakWithSay = () => {
  let voice = "Kyoko";
  try {
    const voices = execFileSync("say", ["-v", "?"], { encoding: "utf-8" });
    if (voices.includes("Kyoko (Enhanced)")) voice = "Kyoko (Enhanced)";
  } catch {}
  stopPlayback();
  spawn("say", ["-v", voice, "-r", "230", text], { detached: true, stdio: "ignore" }).unref();
};

// 7. Synthesize with OpenAI TTS and play with afplay; fall back to say on failure
const apiKey = process.env.OPENAI_API_KEY;
if (!apiKey) { speakWithSay(); process.exit(0); }

try {
  const res = await fetch("https://api.openai.com/v1/audio/speech", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${apiKey}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      model: "gpt-4o-mini-tts",
      voice: "shimmer",
      input: text,
      // Voice style prompt, kept in Japanese so the model speaks natural,
      // fast Japanese (a bright, high-pitched, energetic voice giving concise
      // developer-assistant reports).
      instructions:
        "とても高いトーンの明るく元気な女性の声で、非常に速い早口の日本語で話してください。アニメの元気なキャラクターのような高い声で、開発アシスタントとして簡潔に報告するトーンで。",
      response_format: "mp3",
    }),
    signal: AbortSignal.timeout(15_000),
  });
  if (!res.ok) throw new Error(`TTS API ${res.status}`);
  const audio = Buffer.from(await res.arrayBuffer());
  const out = "/tmp/cc-voice-speech.mp3";
  writeFileSync(out, audio);
  stopPlayback();
  spawn("afplay", ["-r", "1.25", out], { detached: true, stdio: "ignore" }).unref();
} catch {
  speakWithSay();
}
