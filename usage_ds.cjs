// Read exactly one local DSH stream. No transcript text crosses stdout.
"use strict";
const fs = require("node:fs");
const z = require("node:zlib");
const path = require("node:path");
const [, , filename, session, workspace] = process.argv;
try {
  const raw = z.zstdDecompressSync(fs.readFileSync(filename), {maxOutputLength: 128*1024*1024});
  const sum = {steps:0, missing:0, calls:0, errors:0, acl_errors:0,
    new_input:0, cached_input:0, cache_write:0, output:0, total:0};
  let header = false;
  for (const line of raw.toString("utf8").split("\n")) {
    if (!line.trim()) continue;
    const row = JSON.parse(line);
    if (!header) {
      if (row.type !== "session" || row.id !== session ||
          path.normalize(row.cwd).toLowerCase() !== path.normalize(workspace).toLowerCase()) {
        throw Error();
      }
      header = true;
      continue;
    }
    if (row.type === "session") throw Error();
    if (row.type === "tool/call") sum.calls++;
    if (row.type === "tool/result" && row.data.message.isError) {
      sum.errors++;
      if (/grantWrite|Windows ACL/i.test(JSON.stringify(row.data.message.content))) sum.acl_errors++;
    }
    if (row.type === "step/end") sum.steps++;
    if (row.type !== "assistant/message" && row.type !== "assistant/attempt") continue;
    const u = row.data.usage || {};
    const parts = [u.inputTokens,u.cacheReadTokens,u.cacheWriteTokens,u.outputTokens];
    if (parts.some(n => !Number.isSafeInteger(n) || n < 0) ||
        parts.reduce((a,b) => a+b,0) !== u.totalTokens) {
      sum.missing++;
      continue;
    }
    sum.new_input += u.inputTokens;
    sum.cached_input += u.cacheReadTokens;
    sum.cache_write += u.cacheWriteTokens;
    sum.output += u.outputTokens;
    sum.total += u.totalTokens;
  }
  if (!header) throw Error();
  process.stdout.write(JSON.stringify(sum));
} catch {
  process.exitCode = 1;
}
