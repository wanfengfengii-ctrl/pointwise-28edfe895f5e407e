# 疲劳台录波卷

采集、整理和质检线程共用一个 `rackwave.Store`。一个目录同时由一个实例打开。退出实例前关闭读点。使用 Python 3 标准库。

- `Store(directory, capacity=384 * 2**20)` 打开或创建卷。`capacity` 单位为字节。
- `store.put(key, chunks, size)` 收一个非空录波块。键是至多 128 个 UTF-8 字节的非空字符串，禁止空字符。`size` 是块的原字节数。`chunks` 产生非空、偶数长度且不超过 64 KiB 的 `bytes`。每个样点占两字节，为小端有符号整数。成功返回持久确认序号，从 1 递增。输入长度不符抛 `ValueError`，空间不足抛 `VolumeFull`。这两种情况均无确认，也不改变原值。
- `store.flush()` 把已确认的待刷记录落表，返回表号。没有待刷记录返回 `None`。`store.compact(pause=None)` 整理已刷录波，返回结果表号。没有结果表返回 `None`。给出 `pause` 时，整理仍在办理期间调用该回调一次。
- `store.snapshot(lower=None, upper=None)` 固定开点结果，范围左闭右开。`None` 表示该端不限。`point.read(limit=65536)` 返回一个块内的 `Piece`，从未读位置开始，最多返回 `limit` 字节。`limit` 是 2 至 65536 的偶数。返回对象包含 `key`、从零开始的块内字节 `offset`、原始 `data`、整块 `peak_to_peak` 和块末标志 `last`。块按键升序。读完返回 `None`。读点支持 `close()` 和 `with`。
- `store.payload_usage()` 返回当前载荷逻辑字节数和实例启动以来的峰值。卷的载荷文件和临时载荷均计量，已删但仍打开的载荷同样占卷。同一个文件按一份计量。索引和日志是核账元数据。

## 班次样例

初始卷两个包各含六个 16 MiB 块。每个键可以有多版。开窄范围读点时 A、B、C 的应见版本分别是 A2、B2、C2。读完 A2 前 8 MiB 后停读。采集确认 A3、B3、C3，整理在尚未完成时暂停。采集再确认 U、V、W，此时打开第二读点。整理完成后，在旧点恢复前继续确认十二个 16 MiB 块。旧点续读 A2 后半、B2 和 C2。第二点仍见 A3、B3、C3、U、V、W、X0、Y1。新查询还见后来十二块。脚本用不同原字节核对各块和峰峰值。载荷以卷内逻辑长度之和的峰值计量，常驻内存以库与夹具初始化入口处读取的进程原生峰值为基准，随后计同一进程的峰值增量。

强停轮使用独立原卷。在已确认初始录波和三块更正后，让子进程整理。试验用 `Store(..., compact_short_write=callback)` 在整理发布记录的真文件上只写入一段前缀，同步该段后回调。回调参数是起点、实写前缀长度及原记录长度。父进程观察完成的前缀后强停子进程。随后在原目录核对已确认录波、继续整理和采样，再重开核对新增块。

`python3 -B incident.py --case live` 和 `python3 -B incident.py --case crash` 分别运行两轮。不带参数运行两轮。业务结果有偏差退出 1，夹具运行有异常退出 2。`python3 -B -m unittest -v test_store` 运行原套件，含普通班次和替换覆盖。`.pointwise-runtime.json` 使用 version 1，kind 为 cli，setup 是准备命令的 argv 列表，verify 和 demo 各是一组 argv。verify 运行原套件和两轮事故，demo 展示一笔实际重开读回。
