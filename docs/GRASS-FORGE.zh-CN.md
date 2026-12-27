# 你问“上次审过的片子在哪”，助手该先查什么？

[控制台](https://1235357.github.io/weflow-harness/team.html) · [中英文述职讲解](INTERVIEW.zh-CN.md) · [对应源码](RUNTIME-MAP.md) · [部署](SELF-HOST.zh-CN.md)

把时间往回拨一天。团队看过第二版，提了一条修改意见。今天剪辑师已经把第三版放到了同一个预览地址。现在你在群里说“把上次审过的片子找出来，开头还得短一点”。假如助手很快贴回一个能打开的链接，所有人都有可能在谈不同的画面。

第一件事是找回上一次审核所指的东西。去制作系统找原任务、镜头和导出记录，确认审核对应的版本。然后用这次取回的文件检查内容是否仍与审核记录匹配。有权打开的人还要实际播放。只有走到这里，大家才知道“开头”指谁的开头。现在再把“短一点”记成对这份成片的反馈，就不会误改第三版。

![审核记录和版本](figures/team-zh.svg)

## 一条消息，为什么要走两套系统？

Grass 守着对话。它先看消息所在的群、发送人的身份和说话对象。有人引用同事的发言，引用里即使写了“请执行”，也只说明同事当时说过这句话。群里刚出现一条撤回提示，更没有必要把它交给模型。真正需要查资料时，能看到哪些项目、能调用什么工具，由接入策略决定。

Forge 管理已经获准交给工作端的事。只读查询可以直接找原有任务。若需要另做一次工作，就要把委托内容、项目、发起人和允许交付的东西定下来，再把批准和这份委托绑定在一起。授权也会变化。即使审批记录还在，派单前发现审批人已经失去权限，系统也应该停下来。[这两个分支](TEAM-RUNTIME.md)可以在本机分别复现。

## 群里没动静，先别重发

想象两次断线。第一次，请求还没到工作端。第二次，工作端已写入任务，回信却在路上丢了。提问的人看到的都是空白。只盯着聊天窗口，无论等多少秒都分不清这两种情况。

```mermaid
sequenceDiagram
    participant C as Chat
    participant G as Grass
    participant F as Forge
    participant W as Worker
    C->>G: Message M1 · find the reviewed cut
    G->>G: Scope, policy, approval
    G->>F: Dispatch D1
    F->>W: Store task T1
    F--xG: Acknowledgement lost
    G->>F: Lookup D1
    F-->>G: T1 and its current attempt
    W-->>G: Result for T1
    G->>G: Review the result
    G->>C: Reply R1
    C-->>G: Match R1, room and text
    C->>G: Message M2 · include the date
    G->>G: Child of M1, new approval
```

打开控制台，选择 **Dispatch**，再展开事件记录。找到 `ack_blocked` 里的派单编号。第一次查询记录为 `lookup_missing`，它只说明当时没找到。继续看 `verified`，原任务已经出现。示例故意把工作端写入和回信拆开。重新打开数据库之后，原派单编号还能找回那份工作。[工单代码](../weflow/orchestration/team_workflow.py)用两个不同的字段保留这层关系。

回到群里还要过另一关。发送队列接受一条草稿，可以返回成功。这时把收据的目标改成另一个群，即使状态仍写着 `sent`，原案仍停在 `awaiting_receipt`。请求编号、群和正文都核对无误，才会写下 `send_recorded`。要知道一个人是否看过，还有待对方确认。

## 把“看起来一样”做成可以推翻的实验

[文件核验命令](INSPECT-DELIVERY.md)附带一个很小的例子。准备一份只有 11 个字节的文本，内容为 `Demo cut v2`。现在只把最后一个字符改成 3。文件名、长度、目录以及执行状态都可以不动。只检查文件是否存在或长度是否相同，两个版本都会过。对比文件摘要才能看到 `size_match=true` 和 `hash_match=false` 同时出现。

程序需要两份分开取得的依据。先从任务服务读回执行编号和状态，与清单核对，再检查实际文件。倘若清单和状态都来自同一个抄错的来源，两份材料仍可能互相一致。文字样例能验证文件匹配的判断，真实成片仍需回到制作系统核实来源、项目归属和播放权限。

## 为什么助手会回复自己？

假设助手刚发出“第二版已经审过”。客户端把它重新显示了一次，末尾多了一段引用。如果网关只看整条文本或新生成的编号，看上去就像出现了一个新问题。另一个同事赶来，引用这句话并在前面加上“把日期也带上”。这一次确实需要继续处理。

```mermaid
flowchart LR
    A[群里再次出现消息] --> B[把正文与引用尾部分开]
    B --> C{同群最近发出的内容与正文匹配吗}
    C -->|匹配| D[暂存为疑似回声]
    C -->|不匹配| E[按身份和受话人重新判断]
    E --> F[接收新请求]
```

打开[回声过滤的实现](../weflow/wechat/echo.py)。同一账号和群里，最近两小时至多取 200 条发送中、部分发出或已发送的记录。屏幕上可能只剩一段带着“更多”的气泡，所以程序也会比较分段、提及前缀和长度。短句引用助手时要特别小心，同事可能正好复述了助手的话。命中只说明值得暂缓，单凭文字无法确定发言人。[复现实验](ECHO.md)还展示了怎样沿旧消息补读。

引用也会错位。鼠标移到原消息之前，群里可能刚好又滚过一行。公开版提供[窗口和引用检查](../weflow/wechat/desktop_checks.py)，用新的窗口观察重新找唯一目标，再核对预览。看不清就停下来。另一条独立路径处理[中文事件流](MCP-EVENTS.md)。即使一个汉字的字节被拆进不同数据块，解码器也会等字符拼齐再解析，随后核对这份响应对应的请求编号。

<a id="reconnect"></a>

## 重连时，怎样把六条消息交给一个人处理？

假设你刚接班，群里有六条消息。第一条要求开会前发预览，距今已有 35 分钟，超过这个样例的半小时处理时限。第二条是进群通知。接下来的 M3 和 M4 开头都是“好了吗？”M3 和助手刚才发出的内容相同，先放在一边。M4 带着对助手的引用，说明有可能是人在追问。若把重复的几个字一概删掉，剪辑师就会漏看这条追问。

余下两条都以“请确认”开头。一条问片头字幕，一条问审片日期。只知道同事已经回过一句，能把这两件事都划掉吗？[切换回执](https://1235357.github.io/weflow-harness/reconnect.html)看看。先选 **Title cards**，回执明确指向本群 M5，工单里留下 M4 和 M6。改成 **Review date**，消息一字未变，工单里却换成了 M4 和 M5。真正影响选择的是这份回执回答了谁。

<picture>
  <source media="(max-width: 760px)" srcset="figures/reconnect-zh-mobile.svg">
  <img src="figures/reconnect-zh.svg" alt="同群回复字幕时留下 M4 和 M6，同群回复日期时留下 M4 和 M5。错群回执不能排除二者。外部群无派单权限。">
</picture>

[可编辑 draw.io](figures/reconnect-zh.drawio) · [Excalidraw](figures/reconnect-zh.excalidraw) · [手机版](figures/reconnect-zh-mobile.svg) · [用运行结果重新绘图](../scripts/draw_reconnect.py)

### 如果刚登记完消息就断电，会丢单吗？

要看断在哪里。[第一笔事务](../weflow/wechat/reconnect.py)把账号、群、批次、消息摘要和每条取舍存进 `team-events.db`。当中只要一条冲突，整批回滚。接着，[服务层](../weflow/orchestration/team_service.py)把入选消息按顺序拼好，用最后一条入选消息作关联，在 `team-cases.db` 里查找或新建一张待审批工单。

两次写入之间停机，第一份库里就有“见过”，第二份却还没有“已开单”。如果随手换个批次号，每条都会被认作已经见过，待办依然是空的。这也是为什么接入端要先保存原始请求，直到确实拿到工单号。带着原批次和原文重试，程序直接取回上次的决定，补完第二次写入。若第二次写入也早已成功，就返回同一个工单的当前状态。

在仓库根目录运行 `python3 -I -B -S examples/reconnect.py`。每组用独立的临时库，第二次打开时把时钟推进一小时。对照 `case_id`、`after_id` 和 `count`。前三组各留一张工单，第四组没有派单权限，两次编号都是空值，数量也为零。页面里的四组结果来自程序运行。切换按钮只读取这四份记录。

### 哪些信息需要接入方保证？

生产端还能结合上下文、引用和历史摘要判断问题是否有人接手。开源样例采用明确的关联编号。只有同群、时间更晚、状态为 `sent` 且准确指向原消息的记录才能排除一个问题。发送一半时，屏幕可能已经出现文字，应该防止回声，问题却仍要保留。在此处能验证的是样例记录之间的关系。真人是否读到、答复是否解决问题，还得看接入渠道和当事人的反馈。

[用命令行真的写入一张本地工单](RECONNECT.md#follow-a-real-local-transaction) · [两次写入和恢复时序](RECONNECT.md#what-survives-a-crash) · [并发和故障测试](../tests/test_reconnect_inbox.py)

## 一台服务器上亲手走一遍

<a id="operate"></a>
```sh
printf '%s\n' '{"action":"receive","room":"internal","message_id":"demo-1","text":"Find the reviewed cut."}' | python3 -I deploy/host.py team
printf '%s\n' '{"action":"list"}' | python3 -I deploy/host.py team
```

按[中文部署](SELF-HOST.zh-CN.md)装好后，执行上面两行。第一行进入 `pending_approval`。再运行相同命令，仍会得到同一案号。把 `room` 换成 `external`，则在接入端得到 `worker_denied`。把它改回 `internal`，保留编号但更换正文，程序会拒绝这次冲突。这样就能分清相同输入重放、权限限制和编号误用。

[控制台的完整操作表](RUNTIME-MAP.md#operate)列出后续命令。单机模式由同一个操作者模拟各角色，默认不会连接任何真实账号。实机的身份映射、桌面应用和远程执行服务留在各自的部署环境里。工作端能否接到一项真实任务、是否按预期做完、消息最终到达谁手里，都要分别验证。
