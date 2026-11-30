# Evidence Entry Schema

> 来源快照：导入自用户提供的 nxs-video-knowledge（2026-11-25）。文内审阅与验证状态属于原研究；本轮整合未重新观看视频或进行游戏实测。原 work/... 为来源研究资产路径，不是本技能运行依赖。

Use one durable entry per video and one claim record per distinct mechanism. Do not copy a transcript wholesale into the skill; keep concise original notes and timestamped source pointers.

## Video record

```yaml
bvid: BV...
url: https://www.bilibili.com/video/BV.../
uploader_name: 逆天神域服务器
uploader_id: 312998134
title: ...
upload_date: YYYY-MM-DD
series_and_part: ...
duration_seconds: ...
discovered_at: YYYY-MM-DD
review_state: metadata only | transcript reviewed | video reviewed | unavailable
access_notes: ...
chapters: []
technical_topics: []
reviewed_ranges: []
unreviewed_ranges: []
source_files_or_urls: []
```

## Technical claim record

```yaml
topic: ...
claim: concise original explanation
claim_type: creator statement | independent derivation | proposed adaptation
source_video: BV...
source_timestamp: MM:SS-MM:SS
evidence: short passage or exact metadata field
target_edition_and_version: ...
assumptions: []
command_context: ...
validation: metadata checked | math checked | parser checked | game tested | untested
limits: []
related_topics: []
```

Mark the target version as unknown when the video does not establish it. A correct mathematical derivation does not validate a game's numeric precision or implementation. A successful command parser check does not prove runtime behavior. For game tests, record the world/version, input cases, observed results, and any multiplayer or coordinate edge cases that matter.

When reconciling videos, retain historical behavior and version context. Later videos may correct earlier ones; do not erase the distinction or apply a later command to an older runtime without checking.
