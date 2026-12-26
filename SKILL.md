---
name: execution-model-footer
description: Windows 上在每轮 Codex 聊天的最终回复末尾标注本轮最近一次已完成响应的服务端模型 ID。适用于简短问答及用户要求标注执行模型时。
---

在其他工具工作完成后、发送最终回复前运行一次以下只读查询。若用户严格限定输出格式，跳过查询和标注。

```powershell
$root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
python -I (Join-Path $root 'skills\execution-model-footer\scripts\current_model.py')
```

正文后空一行，末行只写一次“执行模型：”并用行内代码标注返回的模型 ID。
若结果为 UNKNOWN、无法执行或不明确，只写“执行模型：无法确认”。不得依据配置、选择器、自述、历史结果或日志中的模型字段猜测。

只标注聊天最终回复，不标注进度、代码、文档或代写内容。不得为查询额外请求模型，不得导出原始跟踪信息。

v1.1.0 使用当前活动轮次的响应 ID（resp_ 或 UUID）匹配本机过滤器从 Responses WebSocket 或 HTTP SSE 事件中取得的 response.completed.response.model。最终文本在查询后才生成，不能保证最后一次生成使用相同模型。升级后需要重启对应实例才能加载新过滤器。
