#!/usr/bin/env bun
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { spawn, execFileSync } from "node:child_process";

// 1. トグル: フラグが無ければ黙って終了
if (!existsSync("/tmp/cc-voice-on")) process.exit(0);

// 2. Stop フックの stdin から transcript_path を取得
const { transcript_path } = JSON.parse(readFileSync(0, "utf-8")) as {
  transcript_path: string;
};

// 3. JSONL を走査して最後の assistant テキストを抽出
let last = "";
for (const line of readFileSync(transcript_path, "utf-8").trim().split("\n")) {
  let e: any;
  try { e = JSON.parse(line); } catch { continue; }
  if (e.isSidechain) continue; // サブエージェントの発話は読まない
  const msg = e.message;
  if (msg?.role !== "assistant") continue;
  if (typeof msg.content === "string") last = msg.content;
  else if (Array.isArray(msg.content)) {
    const t = msg.content.filter((b: any) => b.type === "text").map((b: any) => b.text);
    if (t.length) last = t.join("\n");
  }
}
if (!last) process.exit(0);

// 4. Markdown/コードを除去(コードの音読は苦痛なので飛ばす)
const speech = last
  .replace(/```[\s\S]*?```/g, " コードは省略します。 ")
  .replace(/`([^`]+)`/g, "$1")
  .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
  .replace(/[*_#>|`-]/g, " ")
  .replace(/\s+/g, " ")
  .trim();

if (!speech) process.exit(0);

// 長文は冒頭だけ読む(文の区切りで切り、続きがあることを伝える)
let text = speech;
if (text.length > 300) {
  const head = text.slice(0, 280);
  const cut = Math.max(head.lastIndexOf("。"), head.lastIndexOf("."));
  text = (cut > 80 ? head.slice(0, cut + 1) : head) + " 以下は省略します。";
}

// 5. 前回の読み上げを止めて重複を防ぐ
const stopPlayback = () => {
  for (const p of ["say", "afplay"]) {
    try { execFileSync("pkill", ["-x", p]); } catch {}
  }
};

// 6. フォールバック: macOS say (女性声 Kyoko 優先、話速もアップ)
const speakWithSay = () => {
  let voice = "Kyoko";
  try {
    const voices = execFileSync("say", ["-v", "?"], { encoding: "utf-8" });
    if (voices.includes("Kyoko (Enhanced)")) voice = "Kyoko (Enhanced)";
  } catch {}
  stopPlayback();
  spawn("say", ["-v", voice, "-r", "230", text], { detached: true, stdio: "ignore" }).unref();
};

// 7. OpenAI TTS で音声合成し afplay で再生。失敗時は say にフォールバック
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
