# The service said “running.” Could it start again?

[WeFlow Harness](../README.md) · [Run the example](../examples/restart_check.py) · [Read the tests](../tests/test_restart_check.py) · [The reply receipt case](DEPLOYMENT-STORY.md)

During a review of Grass, a private deployment, a desktop helper showed `running`. Its startup configuration pointed to a script that was missing from disk. **We did not attempt a production restart. How it would have behaved on restart remains unknown.**

Why would those two observations agree? Imagine that a launcher starts a worker and exits. The worker can keep answering requests after someone moves the launcher. The next time the service starts, it has to find the launcher again. That sequence explains how the symptom could arise. The review established that the file was missing and left the cause open.

This matters when a teammate asks whether it is safe to restart. Stopping the worker to find out could take away the only working instance. I would first read the configured target and check that exact file in the environment that starts the service. If it is missing, I would keep the worker up, recover the intended release and test startup in isolation before scheduling a restart.

## Change one filename

Run this command from the repository root with Python 3.10 or later. The example needs only the standard library.

```sh
python3 -I -B -S examples/restart_check.py
```

The [example](../examples/restart_check.py) creates a temporary directory, a fictional configuration and a file containing a comment. It sets the reported state to `running` for all three checks. Only the filename changes.

| Step | Reported state | File at the configured name |
| --- | --- | --- |
| Create the sample file | `running` | `present` |
| Move it to a different name | `running` | `missing` |
| Restore the original name | `running` | `present` |

Look at the middle row. The directory still contains a file with the same contents. A check that merely looks for any script could pass. Reading the configured name exposes the problem.

The last row answers one question. The file is back where the sample expects it. The program never executes the file or inspects a service. The output keeps `restart_attempted` set to `false`. A successful start would require a separate test with the intended account, permissions and dependencies.

With pytest installed, run `python3 -m pytest -q tests/test_restart_check.py`. The tests also change which file the sample names and show that a stopped worker can have a launcher present.

## 中文简述

一次核对私有部署时，桌面配套服务仍显示运行中，启动配置指向的脚本却已经不在磁盘上。我们保留了正在运行的进程，没有在生产环境尝试重启。脚本为什么消失、重启后会怎样，当时都没有定论。

假设脚本启动工作进程后就退出了，后来有人把脚本改了名，原来的进程仍可能继续工作。等到下一次启动，系统才需要按配置重新找到它。上面的示例用临时文件重现这种可能性。第二行尤其值得看，文件内容没变，目录里也还有脚本，按配置里的原名却找不到了。

如果同事问能不能重启，我会先保留现有进程，核对配置真正指向的文件，再在隔离环境里验证能否启动。示例最后只把文件名改了回来，全程没有执行脚本或检查机器上的服务。
