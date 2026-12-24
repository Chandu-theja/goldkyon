// Reliable trigger for the data pipeline. GitHub's own scheduler skips or delays many runs (on
// 14 Dec nothing ran until after midnight IST), so this private Vercel schedule starts the GitHub
// workflow instead. Needs GH_DISPATCH_TOKEN (fine-grained token: this repo only, Actions read and
// write) in the Vercel project's environment variables; without it, it does nothing.
import { handleSchedule } from "@vercel/schedules";

const URL = "https://api.github.com/repos/Chandu-theja/goldkyon/actions/workflows/daily-build.yml/dispatches";

export const POST = handleSchedule(async (meta) => {
  const token = process.env.GH_DISPATCH_TOKEN;
  // fail loudly (an error in the Vercel schedule history) instead of silently doing nothing
  if (!token) throw new Error("GH_DISPATCH_TOKEN is not set in Vercel: the pipeline timer cannot start runs");
  const slot = meta.name === "pipeline-evening" ? "evening" : "intraday";
  const r = await fetch(URL, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "goldkyon-timer",
    },
    body: JSON.stringify({ ref: "main", inputs: { slot } }),
  });
  if (!r.ok) throw new Error(`GitHub dispatch failed: ${r.status} ${await r.text()}`);
  console.log(`dispatched ${slot} run (${meta.executionId})`);
});
