# From a team message to a reviewed result

[Try the six-step replay](https://1235357.github.io/weflow-harness/team.html) · [中文技术走读](GRASS-FORGE.zh-CN.md) · [Source map](RUNTIME-MAP.md)

I build AI agents that help a team follow a piece of work from the original conversation to the result. In our private setup, Grass handles the conversation in WeChat and Forge keeps track of the work. I wanted someone to be able to ask, “Which cut did we review?” and then keep talking about that same cut, even after someone uploaded a newer one. I worked with coding agents on the access checks and the way the system recovers a reply after a disconnect. I also wanted people to be able to inspect those decisions without access to our accounts. In the public version, you can run a small example on one Linux machine and see exactly why the agent picks version two over version three.

我想解决的是团队沟通里很常见的断点。你已经在群里讲过一次需求，后来想追问进度、查看成果，或请人再改一处。如果还得自行找出工单、下载记录和当时审过的版本，再把背景讲一遍，助手并没有真正接住这件事。我提出了这套交互需求，和编程 Agent 一起落实了访问范围与回复恢复的判断。公开版用虚构的短片记录把关键决定做成可检查的流程。实机里的账号和真实工作内容留在私有环境。

**If a worker times out, how do you avoid running the job twice?**

I keep the dispatch ID separate from the ID of the incoming message. If the worker stored the job but its reply never came back, I can look up that dispatch before making another request. The example lets you reopen the database at exactly that point. You can see the original task come back. Then there’s a second question. Did the answer get back to the right room? A worker can finish successfully while the reply is still sitting in a queue. I check the request ID, the destination and the actual text before I treat the send as recorded.

**How far does the example go?**

It exercises a local worker and a sample catalog. For a real film I’d check the source job, compare the delivered file with the review record and make sure the intended viewer can play it. The public example doesn’t open a private editing system or send anything to a real group.

## What happens if the agent restarts halfway through?

One problem I wanted to solve was what happens when a team keeps talking while the agent is offline. By the time it comes back, someone may already have answered part of the request. In the [public replay](https://1235357.github.io/weflow-harness/reconnect.html), two people ask about the title cards and the review date. If the reply covers the title cards, the editor still needs the question about the date. Change which message the reply points to and you get a different brief.

There's a less obvious failure, too. The service can remember seeing a message and stop before it opens a case. If you only check for duplicate messages, the queue looks clean and the editor never sees the work. The public version saves the decisions for that batch. When the adapter retries the same input, it can finish opening the case or return the one it already created. That still leaves a separate question for the sender. Did the right conversation actually get the result?

有人问为什么需要两份记录，可以从接班人的处境开始讲。看到“消息已经读过”，并不代表工作已经有人接手。先用错群回执解释哪些内容要留下，再用两次写入之间的中断解释为什么必须带着原批次重试。公开演示用虚构消息，说明的是程序行为。实际生产数据和本人独立完成的验证需要另有依据。

## A smaller example from the document desk

[WeFlow Harness](../README.md) · [Self-hosted search](#search) · [Saved answers](#inbox) · [Reply receipts](#receipt) · [Local replay](#replay)

**谁能看到答案，回复又到了哪一步？**

I work on AI assistants for team chats. Say a customer asks when they can pick up a parcel. Which notice can the assistant quote? And if the connection drops halfway through the reply, should anyone send it again? I designed the rules for choosing a source and checking the receipt, then worked with coding agents to implement and test them. WeFlow Harness lets you search your own documents and recover a saved answer on Linux. Grass, our private production deployment, applies the same idea to team chat. The sample data below shows why recovering an answer and confirming a send take different evidence.

我设计 WeFlow Harness 时，想的是群里一个很日常的场景。有人问几号能取件，助手要从他有权看的资料里找答案。偏偏在回复时断了线，接手的人还得决定要不要再发一遍。我负责设计怎样限定检索范围、怎样核对发送凭据，再和编程 Agent 一起实现和测试。WeFlow Harness 可以在自己的 Linux 服务器上检索文档、找回旧答。我们也把这套设计思路用到了私有生产实例 Grass 的群聊里。下面用虚构资料讲清楚，找回一条答复和确认它发到了群里，各自需要什么证据。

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

<a id="inbox"></a>

## Why would Thursday still be the right answer? · 为什么查出来还是周四？

[打开取件回放](https://1235357.github.io/weflow-harness/pickup.html)，先看 **Look up**，再切换到 **Ask once**。留意新检索的次数。

The first answer says Thursday. The connection drops, and the depot moves pickup to Friday. If I’m covering the support desk, I want to know why someone might arrive a day early. I look up the original request, `desk-1`, and I can see the Thursday answer and the notice it quoted. Then I ask the same question under `desk-2` to check what I should tell the customer now. Friday is the current pickup date. Thursday explains what the system prepared before the call dropped. I still have to find out whether the customer saw it.

助手刚答完周四就断了线。仓库随后把取件日改为周五。假如我接手客服工单，第一件事是弄清楚，客户为什么可能早到一天。我用原编号 `desk-1` 调出当时保存的答复和引用，再用新编号 `desk-2` 重新问一遍，确认现在该怎么说。周五告诉我今天的安排，周四解释了系统当时给出的答复。客户有没有看到那句“周四”，还得另查。

I wanted the person taking over to have both options. The [local inbox](../deploy/inbox.py) saves the request ID before starting the search. As long as the record is available, an exact repeat under the same ID returns its existing state. Reusing that ID for a different question produces a conflict. That keeps a second question from quietly taking the place of the first.

我希望接手的人既能查原答，又能问现状。所以[本地收件箱](../deploy/inbox.py)在检索开始前就登记请求号。在记录有效期内，同号、同一段原文会返回已有状态。拿旧号换个问题，服务会报告冲突，原来的记录也就保住了。

[Run the five-step comparison in a temporary directory · 在临时目录直接复现五步对照](DEPLOYMENT-STORY.md#saved-answer). It counts two searches. The lookup, exact repeat and conflicting request each trigger zero. To run the same sequence through the CLI, use a fresh, disposable [Linux installation](../DEPLOY.md) in its default extractive mode with the service running. Run the commands from the repository root. They add a sample notice and local receipts to that installation.

上面的临时目录示例一共检索两次。查旧记录、原样重提和同号改问都没有触发新检索。如果想看服务端的真实返回，可另用一套空白的 [Linux 测试环境](../DEPLOY.md)，启动默认的原文摘录服务，再从仓库根目录执行下面的命令。这会把虚构通知和回执写入该测试环境。已有业务资料的机器可直接使用上面的临时目录示例。

```sh
demo=$(mktemp -d)
printf '%s\n' 'Parcel pickup starts on Thursday.' > "$demo/pickup.txt"
python3 -I deploy/host.py ingest "$demo/pickup.txt"
python3 -I deploy/host.py submit desk-1 pickup

printf '%s\n' 'Parcel pickup starts on Friday.' > "$demo/pickup.txt"
python3 -I deploy/host.py ingest "$demo/pickup.txt"
python3 -I deploy/host.py lookup desk-1
python3 -I deploy/host.py submit desk-1 pickup
python3 -I deploy/host.py submit desk-1 hours || echo 'Look for conflict in the preceding JSON.'
python3 -I deploy/host.py submit desk-2 pickup
```

Look for Thursday in the first three answers. The `hours` request should return `conflict` and exit with a nonzero status. The fresh request should quote Friday. Both notices can carry the label `[C1]` because citation numbers start over with each answer. Compare the words they quote.

前三次读到的答案都是周四。同号询问 `hours` 应返回 `conflict`，这条命令会以非零状态退出。最后一个新请求才会引用周五。两次引用都可能写着 `[C1]`，因为每条回答都会重新编号。把引文里的日期放在一起，才能发现变化。

**What if the first search never finished?** I’d check its state before starting another one. A crash can leave the record `pending` even after a restart. If the search raised an exception, the record may say `unconfirmed`. A lookup never starts a second search. After 24 hours from creation, the next inbox operation clears the expired reply and keeps the ID reserved. That makes the receipt useful for a short handoff. A long-term audit would need its own record.

**如果第一次检索根本没做完呢？** 我会先看原请求停在哪一步。进程中断后，即使重启，原记录也可能仍是 `pending`。检索抛出异常时，记录可能是 `unconfirmed`。查询状态不会再启动一次检索。从建单算起满 24 小时，下一次收件箱操作会清除过期答复，保留原编号。这适合临时交接，长期审计需要单独留存依据。

<a id="receipt"></a>

## One reply, six possible receipts · 一条回复，六种回执

The inbox can show me the exact words an assistant prepared. To check whether they went to the right room, I need a record from the sender. The [chat replay](../examples/receipt_replay.py) illustrates this second decision locally. A teammate asks whether a report is ready. The example supplies a room rule to the [dispatcher](../weflow/orchestration/agent_report_dispatcher.py). The green room is denied before a draft exists. The blue room gets one draft. A simulated sender puts it in a Python list and returns `queued`. The dispatcher now reports `delivered: true`. The entire reply is still on this computer.

收件箱能让我看见助手当时写了什么。要确认这些话有没有发到该去的群里，就得再看发送端的记录。[聊天回放](../examples/receipt_replay.py)用本地模拟的方式展示了这一步。有人在群里问报告好了没有。示例给[分发器](../weflow/orchestration/agent_report_dispatcher.py)传入一条群权限规则。绿组请求在起草前就被拦下，蓝组得到一份回复。模拟发送端把回复存进 Python 列表，返回 `queued`。这时分发器已经显示 `delivered: true`，而回复还在这台电脑上。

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

### Why check before calling the sender? · 为什么先检查发送端？

A test caught a case where the same error meant two very different things. An older sender rejected a quoted reply before it ran. A newer one accepted it and then failed while reading the response. When we tried again without the quote, the newer sender logged two attempts. We changed the order. Now we check what the sender accepts before calling it. If the result is unclear, we look up the original request. [See the two traces](DEPLOYMENT-STORY.md#one-error-two-different-moments).

测试里有两种发送端，报出来的错一模一样。旧版不认识引用参数，还没开始就拒绝了调用。新版已经记下请求，读返回值时才出错。原先我们一看到这个错误，就去掉引用再试一次。翻开模拟记录才发现，新版已经接到了两次请求。后来我们把检查放到调用之前。调用后拿不准结果，就按原编号查。这里能确认的是模拟发送端被调用了两次，真实群里有没有重复消息，还得看现场记录。

<a id="replay"></a>

## Run the search and chat examples · 本机复现检索与群聊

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

[Local inbox tests · 本地收件箱测试](../tests/test_durable_inbox.py) · [Receipt tests · 回执测试](../tests/test_receipt_replay.py) · [Scheduled post comparison · 定时发布的另一组对照](DEPLOYMENT-STORY.md#the-same-question-for-a-scheduled-post) · [Service code · 服务端实现](../deploy/host.py)
