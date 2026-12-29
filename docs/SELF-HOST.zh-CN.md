# 在一台 Linux 云主机上跑通团队工单

[项目首页](../README.zh-CN.md) · [完整运维手册](../DEPLOY.md) · [技术走读](GRASS-FORGE.zh-CN.md) · [Grass 部署案例](DEPLOYMENT-STORY.md)

群里有人发来一句“帮我找上次审过的片子”。你刚把它交给助手，连接就断了。重新提交原消息，剪辑师会收到几份工作？下面先用临时数据库看一次恢复过程，再在自己的服务上查两次工单号。

## 把这段话交给能登录服务器的编程 Agent

> 请在我的 Linux 主机上部署 https://github.com/1235357/weflow-harness 的 self-host-v1.3.9 版。先读 AGENTS.md、DEPLOY.md 和 docs/LIVE-ADAPTERS.md，检查端口、已有服务和数据。用普通 SSH 用户安装，运行 verify、team-check 和 examples/live_adapter_contract.py。用同一条虚构消息提交两次，核对工单号。确认无令牌时返回 401、跨项目检索被拒，报告提交号、监听地址、进程号、退出 SSH 后的常驻条件和隧道命令。保留现有配置，令牌留在主机上。不要开放公网端口或连接真实账号。

## 自己安装

推荐 Ubuntu 22.04 或 24.04，普通用户通过 SSH 直接登录。系统需要 Git、Bash、tar、flock、timeout、带 FTS5 的 SQLite、Python 3.10 以上及 systemd 用户会话。镜像只有 root 时先由管理员准备普通账号。默认模式无需 GPU 和模型密钥。

```sh
git clone --branch self-host-v1.3.9 --depth 1 https://github.com/1235357/weflow-harness.git
cd weflow-harness
git rev-parse HEAD
python3 -I -B -S examples/team_workflow.py
python3 -I -B -S examples/reconnect.py
python3 -I -B -S examples/live_adapter_contract.py
```

如果只想看懂原理，在这里就可以停下。第一份输出里，工作端已经收到了派单，确认信息却丢了。程序靠原编号找回这份工作。第二份输出里，前三个场景各自重开数据库，重试后 `case_id` 和 `after_id` 一致，`count` 都是 1。外部群没有派单权限，两个编号都为空，`count` 是 0。两段程序都用临时目录。

需要常驻服务时，先核对当前账号和机器。已部署过的主机请先看[备份与升级](../DEPLOY.md#operate-and-recover)，保留原配置。端口 8790 如已被占用，先确认用途。

```sh
id -un
systemctl --user show -p Version
loginctl show-user "$(id -un)" -p Linger
bash deploy/linux.sh
python3 -I deploy/host.py verify
python3 -I deploy/host.py team-check
```

`verify` 会检查进程响应和资料权限。它显示的 `6.3.0` 是 Python 库版本。运行 `readlink "$HOME/.local/share/weflow-harness/current"`，核对目录名里的提交号是否与刚才的 `git rev-parse HEAD` 相同。无令牌时应得到 `401`。

`team-check` 会在临时库里跑一遍工单。看见 `wrong_attempt=false` 和 `unbound=false` 是正常的。前者说明另一次执行的结果没被接纳，后者说明一份缺少审核关联的文件被拦下了。

如果看到 `Linger=no`，最后一个 SSH 会话退出后服务可能随之停止。需要开机常驻时，由管理员按[运维手册](../DEPLOY.md)开启并重新登录核对。只有命令行环境时，也可以先在一个终端运行 `python3 -I deploy/host.py run`，另开终端执行上面的 verify 命令。

## 把同一条消息交两次

以下命令会在这个账号的工单库里保留一条虚构请求。只在自己的测试环境运行。保持群、编号和原文不变。

<a id="first-case"></a>

```sh
msg='{"action":"receive","room":"internal","message_id":"quickstart-1","text":"Find the reviewed cut."}'
printf '%s\n' "$msg" | python3 -I deploy/host.py team
printf '%s\n' "$msg" | python3 -I deploy/host.py team
```

在新库里，第一次返回 `pending_approval`。第二次返回同一个 `case_id`，剪辑师只有一张工单。以后再提交相同输入，读到的是这张工单当时的状态。只改原文、沿用编号，程序会拒绝冲突。[进一步核对整批消息的恢复过程](RECONNECT.md#follow-a-real-local-transaction)。

在自己的电脑上把下面的账号和主机名换成实际值。保持隧道开启，浏览器只访问本机。

```sh
ssh -N -L 127.0.0.1:18790:127.0.0.1:8790 user@your-server
```

打开 **http://127.0.0.1:18790/team** 看一次派单怎样从超时恢复。打开 **http://127.0.0.1:18790/reconnect** 切换回复所在的群，看看剪辑师手里的任务怎样变化。两页都只展示样例。自己刚写入的工单要通过[本机命令](RUNTIME-MAP.md#operate)核对。默认服务由单人操作，真实微信和远程 Forge 需要另行接入。

## 放进自己的第一份通知

另一个入口用于文档检索。客户问周几能取件。内部表格上写着周四，同一行还有批发底价。助手知道日期，却不能把整张表发出去。WeFlow Harness 先限定它能查的资料，再从里面找答案。你可以在自己的服务器上把这件事跑一遍，全程使用虚构的通知。

<picture>
  <source media="(max-width: 760px)" srcset="figures/self-host-mobile.svg">
  <img alt="本机提问，服务端确定可读范围，SQLite 检索后返回有出处的原文或暂不回答" src="figures/self-host.svg">
</picture>

再看安装时 `verify` 输出里的 `pickup`。它应该读到周四，即 `Thursday`。同一个客户查内部底价，`wholesale` 显示 `withheld`。换成另一个项目里可给客户看的资料，`other_project` 仍为 `withheld`。没有令牌时，服务器应返回 `401`。这些判断在临时数据库里完成。

以下操作会往当前账号的持久索引写入一份样本。持有本机令牌的人都能查到这个索引里的内容。先用示例走完一遍，再选择适合放进来的文件。

```sh
sample_dir=$(mktemp -d "$HOME/weflow-example.XXXXXXXX") &&
  printf 'Parcel pickup starts on Thursday.\n' > "$sample_dir/pickup.txt" &&
  python3 -I deploy/host.py ingest "$sample_dir/pickup.txt"
python3 -I deploy/host.py ask pickup
python3 -I deploy/host.py ask quartzite
```

第一次回答里会有 `[C1]` 和周四的通知。第二次问到石英岩，如果索引里只有这份通知，助手就会暂缓回答。保留这个终端，下一步还要用同一个路径。重跑整个代码块会创建另一份文件。原文和索引保存在服务器本机，删除输入文件不会同步删除索引中的副本。

这个入口固定使用 team 项目和 client 身份，默认直接摘录原文。需要生成式回答时，可另接[本机模型](../DEPLOY.md#optional-local-generation)。服务端只接受一个问题，不允许请求自行切换到销售、开发或发布工具。

## 找回昨天的回复

假设周一问过取件时间，周二店里改了通知。客服想知道昨天答复了什么，客户却想知道现在应该哪天来。两个人都搜 pickup，查的记录不同。在刚才的终端里先保存周四的答复，再把同一份示例通知改成周五。

```sh
id="pickup-$(date +%s)"
python3 -I deploy/host.py submit "$id" pickup
if [ -n "$sample_dir" ] && [ -f "$sample_dir/pickup.txt" ]; then
  printf 'Parcel pickup starts on Friday.\n' > "$sample_dir/pickup.txt" &&
    python3 -I deploy/host.py ingest "$sample_dir/pickup.txt"
  python3 -I deploy/host.py lookup "$id"
  python3 -I deploy/host.py ask pickup
fi
```

看最后两条答复。在刚才的新索引里，`lookup` 按原编号找回周四，`ask` 重新查到周五。如果只看到最初的答复，先核对当前终端里的 `sample_dir` 是否还指向刚才的目录。

原编号配上另一个问题会得到 409，旧答保留。24 小时后原答过期，下一次收件操作会清除过期答复，保留编号和指纹以识别重复请求。检索库另有查询记录，详见[本机资料说明](../SECURITY.md)。

沿用前面打开的隧道，访问 `http://127.0.0.1:18790/`，从自己的私密 SSH 会话取用服务器上的 `~/.local/share/weflow-harness/token`，只在自己的页面输入。不要把令牌贴进对话。**Check access** 用临时样本，**Ask once** 查实际导入的文件，**Look up** 按编号读回旧答。[图解、接口和回退说明](LOCAL-INBOX.md)

完成过一次成功升级后，可用 `bash deploy/linux.sh rollback` 切回上一份代码。再次执行会在这两个版本之间切换。原令牌、检索库和模型配置都保留。升级前先停服务，同时备份 `team-events.db`、`team-cases.db` 和其余私有数据。保留尚未完成的原批次请求，旧版本无法接续 `catch_up`。旧版可能没有查询旧答的入口，使用已安装版本的 `~/.local/share/weflow-harness/current/deploy/host.py` 查看可用命令。

## 如果下一步要接到微信里

Grass 是同一架构在真实团队中的私有生产实例。收到一条消息以后，先得知道谁在什么会话里问，再决定可以读什么。回复时还会遇到另一个问题。消息交给网关后连接断开了，重新发送会不会发重？

在[互动案例](https://1235357.github.io/projects/weflow-harness.html#deployment-replay)里只换一张回执，就能看到答案为什么会改变。运行 `python3 -I -S examples/receipt_replay.py` 可以核对六种合成回执。公开包自带模拟和 Windows 桌面后端，企业微信适配器可规范化输入。要让真实微信端自动收发，还需要在自己的环境里接好登录、事件来源、权限映射和发送确认。
