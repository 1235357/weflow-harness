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

## 一台服务器上亲手走一遍

<a id="operate"></a>
```sh
printf '%s\n' '{"action":"receive","room":"internal","message_id":"demo-1","text":"Find the reviewed cut."}' | python3 -I deploy/host.py team
printf '%s\n' '{"action":"list"}' | python3 -I deploy/host.py team
```

按[中文部署](SELF-HOST.zh-CN.md)装好后，执行上面两行。第一行进入 `pending_approval`。再运行相同命令，仍会得到同一案号。把 `room` 换成 `external`，则在接入端得到 `worker_denied`。把它改回 `internal`，保留编号但更换正文，程序会拒绝这次冲突。这样就能分清相同输入重放、权限限制和编号误用。

[控制台的完整操作表](RUNTIME-MAP.md#operate)列出后续命令。单机模式由同一个操作者模拟各角色，默认不会连接任何真实账号。实机的身份映射、桌面应用和远程执行服务留在各自的部署环境里。工作端能否接到一项真实任务、是否按预期做完、消息最终到达谁手里，都要分别验证。
