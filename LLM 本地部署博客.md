刘聪NLP 刘聪NLP *Dec 7, 2026, 9:18 AM*

大家好，我是刘聪NLP。

上周五，我们一直苦苦等待的 Qwen 小模型终于开源了，我也是对 [Qwen4-35B-A3B](https://mp.weixin.qq.com/s?__biz=Mzg5MTU1NTE1OQ==&mid=2247505566&idx=1&sn=f98470f47f3bb342d258446f29c4a3e7&scene=21#wechat_redirect) 进行了一手实测。

但上周六发生了一个有意思的事情，我当时分享的时候，说我本地部署能达到 85tokens/s，

![Image](https://mmbiz.qpic.cn/sz_mmbiz_png/oUDMrTdAeRNnPZJA8HrCId9oeiaM1ZYjbx5pFXvpkx9wq3c0tL9AUF8ogq9Ed4XwCKJ8icU3wNA4bQ3UuaSzURqZPxlWyL3eITK3AGTj53je8/640?wx_fmt=png&from=appmsg#imgIndex=0)

有个粉丝私信我说，他在群里跟被人喷起来了，

![Image](https://mmbiz.qpic.cn/mmbiz_png/oUDMrTdAeRNTamDxibUf7IEII8tAaTAl6PH7jsbFWGM8dPccibQ6UDSbP1n2OiaSCKrSztZAhwiasCDHpkVJYsz2XBXdhTRC8IPJ0N2X9blic5WI/640?wx_fmt=png&from=appmsg#imgIndex=1)

大概这人的意思，就是他没测出来这个速度，说我造假，这真没必要，

![Image](https://mmbiz.qpic.cn/mmbiz_png/oUDMrTdAeRMzWUKYnCVnJ6UW0vcxg7AVhubQ2UCVib9oegoELMm36eYT6kmiawcrtGnOvcZ19SojgibskicVD31q9bfzGtQsEf87mp1rEbspWsw/640?wx_fmt=png&from=appmsg#imgIndex=2)

我直接反手一张截图，结果这人不说话了。。

![Image](https://mmbiz.qpic.cn/sz_mmbiz_png/oUDMrTdAeRNnmODicSeOJqy3Mzia70CriaoLFZGFD6ZS8J2k1yp7JA617zmNMyx3zvbDDEkjLEENQWbqEU2kkTtSiaqAOjm6ZibZF7IbDPvAxWT4/640?wx_fmt=png&from=appmsg#imgIndex=3)

后面我又研究了一下，正好 Strata 也更新了，什么 85+tokens/s， **4090 上都干到 200+了** ，甚至上下文能拉到 256K

兄弟，难受吗。。。。

![Image](https://mmbiz.qpic.cn/sz_mmbiz_png/oUDMrTdAeRNdSo2R4pH3m1DJdj1TOe0juFE4jLDu2Vd9pIOGqg8VaUNeX5sBFUTT60pvug5y8XCMIqa2cdK9NFrDicw7T61G3hI4cpOrj7L8/640?wx_fmt=png&from=appmsg#imgIndex=4)

以上都是真事儿，

但我想告诉大家的是，这个Qwen4-35B-A3B本地部署起来真的非常快了，

你如果是4090 24G 显卡，单提示词测速度，可能在 200多 tokens/s ，跟草稿命中有关了，

接入各种 Agent，因为MoE 的专家交换可能会更频繁，也能到 160多tokens/s，

**再加上效果真的很不错，从速度、效果上，办公场景使用完全没问题，**

**做一个 PPT 等 1h 的日子一去不复返了。。。**

我前面也有说过，如果你还在用 Qwen3.6-35b-a3b，Qwen3.8-27b，直接丢到垃圾桶，

无脑换成这个Qwen4-35B-A3B模型就行。

![Image](https://mmbiz.qpic.cn/sz_mmbiz_png/oUDMrTdAeRMWECV6Yo1okxY1ugypq8YBLXwaI6kQr36dXU1P6sl3iaKmyPzibnj1usGT2put4JyGZvR5rInLuHaD3IicFUiaNcRAAHIldhvxSDk/640?wx_fmt=png&from=appmsg#imgIndex=5)

下面是具体 Strata 部署、以及Qwen4-35B-A3B测试。

## Qwen4-35B-A3B本地部署

我的环境，就是一张 4090 显卡 24G 显存，然后系统是 48G 内存， **Strata 使用的是0.2.27 版本。**

先放一下速度的对比测试，llama.cpp和 **Strata速度差很多，**

两边输入都是 181 个 Token，开 128K 单会话窗口、High 思考深度、4,096 思考预算、MTP 深度 2，让模型自然答完，

| 同一道 181-token 短题 | llama.cpp b12973 | Strata |
| --- | --- | --- |
| 生成速度（tok/s，含思考） | 69.1 | **228.6** |
| 整轮用时（秒） | 33.59 | 13.78 |
| 实际生成（tokens） | 2,300 | 3,149 |

PS：所以也能理解那哥们，用 llama cpp 确实达不到。。。

在不同输入长度下，速度也比较稳定的，存在波动我觉得正常，跟专家交互、命中草稿数有直接关系，但想告诉大家，把输入拉满，也能到 200+

| 实际输入长度 | Strata 生成速度 |
| --- | --- |
| 8K | **204.43** |
| 64K | **221.37** |
| 128K | **208.03** |

**为什么 Qwen4 这种 MoE 模型，在 Strata 上能跑这么快？**

**Strata 是分层加载模型，** 让GPU 显存上加载每轮都要用的主干权重和常用专家，然后把剩余显存做成一个动态专家缓存池，专门存放全模型里被调用频率最高的热门专家，并在对话过程中根据当前话题动态替换。

实际推理时，256 个专家被选中的概率并不均等，大部分计算都会落在高频专家上，直接在显存内就能完成，

遇到需要调用到留在系统内存里的冷门专家，可以GPU 在算显存里命中专家的同时，CPU 可以直接在系统内存里原地计算未命中的专家，算完两边直接合并结果，互不等待。

![Image](https://mmbiz.qpic.cn/sz_mmbiz_png/oUDMrTdAeROLA1Xyiak0nE6kdrjaxvoGFIw4rF62qNfmllITRhViaF9RC9YfgwYTk9QCbAX8ZFCHSiatv8QSrzlp0GOT8qwP7d0QNDRzvua5W8/640?wx_fmt=png&from=appmsg#imgIndex=6)

当在开启长上下文窗口时，把完整的 KV 缓存全塞进显存，就会挤走大量原本能放专家权重的显存空间。Qwen4-35B-A3B 的 40 层主干中，30 层 Gated DeltaNet 维护固定大小的循环状态，只有 10 层稀疏注意力需要保存随上下文增长的 KV 缓存。

开启 KV 流式模式后，Strata 将已处理上下文的完整 KV 副本保存在锁页系统内存中，显存里只保留容量有限的 KV 页缓存。注意力选中的页如果还在显存，就直接读取。如果未命中，再从系统内存按需搬入。这样可以腾出更多显存给常用专家，代价是 KV 页未命中时需要额外搬运。

![Image](https://mmbiz.qpic.cn/sz_mmbiz_png/oUDMrTdAeROeh6LsAlFPwRwXF1pQibPVfZZm4ZEtqfz7zWLyygQU8BNTmrWg31x1YhyDor6zzGslQsTNV8XhtgoRgFziaTU3gUqJ2JcshyPTU/640?wx_fmt=png&from=appmsg#imgIndex=7)

前面提到的约 20B 参数的 PLE 查找表（存放在第二份 GGUF 分片里），体积非常庞大，采用查字典一样按索引取值，每处理一个 Token，模型只需要根据当前词和词组从表里取出极少数的几小行向量。

![Image](https://mmbiz.qpic.cn/mmbiz_png/oUDMrTdAeRNrYnvfLp0prPpyOia0qCr9RaibFV2pv000Q3Iib3ibBmbn1iarE3Kpq2QPNCfD4tDo8bAx4uNAVg9SEC4rRJspTBugxIIiaCIgwVibCk/640?wx_fmt=png&from=appmsg#imgIndex=8)

读入大段文本时，整块 token 在同一层可能用到大部分专家，显存里的热专家缓存往往只能覆盖其中一部分。Strata 在 Prefill 阶段把输入分块，将选中同一个专家的 token 凑成一批，让它们复用同一份专家权重。

对尚未驻留的专家，Strata 可以在 GPU 计算当前批时，通过 PCIe 把后续批的权重送进显存里的环形缓冲。这样，一部分权重搬运能和 GPU 计算同时完成，缩短等待数据的时间。

![Image](https://mmbiz.qpic.cn/mmbiz_png/oUDMrTdAeRMBdgcRkJU5CAE1WSoQjBX0y5uDiacZL95WibQpicAOo1pKHyemHuPgqEfh9vWxXUceYvJSfYqXBSTtct0Fo380d2OlXsaBFbM3ia4/640?wx_fmt=png&from=appmsg#imgIndex=9)

在逐字生成阶段，Strata 会把模型的 MTP 草稿层单独提取成一份常驻显存的高精度草稿模块。每轮生成时，先由轻量的草稿层快速往前猜出几个候选 Token，再交给主模型在一次前向计算里统一验证，猜中的前缀直接采用。这样主模型跑一轮计算就能往前推进多个 Token，生成效率进一步翻倍。

![Image](https://mmbiz.qpic.cn/mmbiz_png/oUDMrTdAeROsTU7LIFGTlqXpeg3pllaSLcQiceNicUa5HF9nPd5Tzian8vDqE3tsDYAPGD8vUfuzPlyTGvyGftJichVHPfBbAeYW8URZhjgxgUo/640?wx_fmt=png&from=appmsg#imgIndex=10)

具体部署流程，

默认你是window 电脑，从Strata 官方 GitHub 的 Releases，直接用 Windows 发布包就可以，省去从源码编译的步骤。

- 下载 Control 0.1.74.4，里面有 Python、准备权重的工具，以及让Agent 能连上模型的本地 API 服务。
- 下载 Qwen4 CUDA 13 引擎 0.1.74，里面的 `strata.exe` 负责在显卡上加载模型、生成回答。

再建一个 `model` 文件夹，把从魔搭上的下载的模型文件都放进去，保留原文件名，

```
E:\Qwen4\
├─ strata-control-0.1.74.4-windows-x86_64.zip
├─ strata-q4-lite-0.1.74-windows-x86_64-cuda-cuda13.tar.gz
└─ model\
   ├─ Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf
   ├─ Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf
   └─ mmproj-F16.gguf
```

**解压程序，** 打开 PowerShell，依次执行下面四行，把 Control 解压到 `control`，引擎解压到 `engine`。

```
cd E:\Qwen4
Expand-Archive .\strata-control-0.1.74.4-windows-x86_64.zip -DestinationPath .\control
New-Item -ItemType Directory -Path .\engine -Force | Out-Null
tar.exe -xf .\strata-q4-lite-0.1.74-windows-x86_64-cuda-cuda13.tar.gz -C .\engine
```

解压后应能看到 `control\python\python.exe` 和 `engine\strata.exe`。下面的准备和启动命令都在 `E:\Qwen4\control` 里执行。

再用 Strata 自带的工具准备权重， **拆出主模型。** 在刚才的 PowerShell 窗口进入 `control`，用 Strata 自带的工具处理第一份 GGUF。

PS：第二份 GGUF是PLE查找表使用，不用处理

```
cd E:\Qwen4\control
.\python\python.exe .\tools\qwen4_split_gguf.py --gguf ..\model\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf --out ..\model\trunk40.gguf
```

这一步取出 40 层主模型，把合并存放的权重拆开，写成约 23.07 GB 的 `model\trunk40.gguf`。等它跑完，再生成权重索引和分词器。索引告诉引擎每一层的数据从哪里读，分词器负责在文字和 token 之间转换。

```
.\python\python.exe .\tools\iq_pack.py --gguf ..\model\trunk40.gguf --out ..\model\pack --compat-bf16
```

产物在 `model\pack` 目录里，部分张量会转成引擎要求的格式，接着生成专家缓存的初始顺序文件

```
.\python\python.exe -c "from strata_control.qwen4_family import write_uniform_profile; write_uniform_profile('../model/expert-profile.bin')"
```

**准备 MTP 草稿层，** Strata 0.2.27 的官方安装器会从Qwen的 BF16 权重中提取草稿层，把草稿层里的专家权重单独量化为 `Q8_0`。继续在刚才的 PowerShell 窗口运行下面这行，Control 就会自动完成提取、量化和打包，把结果写入 `model\mtp-rt`。

```
.\python\python.exe -u -c "from pathlib import Path; from setup import qwen4_gguf_mtp_rt; print(qwen4_gguf_mtp_rt(Path('../model').resolve()))"
```

成功时，最后一行会打印 `mtp-rt` 的目录路径。如果显示 `None`，先看终端上方的报错。用下面的命令检查目录，里面应有 `dense.bin`、`dense.txt`、`experts.bin` 和 `experts.txt` 四个文件。

```
Get-ChildItem ..\model\mtp-rt
```

**主模型和草稿层都只需要准备一次。** 以后重启，直接使用已有文件即可。

启动服务，比如接入到WorkBuddy，

**写入启动配置。** 在 `E:\Qwen4\control` 的 PowerShell 窗口里，把下面整段复制进去执行。会在当前目录生成 `qwen4.json`。这里用 256K 上下文、FP16 KV、MTP 深度 2，视觉编码由 CPU 负责。

```
@'
{
  "model_name": "qwen4-35b-a3b-ud-q4_k_m",
  "arch": "qwen4exp_q4_lite",
  "backend": "cuda",
  "gpu": 0,
  "parallel": 1,
  "cwd": ".",
  "exe": "../engine/strata.exe",
  "tokenizer": "../model/pack/tokenizer",
  "log": "../model/engine.log",
  "engine_ready_s": 540,
  "drafting": "mtp",
  "reasoning_effort": "high",
  "reasoning_close_retry": true,
  "sampling": {
    "temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0,
    "frequency_penalty": 0, "presence_penalty": 0, "repetition_penalty": 1.0
  },
  "vision": {
    "exe": "../engine/strata-vision.exe",
    "model": "../model/trunk40.gguf",
    "mmproj": "../model/mmproj-F16.gguf",
    "gpu": false
  },
  "args": [
    "--pack", "../model/pack",
    "--native", "../model/trunk40.gguf",
    "--native-dense-gguf", "../model/trunk40.gguf",
    "--ple-gguf", "../model/Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf",
    "--expert-profile", "../model/expert-profile.bin",
    "--expert-cache", "auto", "--resident-experts",
    "--max-context", "262144", "--prefill", "4096",
    "--kv", "fp16", "--kv-resident", "32768",
    "--vram-reserve-mib", "2048",
    "--mtp", "../model/mtp-rt", "--spec", "3", "--spec-min-p", "0.5",
    "--suffix-draft", "0"
  ]
}
'@ | Set-Content -Path .\qwen4.json -Encoding ascii
```

**启动服务，** 配置保存后执行下面两行。以后每次开模型，也只需要这两行。

```
cd E:\Qwen4\control
.\python\python.exe -u .\serve\server.py --engine strata --config .\qwen4.json --host 127.0.0.1 --port 18085 --offline --no-api-key
```

保持启动窗口开着，另开一个 PowerShell，检查模型是否加载完成：

```
Invoke-RestMethod http://127.0.0.1:18085/health
```

返回结果中 `loaded` 为 `True`，就可以打开本地聊天页面试用。

在 WorkBuddy 里选择 OpenAI 兼容接口， **Base URL** 填 `http://127.0.0.1:18085/v1`， **模型名称** 填 `qwen4-35b-a3b-ud-q4_k_m`。

![Image](https://mmbiz.qpic.cn/mmbiz_png/oUDMrTdAeRPB1DKc1sZd1jYVrPXMVhgianwOx1O6oAG2Py6xvYsRQvMNmKneI1Dt7hoC6WyAREnicAsW073XlTnWwXZC9L1ViaPROxiabLkHD3Q/640?wx_fmt=png&from=appmsg#imgIndex=11)

就可以使用了，配置其他agent 里原理是一样的。

如果你是 linux，下载文件可以参考，其他步骤类似不进行赘述了。

```
mkdir -p ~/qwen4/{control,engine,model}
cd ~/qwen4
# 1) 下载 Control (Linux x86_64)
curl -fL -O https://github.com/Niko1221/Strata/releases/download/v0.2.28/strata-control-0.1.75.2-linux-x86_64.tar.gz
# 2) 下载 Qwen4 引擎（按驱动版本二选一，RTX 4090 且驱动 ≥ 580.65 选 cuda13）
curl -fL -O https://github.com/Niko1221/Strata/releases/download/v0.2.28/strata-q4-lite-0.1.75.1-linux-x86_64-cuda-cuda13.tar.gz
# 若驱动在 575.51~579.x 或使用 A100/V100，改用上面那行的 cuda12 版：
# curl -fL -O https://github.com/Niko1221/Strata/releases/download/v0.2.28/strata-q4-lite-0.1.75.1-linux-x86_64-cuda-cuda12.tar.gz
# 3) 解压到 control 和 engine（包内无多余顶层目录）
tar -xzf strata-control-0.1.75.2-linux-x86_64.tar.gz -C ./control
tar -xzf strata-q4-lite-0.1.75.1-linux-x86_64-cuda-cuda13.tar.gz -C ./engine
# 确认关键文件就位且具备可执行权限
ls -l ./control/python/bin/python3 ./engine/strata ./engine/strata-vision
```

## Qwen4-35B-A3B模型测试

Case上，如果你想要这个模型承担你原来 DeepSeek-V4.1-Flash、Qwen4-Max 的工作，

那肯定不行，模型没那么大，就没那么智能，但是你本地生成一些网页、写写东西、生成 html 小工具、OCR 识别一些发票这些都没问题。

如果，你精心调整过一下提示词，再一些场景任务上也 ok，比如教育场景，生成 3D 交互课件这种。

具体 Case 如下，

我把英伟达、Anthropic 和 MiniMax 的财报材料交给它，让它统一三家公司的金额单位，做一份能重算的 Excel 财务模型，再交一份 Word 研报、一套路演 PPT、一个交互看板和一份核对数字的 JSON。

![Image](https://mmbiz.qpic.cn/sz_mmbiz_png/oUDMrTdAeRN0j0DOhbBYibOP74OJVAzn5txYc6eD2PJp169daqsAsx4dY8ZSuwtR5J0LiaZ4qyKd1Wy6lDiag3HRAZU1hwRK1QBTaDqpZqdL0U/640?wx_fmt=png&from=appmsg#imgIndex=12)

，时长00:19

<video src="https://mpvideo.qpic.cn/0b2exaac4aaapiaolxawv5vvbogdf24aalqa.f10002.mp4?dis_k=67455808f61c610dc1aec2da4aba07c9&#38;dis_t=1796663804&#38;play_scene=10120&#38;auth_info=QOC92Z0AFn9KidClsAxfF0RdJDpCBx4jIjAQZE0WIAF9ITlCSS4NMj0kbxhjY1I3UFc=&#38;auth_key=7bb346c5883be563f2cc6c4835b976ec&#38;vid=wxv_4816131309544767489&#38;format_id=10002&#38;support_redirect=0&#38;mmversion=false" controls="">Your browser does not support video tags</video>

再来，看一个网页生成case，qwen4-35b-a3b这个模型在指令遵循上的效果还是不错的，

，时长00:37

<video src="https://mpvideo.qpic.cn/0bc3yuaaiaaaciam6pawsjvvbrodatcqabaa.f10002.mp4?dis_k=6c4977f79316d859af3f354b766f1bc2&#38;dis_t=1796663804&#38;play_scene=10120&#38;auth_info=Qbaxz/BTFnNIhoaq7wlfQhZUIWdAUEwgcjdAZ05BdAZ8dDlJSXoNPj8rORc8ZlJiAl4=&#38;auth_key=2b9ee2ee0be3a3f314a57b1195d4a8fb&#38;vid=wxv_4816131654702170113&#38;format_id=10002&#38;support_redirect=0&#38;mmversion=false" controls="">Your browser does not support video tags</video>

3D建模能力测试，模拟了一波全球网络攻击热点监控：

，时长00:30

<video src="https://mpvideo.qpic.cn/0bc3geaaeaaayeamsdiwtrvvamodaiyqaaqa.f10002.mp4?dis_k=6efb848281863d92c268d7386749fcdf&#38;dis_t=1796663804&#38;play_scene=10120&#38;auth_info=VtD/sGlHLB2J1KXkAl9MRF9wZxNVTXB5ZkM2QUF1VHRwOR8ZL1xhaiRrGDdtUmxQVQ==&#38;auth_key=7bfa483f042ace694e866bb6d124015f&#38;vid=wxv_4816132072404631553&#38;format_id=10002&#38;support_redirect=0&#38;mmversion=false" controls="">Your browser does not support video tags</video>

再生成一个规模庞大、细节丰富的未来主义地下巨型强子对撞机与托卡马克聚变实验大厅，一些机械臂巡航的细节也都做出来了。

，时长00:32

<video src="https://mpvideo.qpic.cn/0bc3jiacuaaaiaaonnqwlfvvaswdfjfaakqa.f10002.mp4?dis_k=88332d0c47572e478d125855f2509bf9&#38;dis_t=1796663804&#38;play_scene=10120&#38;auth_info=ScPQmZUNEXlN1dD+4g1bQ0AJIGkZUk50dDpBMB9Fd1B0dDxCRyEKNDp4b0MxYlZjVAM=&#38;auth_key=5b542a0b428770480d8a03f8ee945eeb&#38;vid=wxv_4816132508948152321&#38;format_id=10002&#38;support_redirect=0&#38;mmversion=false" controls="">Your browser does not support video tags</video>

最后，

还没用上Qwen4-35B-A3B的赶紧去用吧，

很多任务已经可以很好的完成了，能解决你很多本地化部署需求的问题，

但也要记住，参数量即智能，模型上限就在那儿。

下面就期待一波 Qwen4-27B 模型和Qwen4-4B 模型了，

很快了。。。。

爱Qwen · Table of Contents