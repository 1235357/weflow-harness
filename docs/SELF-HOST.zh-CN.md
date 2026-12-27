# 一台 Linux 云主机，先跑通一次有依据的回答

[项目首页](../README.md) · [完整运维手册](../DEPLOY.md) · [中英技术走读](INTERVIEW.zh-CN.md) · [微信部署案例](DEPLOYMENT-STORY.md)

客户问周几能取件。内部表格上写着周四，同一行还有批发底价。助手知道日期，却不能把整张表发出去。WeFlow Harness 先限定它能查的资料，再从里面找答案。你可以在自己的服务器上把这件事跑一遍，全程使用虚构的通知。

<picture>
  <source media="(max-width: 760px)" srcset="figures/self-host-mobile.svg">
  <img alt="本机提问，服务端确定可读范围，SQLite 检索后返回有出处的原文或暂不回答" src="figures/self-host.svg">
</picture>

## 把这段话交给能登录服务器的编程 Agent

> 请在我的 Linux 云主机上读取 https://github.com/1235357/weflow-harness 的 AGENTS.md 和 DEPLOY.md，使用普通用户部署单机检索服务。先检查环境和端口，保留已有服务和文档。用内置样本验证允许读取、同项目内部资料、另一项目资料和无令牌请求。报告提交号、实际监听地址、systemd 进程号和退出 SSH 后能否继续运行。无需开放公网端口、接入真实账号或在对话里展示密钥。

## 自己安装

推荐 Ubuntu 22.04 或 24.04，普通用户通过 SSH 直接登录。系统需要 Git、Bash、tar、带 FTS5 的 SQLite、Python 3.10 以上及 systemd 用户会话。镜像只有 root 时先由管理员准备普通账号。默认模式无需 GPU 和模型密钥。

```sh
git clone https://github.com/1235357/weflow-harness.git
cd weflow-harness
bash deploy/linux.sh
python3 -I deploy/host.py verify
```

看输出里的 `pickup`。它应该读到周四，即 `Thursday`。同一个客户查内部底价，`wholesale` 显示 `withheld`。换成另一个项目里可给客户看的资料，`other_project` 仍为 `withheld`。没有令牌时，服务器应返回 `401`。这些判断在临时数据库里完成。

如果看到 `Linger=no`，最后一个 SSH 会话退出后服务可能随之停止。需要开机常驻时，由管理员按[运维手册](../DEPLOY.md)开启并重新登录核对。只有命令行环境时，也可以先在一个终端运行 `python3 -I deploy/host.py run`，另开终端执行上面的 verify 命令。

## 放进自己的第一份通知

以下操作会往当前账号的持久索引写入一份样本。持有本机令牌的人都能查到这个索引里的内容。先用示例走完一遍，再选择适合放进来的文件。

```sh
mkdir -p "$HOME/weflow-example"
printf 'Parcel pickup starts on Thursday.\n' > "$HOME/weflow-example/pickup.txt"
python3 -I deploy/host.py ingest "$HOME/weflow-example/pickup.txt"
python3 -I deploy/host.py ask pickup
python3 -I deploy/host.py ask quartzite
```

第一次回答里会有 `[C1]` 和周四的通知。第二次问到石英岩，如果索引里只有这份通知，助手就会暂缓回答。把同一路径下的通知改为周五，再导入一次。现在查 pickup 应当看到周五。原文和索引保存在服务器本机，删除输入文件不会同步删除索引中的副本。

这个入口固定使用 team 项目和 client 身份，默认直接摘录原文。需要生成式回答时，可另接[本机模型](../DEPLOY.md#optional-local-generation)。服务端只接受一个问题，不允许请求自行切换到销售、开发或发布工具。

## 如果下一步要接到微信里

Grass 是同一架构在真实团队中的私有生产实例。收到一条消息以后，先得知道谁在什么会话里问，再决定可以读什么。回复时还会遇到另一个问题。消息交给网关后连接断开了，重新发送会不会发重？

在[互动案例](https://1235357.github.io/projects/weflow-harness.html#deployment-replay)里只换一张回执，就能看到答案为什么会改变。运行 `python3 -I -S examples/receipt_replay.py` 可以核对六种合成回执。公开包自带模拟和 Windows 桌面后端，企业微信适配器可规范化输入。要让真实微信端自动收发，还需要在自己的环境里接好登录、事件来源、权限映射和发送确认。
