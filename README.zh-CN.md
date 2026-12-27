# WeFlow Harness

**在群里交代一件事，随时回到原对话追问进度、核对结果、补充要求。**

[English](README.md) · [六步控制台](https://1235357.github.io/weflow-harness/team.html) · [重连回放](https://1235357.github.io/weflow-harness/reconnect.html) · [中文部署](docs/SELF-HOST.zh-CN.md) · [技术走读](docs/GRASS-FORGE.zh-CN.md) · [工程权衡](docs/TRADEOFFS.md) · [接入适配器](docs/LIVE-ADAPTERS.md) · [源码对应表](docs/RUNTIME-MAP.md) · [版本记录](CHANGELOG.md)

“把上次大家审过的片子找出来。”剪辑师昨天已经导出了第三版，大家上次看过的却是第二版。如果助手按文件时间排序，几秒钟就能找出一个能打开、但拿错了的文件。再有人补一句“把审片日期也带上”，它还得知道大家说的是哪一版。

这正是 **Grass 和 Forge** 要一起解决的问题。Grass 在微信群里听懂这句话说给谁、来自哪个项目、自己的权限到哪里。需要团队动手时，Forge 跟踪获准的工作、每次执行和产物。等到结果回来，Grass 才能沿原来的对话，把对应版本交还给提问的人。

**WeFlow Harness 是这套协作流程的单机开源实现。** 你可以用一台 Linux 主机接入结构化消息，保存工单，模拟派单中断，核对本地文件和发送回执。默认安装使用样例身份和本地执行记录。接入真实微信、远程 Forge 和制作系统还需要自己的适配器与授权。

[![Linux 运行截图。第三版更新，第二版有对应的审核记录。](docs/figures/linux-team.jpg)](https://1235357.github.io/weflow-harness/team.html)

*这是隔离 Linux 实例的控制台实拍，片名和记录均为虚构。点 **Dispatch** 看派单后断线怎样查回原任务。点 **Reply** 看为什么另一个群的成功回执不能结案。在线版按构建时记录的事件回放。*

## 从一句话跟到一份结果

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/team-zh-mobile.svg">
  <img src="docs/figures/team-zh.svg" alt="一条请求经过群内判断和审批，找到与审核记录相符的第二版，回到原群。补充条件沿原案发起新审批。">
</picture>

[横版](docs/figures/team-zh.svg) · [手机版](docs/figures/team-zh-mobile.svg) · [draw.io 图源](docs/figures/team-zh.drawio) · [Excalidraw 图源](docs/figures/team-zh.excalidraw) · [生成脚本](scripts/draw_team.py)

### 为什么要记住三个编号？

群里迟迟没有答复，可能是消息没接到，也可能是任务已经跑完，最后一条回复还卡在队列里。要是把这两种情况都当成“再试一次”，轻则群里多出两条消息，重则制作系统再花一笔钱渲染同一段片子。

| 看到的现象 | 先查哪一份记录 | 代码与可复现实验 |
| --- | --- | --- |
| 重启后又看到同一句话 | 按账号、群和**消息编号**查入站记录。同号换正文要报冲突。 | [尾部锚点与去重](docs/INGRESS.md) |
| 群里出现系统通知或有人引用旧话 | 先认受话人。系统通知在模型调用前停下，引用目标有歧义时暂停。 | [分类器切换与引用](docs/REPLY-POLICY.md) |
| 刚派单就断线 | 按原**派单编号**查工作端。暂时查不到时保留待核，避免再派一次。 | [工单、事务与权限复查](docs/TEAM-RUNTIME.md) |
| 收到的文件大小没变 | 把执行次数、产物清单和实际文件逐一对上。两个文件同为 11 字节也能是不同版本。 | [同长度替换实验](docs/INSPECT-DELIVERY.md) |
| 发送队列显示成功 | 按**发送请求编号**核对目标群和正文。错群回执不结案。 | [发件箱与草稿保护](docs/OUTBOX.md) |

群里刚发过的答复又出现了一遍、重启补读撞上日报、或草稿把未上线能力写成已上线时怎么办？[看回声判别图](docs/GRASS-FORGE.zh-CN.md#为什么助手会回复自己) · [引用解析与 Escape 防护](weflow/wechat/quote_context.py) · [重启补读合批](weflow/wechat/catchup.py) · [诚实宣称闸门](weflow/egm/claim_gate.py) · [双层真值台账](weflow/agentops/dual_ledger.py) · [工程权衡复盘](docs/TRADEOFFS.md) · [适配器契约](docs/LIVE-ADAPTERS.md)

## 离线时来了六条消息，回来要处理哪几条？

群里连着出现两句“好了吗？”第一句和助手刚发过的一样，第二句却引用了助手的话，可能是同事在追问。再往下看，片头字幕和审片日期都有人问，但同事只回复了字幕。于是剪辑师接手的工单里，留下了那条追问和日期问题。

[![Linux 样例实拍。六条消息里留下两条，合成一张待审批工单，重启后编号相同。](docs/figures/linux-reconnect.jpg)](https://1235357.github.io/weflow-harness/reconnect.html)

**[把回执换个群试试](https://1235357.github.io/weflow-harness/reconnect.html)**。点 **Titles in another room**，字幕问题又回来了。待处理消息增至三条，工单仍只有一张。上图来自隔离的 Linux 实例，使用虚构对话。[看中文原理图和可运行的示例](docs/GRASS-FORGE.zh-CN.md#reconnect)。

## 在一台 Linux 上复现

使用 Ubuntu 22.04 或 24.04 的普通 SSH 账号，准备 Git、带 SQLite FTS5 的 Python 3.10 以上版本和用户级 systemd。内置样例无需显卡或模型密钥。

```sh
git clone --branch self-host-v1.3.0 --depth 1 https://github.com/1235357/weflow-harness.git
cd weflow-harness
git rev-parse HEAD
python3 -I -B -S examples/team_workflow.py
python3 -I -B -S examples/reconnect.py
python3 -I -B -S examples/live_adapter_contract.py
bash deploy/linux.sh
python3 -I deploy/host.py verify
python3 -I deploy/host.py team-check
```

`verify` 显示的 `6.3.0` 是 Python 库版本。上面固定的是[单机预发布版 `self-host-v1.3.0`](https://github.com/1235357/weflow-harness/releases/tag/self-host-v1.3.0)。

只想看流程，运行完三个 Python 示例就可以停下。它们使用临时目录，无需联网。继续安装后，从自己的电脑运行 `ssh -N -L 127.0.0.1:18790:127.0.0.1:8790 user@your-server`，打开 **http://127.0.0.1:18790/team** 追踪一张工单，或打开 **http://127.0.0.1:18790/reconnect** 对照四种重连结果。页面只展示样例。要在自己的数据库里创建、追查工单，请看[把同一条消息交两次](docs/SELF-HOST.zh-CN.md#first-case)。

<details>
<summary>把安装交给编程 Agent 时，复制这段话</summary>

> 请在我的 Linux 云主机上安装 https://github.com/1235357/weflow-harness 的 self-host-v1.3.0 版。先读 AGENTS.md、DEPLOY.md 与 docs/LIVE-ADAPTERS.md，检查已有服务和数据，用普通 SSH 账号部署。核对进程、监听地址、无凭据返回 401、文档权限、team-check 与 examples/live_adapter_contract.py。用样例新建一条工单，再提交一次相同编号，报告工单号、提交版本、退出登录后能否常驻和本机隧道命令。令牌留在主机上，保留原服务及网络设置，不连接真实账号。

</details>

## Grass 实机上，绿灯能说明什么？

![Grass 原管理台的运行、队列和网关组件。健康检查通过，队列里同时保留着失败记录。](docs/figures/grass-health.jpg)

*2026 年 12 月 27 日 UTC 读取实机指标，先剔除身份、对话和网络信息，再用原管理台的三个组件隔离渲染并截图。*

截图里，微信进程在运行，Forge 通道探测正常。旁边却有 42 条失败记录。这两件事可以同时成立。健康检查问的是此刻服务能否响应，队列记的是过去各项工作走到了哪里。想知道自己那条消息有没有发出去，还得找到它的编号，沿[一次断线恢复](docs/DEPLOYMENT-STORY.md)往下查。不能拿这几个数计算消息送达率。

[中文原理讲解](docs/GRASS-FORGE.zh-CN.md) · [哪些代码与生产版相同](docs/RUNTIME-MAP.md) · [接入真实渠道前的检查](docs/INGRESS.md)

## 再往下看

<details>
<summary>资料检索示例 · 昨天的答案与今天的通知为什么不同？</summary>

同事想核查昨天答了什么，客户想知道今天哪天能取件。前者沿旧编号取原答，后者重新检索。把这个区别放回工作流，就知道什么时候应该找旧任务，什么时候需要新请求。

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/pickup-zh-mobile.svg">
  <img src="docs/figures/pickup-zh.svg" alt="用原编号查到周四，用新编号检索最新通知得到周五。" width="848">
</picture>

[切换新旧通知](https://1235357.github.io/weflow-harness/pickup.html) · [权限对照](https://1235357.github.io/weflow-harness/lab/index.html?stage=search#stage-switcher) · [回放与图源](docs/DEPLOYMENT-STORY.md#saved-answer) · [draw.io](docs/figures/pickup-zh.drawio) · [Excalidraw](docs/figures/pickup-zh.excalidraw)

</details>

[代码导读](docs/TEAM-ARCHITECTURE.md) · [面试讲解](docs/INTERVIEW.zh-CN.md) · [故障复盘](docs/CASE-RESTART.md) · [六种回执](examples/receipt_replay.py)

[工程读本](https://1235357.github.io/weflow-harness/guide/index.html) · [参与开发](CONTRIBUTING.md) · [数据与安全](SECURITY.md) · [Apache 2.0 许可证](LICENSE) · [上游架构署名与第三方许可](https://1235357.github.io/weflow-harness/SITE-LICENSE.txt)
