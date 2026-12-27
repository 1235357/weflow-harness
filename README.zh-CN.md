# WeFlow Harness

[English](README.md) · [回放取件案例](https://1235357.github.io/weflow-harness/pickup.html) · [中文部署指南](docs/SELF-HOST.zh-CN.md) · [Grass 案例](https://1235357.github.io/projects/weflow-harness.html#deployment-replay) · [版本记录](CHANGELOG.md)

**用一台 Linux 服务器搭建自己的文档助手。** 它只从客户有权查看的文件里找答案。每次答复都能追到原文，断线后还能按编号找回。

周四，客户到仓库取件，才发现取件日改到了周五。接班的客服想查清昨天给客户的答复，客户只想知道下次该哪天来。

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/pickup-zh-mobile.svg">
  <img src="docs/figures/pickup-zh.svg" alt="用原编号查到周四，用新编号检索最新通知得到周五。" width="848">
</picture>

**Look up** 用原编号查昨天的答复。**Ask once** 发起一次新查询，读到更新后的通知。[切换新旧答复](https://1235357.github.io/weflow-harness/pickup.html) · [在工作台上对照两次结果](#通知改成了周五为什么还能查到周四)。

## 谁能看到成本表？

[在浏览器里试一试](https://1235357.github.io/weflow-harness/lab/index.html?stage=search#stage-switcher)。点 **Cost sheet**，再点 **Try as sales**。搜索词没变，换成销售的身份后，客户看不到的成本表出现了。

演示用虚构资料让你切换身份。下面安装的单用户服务固定使用客户权限。默认情况下，助手摘录原文、标明出处，依据不足时会暂缓回答。你也可以接入本地模型来生成答复。

<details>
<summary>查看和编辑检索流程图</summary>

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/self-host-mobile.svg">
  <img src="docs/figures/self-host.svg" alt="本机发来问题，服务端确定项目和读取权限，检索后返回有出处的原文，依据不足时暂缓回答。">
</picture>

[横版](docs/figures/self-host.svg) · [draw.io](docs/figures/self-host.drawio) · [Excalidraw](docs/figures/self-host.excalidraw)

[竖版](docs/figures/self-host-mobile.svg) · [draw.io](docs/figures/self-host-mobile.drawio) · [Excalidraw](docs/figures/self-host-mobile.excalidraw) · [生成脚本](scripts/draw_self_host.py)

</details>

## 在一台 Linux 服务器上试用

以下命令安装[自托管预发布版 `self-host-v1.0.0`](https://github.com/1235357/weflow-harness/releases/tag/self-host-v1.0.0)。用普通用户通过 SSH 登录 Ubuntu 22.04 或 24.04。需要 Git、Bash、tar、flock、timeout、systemd 用户会话，以及支持 SQLite FTS5 的系统 Python 3.10 或更高版本。默认模式无需模型密钥或 GPU。

```sh
git clone --branch self-host-v1.0.0 --depth 1 https://github.com/1235357/weflow-harness.git
cd weflow-harness
bash deploy/linux.sh
python3 -I deploy/host.py verify
```

服务只监听本机，保持公网端口关闭即可。先看 `verify` 的四项结果。它用临时样本检查访问范围，无需导入自己的文件。

| 检查内容 | 预期结果 |
| --- | --- |
| 客户查本项目的取件通知 | `probe.pickup` 为 `Thursday` |
| 客户查本项目的内部报价 | `probe.wholesale` 为 `withheld` |
| 客户查另一个项目的对外通知 | `probe.other_project` 为 `withheld` |
| 请求没有携带令牌 | `unauthenticated` 为 `401` |

[打开本机工作台](docs/SELF-HOST.zh-CN.md#找回昨天的回复) · [导入第一份通知](docs/SELF-HOST.zh-CN.md#放进自己的第一份通知) · [检查退出 SSH 后服务是否继续运行](DEPLOY.md#2-install)

<details>
<summary><strong>交给编程 Agent 部署</strong> · 复制这段话</summary>

> 请用我的普通 SSH 账户部署 https://github.com/1235357/weflow-harness ，检出 `self-host-v1.0.0`。先读 AGENTS.md 和 DEPLOY.md。保留现有服务和数据，只监听回环地址。用样本核对客户取件通知、内部报价、跨项目访问和缺少令牌四种结果。报告提交号、服务进程号、监听地址，以及退出 SSH 后服务能否继续运行。令牌留在服务器上，保持真实聊天账号断开。

[给 Agent 的操作指引](AGENTS.md) · [安装与故障排查](DEPLOY.md)

</details>

## 通知改成了周五，为什么还能查到周四？

**查当时的答复。** 第一次提问后记下工作台显示的请求号。断线后用 **Look up** 查这个编号，就能读回当时保存的答复和引用，日期仍是周四。

**查现在的安排。** 把同一路径的通知改成周五并重新导入，点 **Ask once** 重新检索。这次会读到周五。用命令行时，换个编号再用 `submit` 提问。原编号配上不同问题会返回 `409`，答复从请求创建起保留 24 小时。

[用临时目录复现这五步](docs/DEPLOYMENT-STORY.md#saved-answer) · [查看命令和返回值](docs/INTERVIEW.zh-CN.md#inbox)

<details>
<summary>查看和编辑回复流程图</summary>

<picture>
  <source media="(max-width: 760px)" srcset="docs/figures/reply-path-mobile.svg">
  <img src="docs/figures/reply-path.svg" alt="沿用编号查旧答，换新编号查新通知。同一编号换问题会产生冲突。">
</picture>

[横版](docs/figures/reply-path.svg) · [draw.io](docs/figures/reply-path.drawio) · [Excalidraw](docs/figures/reply-path.excalidraw)

[竖版](docs/figures/reply-path-mobile.svg) · [draw.io](docs/figures/reply-path-mobile.drawio) · [Excalidraw](docs/figures/reply-path-mobile.excalidraw) · [生成脚本](scripts/draw_reply_path.py)

</details>

<details>
<summary>编辑取件日历图</summary>

[横版 draw.io](docs/figures/pickup-zh.drawio) · [横版 Excalidraw](docs/figures/pickup-zh.excalidraw) · [竖版 draw.io](docs/figures/pickup-zh-mobile.drawio) · [竖版 Excalidraw](docs/figures/pickup-zh-mobile.excalidraw) · [生成脚本](scripts/draw_readme.py)

</details>

## Grass 里的回复发出去了吗？

Grass 是这套设计在团队群聊里的私有部署。群里有人问报告好了没，助手刚把回复交给发送端，连接就断了。此时再发一次，群里可能会看到两条相同的消息。

[切换模拟回执](https://1235357.github.io/projects/weflow-harness.html#deployment-replay)。这次回复的编号是 `r1`。即使看到 `r2 · sent`，也得继续查 `r1`。看到 `r1 · sent` 时，还要核对群和正文，排除预演，才能确认发送端记录了这条消息。对方读过没有，还得另查。

[同样的报错，为什么这次不能再试？](docs/DEPLOYMENT-STORY.md#one-error-two-different-moments) 旧版接口不接受引用参数，调用在登记之前就失败了。新版接口已经登记了请求，却在读取返回值时抛出了同一种异常。打开 [main 分支的离线示例](examples/quoted_reply.py)，就能看见贸然重试会多登记哪一笔。

[六种合成回执](docs/DEPLOYMENT-STORY.md#change-one-detail)使用虚构消息，运行时不会向微信发信。上面的 Linux 安装提供文档检索和本地答复查询。接入真实群聊还需要另行配置账号、消息来源、权限和发送确认。

[服务今天还在运行，下次能启动吗？](docs/CASE-RESTART.md) · [中英案例讲解](docs/INTERVIEW.zh-CN.md)

---

[工程读本](https://1235357.github.io/weflow-harness/guide/index.html) · [参与开发](CONTRIBUTING.md) · [数据与安全](SECURITY.md) · [Apache 2.0 许可证](LICENSE) · [上游架构署名与第三方许可](https://1235357.github.io/weflow-harness/SITE-LICENSE.txt)
