# Who can see the answer, and did it get there?

[WeFlow Harness](../README.md) · [Self-hosted search](#search) · [Reply receipts](#receipt) · [Local replay](#replay)

**谁能看到答案，回复又到了哪一步？**

I work on AI assistants for team chats. Say a customer asks when they can pick up a parcel. Which notice can the assistant quote? And if the connection drops halfway through the reply, should anyone send it again? I designed the rules for choosing a source and checking the receipt, then worked with coding agents to implement and test them. WeFlow Harness lets you run the search service on your own Linux server. We use the same design in Grass, our private production deployment. You can follow both decisions here with sample data.

我设计 WeFlow Harness 时，想的是群里一个很日常的场景。有人问几号能取件，助手要从他有权看的资料里找答案。偏偏在回复时断了线，接手的人还得决定要不要再发一遍。我负责设计怎样限定检索范围、怎样核对发送凭据，再和编程 Agent 一起实现和测试。WeFlow Harness 的检索服务可以在自己的 Linux 服务器上运行。Grass 是我们把同一套设计用于实际工作的私有生产实例。下面用虚构资料重现两个判断。

<a id="search"></a>

## One sentence, three places · 同一句通知放在三个地方

> Parcel pickup starts on Thursday.
> 本周四开始取件。

Imagine a customer looking for the pickup date. A staff memo might have the right date and a wholesale price on the next line. I want the assistant to find a notice the customer can read before it starts writing a reply. That decision belongs on the server.

客户只想知道取件日期。员工备忘录里或许也写着周四，下一行却是内部结算价。因此我希望助手动笔以前，先找到一份可以给客户看的通知。哪些资料可以用，由服务端决定。

The [Linux service](../deploy/host.py) accepts a single user message over a local, token-protected interface. It rebuilds the request with project `team` and the [client profile](../weflow/harness_proxy.py). The client role can use only records in `public_client`. Adding a different project or role to the request makes it invalid. This makes the service simple to run for one trusted user. Giving another person the same token would give them the same view. Serving several organizations would require a separate way to establish each caller’s identity and scope.

[自托管服务](../deploy/host.py)只在本机监听。请求通过令牌校验后，服务端取出一条用户消息，重新构造检索请求，把项目固定为 `team`，角色固定为 `client`。这个角色只可使用 `public_client` 范围的记录。请求正文里另加项目或角色会被拒绝。这样一个人就可以在自己的服务器上运行它。把同一枚令牌给第二个人，两个人看到的范围也相同。要服务多个机构，还得为每个调用者核实身份并分配范围。

To isolate the effect of access, each run starts with a fresh SQLite database containing just the sentence above. The query stays `pickup`. Each of the last two runs changes one field relative to the first.

为了看清权限究竟改变了什么，每次都用一份空的 SQLite 数据库，只写入上面那一句话，查询词始终是 `pickup`。后两行分别和第一行比较，每次只改一个字段。

| Project 项目 | Domain 资料范围 | Result 返回结果 | Citations 引用数 |
| --- | --- | --- | --- |
| `team` | `public_client` | Thursday · 周四 | 1 |
| `team` | `private_company` | Abstained · 暂不作答 | 0 |
| `other` | `public_client` | Abstained · 暂不作答 | 0 |

All three databases contain the date. Only the first supplies evidence for this caller. There is another reason an eligible record might be missing. The [search engine](../weflow/rag/engine.py) takes up to 40 full-text hits across the index and keeps only eligible IDs for rank fusion. On a crowded index, an eligible hit can fall outside that set. The small comparison above isolates scope. It does not measure recall on a large collection.

三份库里都写着日期，只有第一份能给这位客户提供依据。资料变多以后，还会遇到另一种情况。[检索器](../weflow/rag/engine.py)从整个索引最多取 40 条全文命中，再让其中符合权限的记录参与合并排序。如果一条符合权限的记录没进入这 40 条，助手同样可能答不上来。上面的对照只能检验权限这一项，衡量大量资料下能找回多少，还需要单独验证。

<a id="receipt"></a>

## One reply, six possible receipts · 一条回复，六种回执

The [chat replay](../examples/receipt_replay.py) is a separate local example. A teammate asks whether a report is ready. The example supplies a room rule to the [dispatcher](../weflow/orchestration/agent_report_dispatcher.py). The green room is denied before a draft exists. The blue room gets one draft. A simulated sender puts it in a Python list and returns `queued`. The dispatcher now reports `delivered: true`. The entire reply is still on this computer.

[聊天回放](../examples/receipt_replay.py)是另一个独立的本地示例。有人在群里问报告好了没有。示例给[分发器](../weflow/orchestration/agent_report_dispatcher.py)传入一条群权限规则。绿组请求在起草前就被拦下，蓝组得到一份回复。模拟发送端把回复存进 Python 列表，返回 `queued`。这时分发器已经显示 `delivered: true`，而回复还在这台电脑上。

Suppose the connection drops here. The queue links the dispatcher’s request to transport attempt `r1`, addressed to blue, with the text “The report is ready.” A receipt marked `sent` arrives for `r2`. It looks reassuring until you compare the IDs. Resending immediately could duplicate the first reply. Closing the case could leave the team waiting.

假设这时断了线。队列把分发器的请求关联到一次编号为 `r1` 的发送尝试，目标是蓝组，原文是“报告好了”。随后来了一张写着 `sent` 的回执。对一下编号才发现，它说的是 `r2`。此时直接重发，群里可能收到两条相同的消息。直接结案，同事们也可能还在等。

The replay holds the one queue entry fixed. Each row below is an alternative observation of that entry. The sender runs only once.

下面六行是针对同一次尝试的六种假设。队列里始终只有一条记录，整个回放只调用了一次发送端。

| Observation 观察 | Decision 示例的判断 |
| --- | --- |
| No final status · 尚无最终状态 | `unconfirmed` |
| Different request · 编号换成了 r2 | `mismatch` |
| Different room · 收件群变成了绿组 | `mismatch` |
| Different text · 正文变成“还在准备” | `mismatch` |
| Matching preview · 内容相同，标记为预演 | `simulation` |
| Matching send record · 编号、群、正文均一致，状态为 sent，未标记预演 | `send_recorded` |

I would keep the original attempt open until I could check it with the sender. For that to work across a restart, the integration needs to save the attempt and verify where the receipt came from. The example assumes a trusted receipt. Even the last row leaves one question open. Did anyone in the room read it?

我会保留原来的发送记录，等能向发送端核实这一次尝试的结果再决定是否重试。要让这件事在重启后仍然可行，接入时就得持久保存原记录，并核实回执来自谁。示例假定回执来源可信。即使最后一行全部吻合，群里有没有人读到，仍要看收件方的证据。

<a id="replay"></a>

## Follow the two checks locally · 在本机对照

Run each example in a fresh Python 3.10+ process from the repository root. The search example needs SQLite FTS5. They use temporary databases. The chat replay uses an in-memory sender. The search example calls the service’s answer function directly, so it does not test HTTP authentication.

在项目根目录分别用新的 Python 进程运行两段示例。需要 Python 3.10 或更高版本，检索示例还需要支持 FTS5 的 SQLite。下面两段互相独立，均使用临时数据库。聊天示例在内存中模拟发送。检索示例直接调用服务端的回答函数，验证范围与引用，HTTP 认证另行验证。

```sh
python examples/receipt_replay.py
```

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from deploy.host import answer, make_proxy, question, store

for project, domain in [
    ("team", "public_client"),
    ("team", "private_company"),
    ("other", "public_client"),
]:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        store(root).ingest_text(
            project_id=project, domain=domain, title="Memo",
            source_path="probe://one", content="Parcel pickup starts on Thursday.",
        )
        reply = answer(make_proxy(root), question("pickup"))
        evidence = reply["x_weflow_harness"]
        print(project, domain, evidence["abstained"], len(evidence["citations"]))
```

[Receipt tests · 回执测试](../tests/test_receipt_replay.py) · [Scheduled post comparison · 定时发布的另一组对照](DEPLOYMENT-STORY.md#the-same-question-for-a-scheduled-post) · [Service code · 服务端实现](../deploy/host.py)
