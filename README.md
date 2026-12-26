# execution-model-footer

**v1.1.0 · Windows x64**　[下载已打包的技能](https://github.com/2647199274-dotcom/execution-model-footer/releases/download/v1.1.0/execution-model-footer.zip)

给 Windows 版 Codex 的聊天回复加一行模型标注。工具按当前轮次的响应 ID 查找服务端报告的模型名称。没有匹配记录时显示「执行模型：无法确认」。

> 执行模型：`example-model`

这是一个非官方技能。它显示**查询时本轮最近一次已完成响应**的模型。最终回复在查询后才生成，可能使用另一个模型。若使用第三方网关，只能看到网关返回的名称，无法验证其背后的真实模型。

## 支持范围

支持 Codex Responses 的 WebSocket 和 HTTP SSE 事件。接受 `resp_` 格式和标准连字符 UUID，读取已完成事件里的 `response.model`。模型名可以带版本号、命名空间或标签。已验证 DeepSeek 官方 Responses 流的完成事件格式；其他供应商须由客户端提供相同的事件和响应 ID。未转换的 Chat Completions、Anthropic Messages、Gemini 原生协议均不直接解析。

从 v1.0.0 升级时，先完全关闭对应实例，再更新技能源码并运行下文命令，给 `-Check` 加上 `-Rebuild`。旧的过滤器进程不会热更新。自定义启动器用户请保留自己的启动配置。

## 安装

需要 Windows x64、Windows PowerShell 5.1、Python 3.10 或更高版本、.NET Framework 4.x 自带的 C# 编译器，以及支持 `CODEX_CLI_PATH` 的 Codex 桌面版。无须安装 Cockpit Tools。只使用网页版、macOS 或普通 CLI 时，本方案不适用。

1. 下载 ZIP 并解压。将包含 `SKILL.md` 的目录命名为 `execution-model-footer`，放到 `%USERPROFILE%\.codex\skills\` 下。自定义了 `CODEX_HOME` 时使用对应的 `skills` 目录。已有同名技能时请先备份。
2. 打开 Windows PowerShell，进行本地编译和 CLI 自检。仓库只提供源码，不附带预编译程序。

   ```powershell
   $root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
   $skill = Join-Path $root 'skills\execution-model-footer'
   & "$skill\scripts\Start-ModelFooter.ps1" -Check
   ```

3. 看到 CLI 版本号后，保存工作并完全退出 Codex，包括托盘中的实例。在同一个 PowerShell 窗口用下面的命令启动。以后需要标注时也从这个脚本启动。普通快捷方式可能不加载过滤器。

   ```powershell
   & "$skill\scripts\Start-ModelFooter.ps1"
   ```

4. 新开对话，输入「使用 $execution-model-footer，简单介绍一下自己」。希望每轮都生效时，可将下面一句追加到个人 Codex 目录的 `AGENTS.md`，保留原有内容。

   > 每轮聊天最终回复都使用 $execution-model-footer 标注执行模型，严格限定输出格式时除外。

## 运行原理和隐私

- 启动器只为子进程配置 CLI 路径。过滤器启动原有 codex.exe，为 app-server 启用 WebSocket 和 Responses SSE 诊断，并将标准错误流通过管道传入本地过滤器。原始诊断可能包含对话或其他敏感内容，请勿转储或分享。过滤器会丢弃其他诊断，因此排查客户端故障时建议恢复普通启动。
- 过滤器只提取已完成响应中的响应 ID 和模型 ID，每个进程最多保留 256 条映射，供同一 Windows 用户读取。脚本自身不把原始诊断写入文件，也不另发网络请求。Codex 自己的日志机制不受此保证覆盖。
- Python 查询器读取本地 sessions 目录的活动轮次记录来定位响应 ID。需要跟踪日志格式、响应字段和客户端版本兼容。若无法核实，就返回 UNKNOWN。

## 排查与卸载

- **离线测试**。完成编译后，在技能目录执行 `python -I -B tests/test_filter.py`。测试使用合成事件，不需要 API 密钥。

- **自检成功但仍无法确认**。自检只验证编译和 CLI 转发。请确认完全退出后重新用脚本启动，并在正在进行的对话中测试。空闲时单独运行查询脚本通常会得到 UNKNOWN。
- **自定义安装目录**。可给启动脚本传入 `-AppPath`（桌面程序）、`-CliPath`（原版 codex.exe）、`-ProfileRoot`（Codex 目录）和 `-AppDataPath`（可选的已有桌面用户数据目录）。升级源码后关闭应用并用 `-Rebuild -Check` 重新编译。
- **停止使用**。退出客户端后用原快捷方式启动。需要卸载时移除自己追加的 AGENTS.md 规则和该技能目录。无需更改系统环境变量。
